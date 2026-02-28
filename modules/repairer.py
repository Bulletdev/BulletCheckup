"""

>  ██████╗ ██╗   ██╗██╗     ██╗     ███████╗████████╗
>  ██╔══██╗██║   ██║██║     ██║     ██╔════╝╚══██╔══╝
>  ██████╔╝██║   ██║██║     ██║     █████╗     ██║
>  ██╔══██╗██║   ██║██║     ██║     ██╔══╝     ██║
>  ██████╔╝╚██████╔╝███████╗███████╗███████╗   ██║
>  ╚═════╝  ╚═════╝ ╚══════╝╚══════╝╚══════╝   ╚═╝
>        ██████╗██╗  ██╗███████╗ ██████╗██╗  ██╗██╗   ██╗██████╗
>       ██╔════╝██║  ██║██╔════╝██╔════╝██║ ██╔╝██║   ██║██╔══██╗
>       ██║     ███████║█████╗  ██║     █████╔╝ ██║   ██║██████╔╝
>       ██║     ██╔══██║██╔══╝  ██║     ██╔═██╗ ██║   ██║██╔═══╝
>       ╚██████╗██║  ██║███████╗╚██████╗██║  ██╗╚██████╔╝██║
>        ╚═════╝╚═╝  ╚═╝╚══════╝ ╚═════╝╚═╝  ╚═╝ ╚═════╝ ╚═╝
>    
Módulo de auto-reparo: aplica correções seguras com backup.

Regras:
  - Sempre fazer backup antes de modificar qualquer arquivo de sistema
  - Nunca reiniciar serviços ou o sistema automaticamente
  - Idempotente: rodar duas vezes não duplica fixes
  - Requerer --auto-fix como flag explícita
"""

from __future__ import annotations

import os
import re
import shutil
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .utils import run, status_line, c_ok, c_warning, c_critical


GRUB_FILE = "/etc/default/grub"


# ── Estrutura de resultado de fix ─────────────────────────────────────────────

@dataclass
class FixResult:
    fix_id: str
    success: bool
    message: str
    files_modified: list[str] = field(default_factory=list)
    backups: list[str] = field(default_factory=list)
    dry_run: bool = False
    applied_at: str = ""


# ── Utilitários internos ──────────────────────────────────────────────────────

def _timestamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def _backup(path: str) -> str:
    """Cria backup de um arquivo. Retorna o caminho do backup."""
    backup_path = f"{path}.bulletbackup.{_timestamp()}"
    shutil.copy2(path, backup_path)
    return backup_path


def _read(path: str) -> str:
    try:
        with open(path, "r") as f:
            return f.read()
    except Exception as e:
        raise RuntimeError(f"Não foi possível ler {path}: {e}")


def _write(path: str, content: str) -> None:
    try:
        with open(path, "w") as f:
            f.write(content)
    except Exception as e:
        raise RuntimeError(f"Não foi possível escrever em {path}: {e}")


# ── Fix 1: AMDGPU GPU Recovery ────────────────────────────────────────────────

def fix_amdgpu_recovery(dry_run: bool = False) -> FixResult:
    """
    Adiciona/atualiza parâmetros amdgpu no GRUB para estabilidade no Navi 14 e similares:
      - amdgpu.gpu_recovery=1       habilita reset de GPU em caso de lockup
      - amdgpu.lockup_timeout=4000  detecta lockup em 4s (padrão 10s é muito longo)
      - amdgpu.vm_update_mode=3     usa CPU em vez de SDMA para atualizações de VM
                                    (contorna Fence fallback timer expired on ring sdma0)
      - amdgpu.runpm=0              desativa runtime PM / BACO que causa travamentos
                                    no SDMA ao retornar de estados de baixo consumo
    Executa update-grub ao final.
    """
    fix_id = "amdgpu_recovery"
    # Parâmetros desejados: chave → valor esperado
    params_desired: dict[str, str] = {
        "amdgpu.gpu_recovery":    "1",
        "amdgpu.lockup_timeout":  "4000",
        "amdgpu.vm_update_mode":  "3",
        "amdgpu.runpm":           "0",
    }

    if not os.path.exists(GRUB_FILE):
        return FixResult(fix_id, False, f"{GRUB_FILE} não encontrado.", dry_run=dry_run)

    try:
        content = _read(GRUB_FILE)
    except RuntimeError as e:
        return FixResult(fix_id, False, str(e), dry_run=dry_run)

    # Encontrar a linha GRUB_CMDLINE_LINUX_DEFAULT
    match = re.search(r'^(GRUB_CMDLINE_LINUX_DEFAULT=")([^"]*)"', content, re.M)
    if not match:
        return FixResult(fix_id, False, "GRUB_CMDLINE_LINUX_DEFAULT não encontrada em " + GRUB_FILE, dry_run=dry_run)

    current_params = match.group(2)
    params_added: list[str] = []
    params_updated: list[str] = []
    working_params = current_params

    for key, desired_val in params_desired.items():
        # Verifica se a chave já existe (com qualquer valor)
        existing = re.search(rf'(^|\s){re.escape(key)}=(\S+)', working_params)
        if existing:
            current_val = existing.group(2)
            if current_val != desired_val:
                # Atualizar valor existente
                working_params = re.sub(
                    rf'(?<![^\s]){re.escape(key)}=\S+',
                    f"{key}={desired_val}",
                    working_params,
                )
                params_updated.append(f"{key}: {current_val} → {desired_val}")
        else:
            # Adicionar parâmetro novo
            working_params = (working_params.rstrip() + f" {key}={desired_val}").strip()
            params_added.append(f"{key}={desired_val}")

    if not params_added and not params_updated:
        return FixResult(
            fix_id, True,
            "Todos os parâmetros já estão com os valores corretos — nada a fazer (idempotente).",
            dry_run=dry_run,
        )

    new_line = f'GRUB_CMDLINE_LINUX_DEFAULT="{working_params}"'
    new_content = content[:match.start()] + new_line + content[match.end():]

    changes: list[str] = []
    if params_added:
        changes.append("Adicionado: " + ", ".join(params_added))
    if params_updated:
        changes.append("Atualizado: " + "; ".join(params_updated))
    changes_msg = " | ".join(changes)

    if dry_run:
        return FixResult(
            fix_id, True,
            f"[DRY-RUN] {changes_msg}\n  Nova linha: {new_line}",
            dry_run=True,
        )

    # Backup + escrever
    backup_path = _backup(GRUB_FILE)
    _write(GRUB_FILE, new_content)

    # Executar update-grub
    _, stderr, rc = run(["update-grub"], timeout=60)
    if rc != 0:
        return FixResult(
            fix_id, False,
            f"Arquivo modificado mas update-grub falhou: {stderr}",
            files_modified=[GRUB_FILE],
            backups=[backup_path],
            applied_at=_timestamp(),
        )

    return FixResult(
        fix_id, True,
        f"{changes_msg}. GRUB atualizado com sucesso.",
        files_modified=[GRUB_FILE],
        backups=[backup_path],
        applied_at=_timestamp(),
    )


# ── Fix 2: USB Autosuspend ────────────────────────────────────────────────────

def fix_usb_autosuspend(vendor: str, product: str, dry_run: bool = False) -> FixResult:
    """
    Cria regra udev para desabilitar autosuspend de device USB problemático.
    """
    fix_id = f"usb_autosuspend_{vendor}_{product}"
    rules_dir = Path("/etc/udev/rules.d")
    rules_file = rules_dir / f"99-bulletfix-usb-{vendor}_{product}.rules"

    rule_content = (
        f'# BulletCheckup: desabilitar autosuspend USB para {vendor}:{product}\n'
        f'ACTION=="add", SUBSYSTEM=="usb", '
        f'ATTR{{idVendor}}=="{vendor}", ATTR{{idProduct}}=="{product}", '
        f'ATTR{{power/autosuspend}}="-1"\n'
    )

    if rules_file.exists():
        return FixResult(fix_id, True, f"Regra já existe: {rules_file}", dry_run=dry_run)

    if dry_run:
        return FixResult(
            fix_id, True,
            f"[DRY-RUN] Criaria {rules_file}:\n{rule_content}",
            dry_run=True,
        )

    if not rules_dir.exists():
        return FixResult(fix_id, False, f"{rules_dir} não existe.", dry_run=dry_run)

    try:
        rules_file.write_text(rule_content)
    except Exception as e:
        return FixResult(fix_id, False, f"Erro ao criar regra udev: {e}", dry_run=dry_run)

    run(["udevadm", "control", "--reload-rules"], timeout=10)
    run(["udevadm", "trigger"], timeout=10)

    return FixResult(
        fix_id, True,
        f"Regra udev criada e recarregada: {rules_file}",
        files_modified=[str(rules_file)],
        applied_at=_timestamp(),
    )


# ── Fix 3: Kernel Panic Auto-Reboot ──────────────────────────────────────────

def fix_kernel_panic_reboot(dry_run: bool = False) -> FixResult:
    """
    Configura kernel.panic=10 para reboot automático após kernel panic.
    Não define softlockup_panic aqui (gerenciado pelo fix_watchdog).
    """
    fix_id = "kernel_panic_reboot"
    sysctl_file = "/etc/sysctl.d/99-bulletfix-panic.conf"

    content = (
        "# BulletCheckup: reboot automático 10s após kernel panic\n"
        "kernel.panic = 10\n"
    )

    if os.path.exists(sysctl_file):
        return FixResult(fix_id, True, f"{sysctl_file} já existe — idempotente.", dry_run=dry_run)

    if dry_run:
        return FixResult(
            fix_id, True,
            f"[DRY-RUN] Criaria {sysctl_file}:\n{content}",
            dry_run=True,
        )

    try:
        _write(sysctl_file, content)
    except RuntimeError as e:
        return FixResult(fix_id, False, str(e), dry_run=dry_run)

    _, stderr, rc = run(["sysctl", "--system"], timeout=15)

    return FixResult(
        fix_id, rc == 0,
        f"Criado {sysctl_file}. sysctl --system {'OK' if rc == 0 else 'falhou: ' + stderr}",
        files_modified=[sysctl_file],
        applied_at=_timestamp(),
    )


# ── Fix 4: Watchdog Soft/Hard Lockup ─────────────────────────────────────────

def fix_watchdog(dry_run: bool = False) -> FixResult:
    """
    Configura watchdog para forçar reboot em soft/hard lockup em vez de travar:
      - kernel.watchdog_thresh=20     aumenta threshold para reduzir falsos positivos
      - kernel.softlockup_panic=1     panic (→ reboot) em soft lockup
      - kernel.hardlockup_panic=1     panic (→ reboot) em hard lockup (NMI watchdog)
    Combinado com kernel.panic=10 garante reboot automático ao invés de freeze eterno.
    """
    fix_id = "watchdog"
    sysctl_file = "/etc/sysctl.d/99-bulletfix-watchdog.conf"
    params = {
        "kernel.watchdog_thresh":   "20",
        "kernel.softlockup_panic":  "1",
        "kernel.hardlockup_panic":  "1",
    }

    if os.path.exists(sysctl_file):
        return FixResult(fix_id, True, f"{sysctl_file} já existe — idempotente.", dry_run=dry_run)

    content = (
        "# BulletCheckup: watchdog — reboot automático em soft/hard lockup\n"
        "# Threshold aumentado para reduzir falsos positivos\n"
    )
    for k, v in params.items():
        content += f"{k} = {v}\n"

    if dry_run:
        return FixResult(
            fix_id, True,
            f"[DRY-RUN] Criaria {sysctl_file}:\n{content}",
            dry_run=True,
        )

    try:
        _write(sysctl_file, content)
    except RuntimeError as e:
        return FixResult(fix_id, False, str(e), dry_run=dry_run)

    _, stderr, rc = run(["sysctl", "--system"], timeout=15)
    return FixResult(
        fix_id, rc == 0,
        f"Criado {sysctl_file}. sysctl {'OK' if rc == 0 else 'falhou: ' + stderr}",
        files_modified=[sysctl_file],
        applied_at=_timestamp(),
    )


# ── Fix 5: SysRq ──────────────────────────────────────────────────────────────

def fix_sysrq(dry_run: bool = False) -> FixResult:
    """
    Habilita SysRq completo (kernel.sysrq=1) para permitir recuperação de emergência:
      Alt+SysRq+R → recuperar teclado
      Alt+SysRq+E → enviar SIGTERM a todos processos
      Alt+SysRq+I → enviar SIGKILL a todos processos
      Alt+SysRq+S → sync de discos
      Alt+SysRq+U → remontar sistemas de arquivos readonly
      Alt+SysRq+B → reboot forçado (sequência REISUB)
    """
    fix_id = "sysrq"
    sysctl_file = "/etc/sysctl.d/99-bulletfix-sysrq.conf"

    content = (
        "# BulletCheckup: habilitar SysRq completo para recuperação de emergência\n"
        "# Sequência REISUB: R-E-I-S-U-B para reboot seguro quando sistema trava\n"
        "kernel.sysrq = 1\n"
    )

    if os.path.exists(sysctl_file):
        return FixResult(fix_id, True, f"{sysctl_file} já existe — idempotente.", dry_run=dry_run)

    if dry_run:
        return FixResult(
            fix_id, True,
            f"[DRY-RUN] Criaria {sysctl_file}:\n{content}",
            dry_run=True,
        )

    try:
        _write(sysctl_file, content)
    except RuntimeError as e:
        return FixResult(fix_id, False, str(e), dry_run=dry_run)

    _, stderr, rc = run(["sysctl", "--system"], timeout=15)

    return FixResult(
        fix_id, rc == 0,
        f"Criado {sysctl_file}. SysRq habilitado. sysctl {'OK' if rc == 0 else 'falhou: ' + stderr}",
        files_modified=[sysctl_file],
        applied_at=_timestamp(),
    )


# ── Mapa de fixes disponíveis ─────────────────────────────────────────────────

AVAILABLE_FIXES: dict[str, dict] = {
    "amdgpu_recovery": {
        "description": (
            "Adiciona/atualiza parâmetros amdgpu no GRUB: "
            "gpu_recovery=1, lockup_timeout=4000, vm_update_mode=3 (CPU bypass SDMA), runpm=0 (desativa BACO)"
        ),
        "fn": lambda dry_run=False: fix_amdgpu_recovery(dry_run),
    },
    "kernel_panic_reboot": {
        "description": "Configura kernel.panic=10 (reboot automático 10s após kernel panic)",
        "fn": lambda dry_run=False: fix_kernel_panic_reboot(dry_run),
    },
    "watchdog": {
        "description": "Configura watchdog: thresh=20, softlockup_panic=1, hardlockup_panic=1 (reboot em lockup)",
        "fn": lambda dry_run=False: fix_watchdog(dry_run),
    },
    "sysrq": {
        "description": "Habilita SysRq completo (kernel.sysrq=1) para recuperação de emergência (REISUB)",
        "fn": lambda dry_run=False: fix_sysrq(dry_run),
    },
}


def apply_fix(fix_id: str, dry_run: bool = False) -> FixResult:
    """Aplica um fix pelo ID. Retorna FixResult."""
    if fix_id not in AVAILABLE_FIXES:
        # Pode ser USB
        m = re.match(r"usb_autosuspend_([0-9a-fA-F]+)_([0-9a-fA-F]+)", fix_id)
        if m:
            return fix_usb_autosuspend(m.group(1), m.group(2), dry_run)
        return FixResult(fix_id, False, f"Fix '{fix_id}' não reconhecido.", dry_run=dry_run)
    return AVAILABLE_FIXES[fix_id]["fn"](dry_run)


def list_fixes() -> None:
    print("\nFixes disponíveis:\n")
    for fid, info in AVAILABLE_FIXES.items():
        print(f"  {c_ok(fid):30s}  {info['description']}")
    print()
