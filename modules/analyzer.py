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

Motor de diagnóstico: aplica regras de detecção nos dados coletados.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional

from .collector import SystemData


# ── Estrutura de Finding ───────────────────────────────────────────────────────

@dataclass
class Finding:
    severity: str           # CRITICAL | WARNING | INFO
    category: str           # GPU / Driver, Crash, Memória, Disco, Temperatura, Boot
    title: str
    detail: str
    evidence: list[str] = field(default_factory=list)
    fix_id: Optional[str] = None  # id do fix em repairer.py
    fix_available: bool = False
    fix_applied: bool = False
    fix_applied_at: str = ""


# ── Helpers internos ──────────────────────────────────────────────────────────

def _find_lines(text: str, pattern: str, flags: int = re.I) -> list[str]:
    """Retorna todas as linhas que casam com o padrão."""
    return [l.strip() for l in text.splitlines() if re.search(pattern, l, flags)]


def _count_matches(text: str, pattern: str) -> int:
    return len(re.findall(pattern, text, re.I))


def _all_logs(data: SystemData) -> str:
    return "\n".join([
        data.journal_current,
        data.journal_prev,
        data.journal_errors,
        data.dmesg,
    ])


def _kernel_logs(data: SystemData) -> str:
    """Logs priorizando journal; fallback para dmesg."""
    return data.journal_current or data.dmesg


# ── Regras de detecção ────────────────────────────────────────────────────────

def _rule_amdgpu_fence_timeout(data: SystemData) -> list[Finding]:
    findings = []
    pattern = r"amdgpu.*Fence fallback timer expired on ring (sdma\d+|gfx|compute)"
    logs = _all_logs(data)
    matches = _find_lines(logs, pattern)
    if matches:
        rings = list({re.search(r"ring (\S+)", m).group(1) for m in matches if re.search(r"ring (\S+)", m)})
        # Verificar se os workarounds já estão ativos
        cmdline = data.cmdline
        has_vm_mode = "amdgpu.vm_update_mode=3" in cmdline
        has_runpm   = "amdgpu.runpm=0" in cmdline
        workaround_hint = ""
        if not has_vm_mode or not has_runpm:
            missing = []
            if not has_vm_mode:
                missing.append("amdgpu.vm_update_mode=3")
            if not has_runpm:
                missing.append("amdgpu.runpm=0")
            workaround_hint = (
                f" Parâmetros de contorno ausentes: {', '.join(missing)}. "
                "Use --fix amdgpu_recovery para aplicá-los."
            )
        findings.append(Finding(
            severity="CRITICAL",
            category="GPU / Driver",
            title=f"AMDGPU — Fence Fallback Timer Expirado ({', '.join(rings)})",
            detail=(
                f"O engine SDMA (System DMA) da GPU AMD está expirando o fence timer, "
                f"indicando que a GPU não responde a comandos de sincronização — causa direta de freeze total. "
                f"Detectado {len(matches)} ocorrência(s) nos rings: {', '.join(rings)}. "
                f"Workaround: amdgpu.vm_update_mode=3 força uso da CPU em vez do SDMA para atualizações "
                f"de memória virtual; amdgpu.runpm=0 desativa o runtime PM (BACO) que pode travar o SDMA "
                f"ao sair de estados de baixo consumo.{workaround_hint}"
            ),
            evidence=matches[:5],
            fix_id="amdgpu_recovery",
            fix_available=True,
        ))
    return findings


def _rule_amdgpu_gpu_reset(data: SystemData) -> list[Finding]:
    findings = []
    pattern = r"amdgpu.*GPU reset"
    logs = _all_logs(data)
    matches = _find_lines(logs, pattern)
    if matches:
        findings.append(Finding(
            severity="WARNING",
            category="GPU / Driver",
            title="AMDGPU — GPU Reset Detectado",
            detail=(
                f"A GPU AMD precisou ser resetada {len(matches)} vez(es). "
                "Isso indica instabilidade no driver ou hardware da GPU."
            ),
            evidence=matches[:5],
        ))
    return findings


def _rule_amdgpu_vram_error(data: SystemData) -> list[Finding]:
    findings = []
    pattern = r"amdgpu.*(uncorrectable|fatal|unrecoverable).*error"
    logs = _all_logs(data)
    matches = _find_lines(logs, pattern)
    if matches:
        findings.append(Finding(
            severity="CRITICAL",
            category="GPU / Driver",
            title="AMDGPU — Erro Fatal de VRAM",
            detail="Erros não-corrigíveis detectados na VRAM da GPU. Indica possível falha de hardware.",
            evidence=matches[:5],
        ))
    return findings


def _rule_gpu_driver_missing(data: SystemData) -> list[Finding]:
    findings = []
    if data.gpu_vendor in ("amd",) and not data.lsmod_gpu:
        findings.append(Finding(
            severity="CRITICAL",
            category="GPU / Driver",
            title="Driver de GPU Não Carregado",
            detail=(
                f"GPU detectada ({data.gpu_pci_info.strip()}) mas nenhum módulo de driver "
                "está carregado no kernel (lsmod não mostra amdgpu/nvidia/i915)."
            ),
        ))
    # Checar erros de "Failed to register" no dmesg
    fail_lines = _find_lines(data.dmesg, r"amdgpu.*[Ff]ailed")
    if fail_lines:
        findings.append(Finding(
            severity="WARNING",
            category="GPU / Driver",
            title="AMDGPU — Falha Durante Inicialização",
            detail="O driver amdgpu reportou falhas durante a inicialização do dispositivo.",
            evidence=fail_lines[:5],
        ))
    return findings


def _rule_kernel_panic(data: SystemData) -> list[Finding]:
    findings = []
    patterns = [
        r"Kernel panic",
        r"BUG: unable to handle",
        r"general protection fault",
        r"Oops:.*\[#\d+\]",
    ]
    logs = _all_logs(data)
    for p in patterns:
        matches = _find_lines(logs, p)
        if matches:
            findings.append(Finding(
                severity="CRITICAL",
                category="Crash",
                title=f"Kernel Panic / BUG Detectado",
                detail=f"Padrão '{p}' encontrado {len(matches)} vez(es) nos logs.",
                evidence=matches[:5],
            ))
            break  # um finding é suficiente para agregar
    return findings


def _rule_lockup(data: SystemData) -> list[Finding]:
    findings = []
    logs = _all_logs(data)
    soft = _find_lines(logs, r"soft lockup.*stuck on CPU")
    hard = _find_lines(logs, r"hard LOCKUP")
    hung = _find_lines(logs, r"hung_task.*blocked for more than")

    if soft or hard or hung:
        all_m = soft + hard + hung
        findings.append(Finding(
            severity="CRITICAL",
            category="Crash",
            title=f"Soft/Hard Lockup Detectado ({len(all_m)} ocorrência(s))",
            detail="O kernel detectou processos ou CPUs travados (lockup). Pode indicar bug no driver ou sobrecarga.",
            evidence=all_m[:5],
            fix_id="watchdog",
            fix_available=True,
        ))
    return findings


def _rule_oom(data: SystemData) -> list[Finding]:
    findings = []
    pattern = r"Out of memory: Killed process (\d+) \((\S+)\)"
    logs = _all_logs(data)
    matches = re.findall(pattern, logs, re.I)
    if matches:
        procs = ", ".join({f"{name}(pid={pid})" for pid, name in matches[:5]})
        findings.append(Finding(
            severity="WARNING",
            category="Memória",
            title=f"OOM Killer Ativado ({len(matches)} vez(es))",
            detail=f"O kernel matou processos por falta de memória. Processos afetados: {procs}.",
            evidence=_find_lines(logs, r"Out of memory")[:5],
        ))
    return findings


def _rule_unclean_shutdown(data: SystemData) -> list[Finding]:
    findings = []
    if data.unclean_count > 0:
        severity = "CRITICAL" if data.unclean_count >= 3 else "WARNING"
        findings.append(Finding(
            severity=severity,
            category="Crash",
            title=f"Desligamento Abrupto Detectado ({data.unclean_count} ocorrência(s))",
            detail=(
                f"O filesystem foi montado após desligamento anormal {data.unclean_count} vez(es), "
                "indicando reboots forçados ou quedas de energia."
            ),
        ))
    return findings


def _rule_edac_ecc(data: SystemData) -> list[Finding]:
    findings = []
    logs = _all_logs(data)

    edac_disabled_lines = _find_lines(logs, r"EDAC.*has DIMMs.*ECC is disabled")
    if edac_disabled_lines:
        spd_ok      = bool(data.spd_addresses)
        budget      = data.is_budget_board
        board_label = f"{data.board_vendor} {data.board_product}".strip()

        if budget and not spd_ok:
            # Kit budget chinês: SPD ausente no SMBus, ECC provavelmente não suportado
            findings.append(Finding(
                severity="INFO",
                category="Memória",
                title="ECC Desabilitado — Kit Budget sem Suporte (esperado)",
                detail=(
                    f"O driver EDAC reportou 'ECC is disabled', mas o sistema usa uma placa "
                    f"{'(' + board_label + ') ' if board_label else ''}de kit budget X99 cujo BIOS "
                    f"não habilita ECC. Adicionalmente, nenhum SPD foi detectado no SMBus "
                    f"(endereços 0x50–0x57 ausentes), sugerindo que os DIMMs do kit são non-ECC "
                    f"sem EEPROM SPD funcional. Comportamento normal para este tipo de kit — "
                    f"não indica problema ativo."
                ),
                evidence=edac_disabled_lines[:2],
            ))
        elif not spd_ok and not budget:
            # SPD ausente em placa não-budget: mais suspeito
            findings.append(Finding(
                severity="WARNING",
                category="Memória",
                title="ECC Desabilitado — SPD de RAM Não Detectado no SMBus",
                detail=(
                    "O EDAC reportou 'ECC is disabled' e nenhum EEPROM SPD foi detectado no "
                    "SMBus (0x50–0x57 vazios). Pode indicar RAM sem SPD funcional, problema "
                    "no roteamento do SMBus na placa, ou DIMMs non-ECC."
                ),
                evidence=edac_disabled_lines[:2],
            ))
        elif spd_ok:
            # SPD presente: DIMMs respondem, ECC pode estar desabilitado na BIOS
            findings.append(Finding(
                severity="WARNING",
                category="Memória",
                title="ECC Disponível mas Desabilitado na BIOS",
                detail=(
                    f"SPD detectado em {len(data.spd_addresses)} slot(s) "
                    f"({', '.join(data.spd_addresses)}). O EDAC confirma que há DIMMs com "
                    f"capacidade ECC mas a função está desabilitada. Para habilitar: BIOS → "
                    f"Advanced → Memory Configuration → ECC Mode → Enabled."
                ),
                evidence=edac_disabled_lines[:2],
                fix_available=False,
            ))

    # CE: padrão preciso (não bater em "device")
    ce_errors = _find_lines(logs, r"EDAC.*\bCE\b.*error|EDAC.*HANDLING CE|EDAC.*correctable error")
    if ce_errors:
        findings.append(Finding(
            severity="WARNING",
            category="Memória",
            title=f"EDAC — Erros de Memória Corrigíveis ({len(ce_errors)})",
            detail="Erros corrigíveis de memória (CE) detectados via EDAC. Indica degradação gradual de módulo RAM.",
            evidence=ce_errors[:5],
        ))

    ue_errors = _find_lines(logs, r"EDAC.*UE.*error")
    if ue_errors:
        findings.append(Finding(
            severity="CRITICAL",
            category="Memória",
            title=f"EDAC — Erros de Memória Não-Corrigíveis ({len(ue_errors)})",
            detail="Erros não-corrigíveis de memória (UE) detectados. Indica falha grave de hardware RAM. Execute memtest86+.",
            evidence=ue_errors[:5],
        ))

    return findings


def _rule_budget_board_ram(data: SystemData) -> list[Finding]:
    """
    Detecta kit X99 budget e documenta as características conhecidas
    da RAM que acompanha esses kits.
    """
    findings = []
    if not data.is_budget_board:
        return findings

    board_label = f"{data.board_vendor} {data.board_product}".strip()
    spd_ok = bool(data.spd_addresses)

    if not spd_ok:
        findings.append(Finding(
            severity="INFO",
            category="RAM / Placa-mãe",
            title=f"Kit Budget X99 Detectado — SPD Ausente (normal)",
            detail=(
                f"Placa '{board_label}' identificada como kit budget X99. "
                f"Os DIMMs que acompanham esses kits tipicamente não possuem EEPROM SPD "
                f"funcional (endereços 0x50–0x57 não respondem no SMBus), e o Part Number "
                f"aparece em branco no dmidecode. O BIOS usa parâmetros hardcoded no lugar "
                f"do SPD — a RAM funciona normalmente, mas sem identificação de fabricante "
                f"ou suporte a ECC. Não indica falha de hardware."
            ),
        ))

    return findings


def _rule_mce(data: SystemData) -> list[Finding]:
    findings = []
    logs = _all_logs(data)
    matches = _find_lines(logs, r"mce:.*HARDWARE ERROR|Machine Check Exception|mce: \[Hardware Error\]")
    if matches:
        findings.append(Finding(
            severity="CRITICAL",
            category="Hardware",
            title=f"MCE — Machine Check Exception ({len(matches)} ocorrência(s))",
            detail="Erros de hardware de baixo nível (MCE) detectados pelo CPU. Pode indicar falha de CPU, memória ou barramento.",
            evidence=matches[:5],
        ))
    return findings


def _rule_usb_resets(data: SystemData) -> list[Finding]:
    findings = []
    logs = data.journal_current or data.dmesg
    pattern = r"usb (\S+): reset (full|high|super)-speed USB device"
    matches = re.findall(pattern, logs, re.I)

    from collections import Counter
    device_counts = Counter(dev for dev, _ in matches)
    for dev, count in device_counts.items():
        if count >= 10:
            # Tentar identificar o device
            id_pat = rf"usb {re.escape(dev)}.*idVendor=(\w+).*idProduct=(\w+)"
            id_m = re.search(id_pat, logs, re.I)
            desc = f"dispositivo {dev}"
            if id_m:
                desc = f"{dev} (vendor={id_m.group(1)}, product={id_m.group(2)})"
            findings.append(Finding(
                severity="WARNING",
                category="USB",
                title=f"USB — Resets Excessivos: {desc} ({count}x)",
                detail=f"O dispositivo USB {desc} foi resetado {count} vezes neste boot. Indica cabo defeituoso, porta com problema ou driver instável.",
                fix_id=f"usb_autosuspend_{dev.replace('/', '_')}",
                fix_available=True,
            ))

    return findings


def _rule_usb_disconnect_loop(data: SystemData) -> list[Finding]:
    findings = []
    logs = data.journal_current or data.dmesg
    pattern = r"usb (\S+): USB disconnect"
    matches = re.findall(pattern, logs, re.I)
    from collections import Counter
    counts = Counter(matches)
    for dev, count in counts.items():
        if count >= 5:
            findings.append(Finding(
                severity="WARNING",
                category="USB",
                title=f"USB — Loop de Desconexão: {dev} ({count}x)",
                detail=f"O dispositivo USB {dev} se desconectou e reconectou {count} vezes. Provável problema de cabo ou alimentação.",
            ))
    return findings


def _rule_nvme_unchecked(data: SystemData) -> list[Finding]:
    findings = []
    logs = _all_logs(data)
    matches = _find_lines(logs, r"nvme.*using unchecked data buffer")
    if matches:
        findings.append(Finding(
            severity="INFO",
            category="Disco",
            title="NVMe — Buffer Não-Checado (baixo impacto)",
            detail="O driver NVMe está usando 'unchecked data buffer'. Impacto baixo em SSDs modernos; pode ser ignorado na maioria dos casos.",
            evidence=matches[:3],
        ))
    return findings


def _rule_disk_io_errors(data: SystemData) -> list[Finding]:
    findings = []
    logs = _all_logs(data)
    patterns = [
        r"I/O error.*\(device (sd|nvme|hd)\w+\)",
        r"end_request: I/O error",
        r"Buffer I/O error on dev",
    ]
    for p in patterns:
        matches = _find_lines(logs, p)
        if matches:
            findings.append(Finding(
                severity="CRITICAL",
                category="Disco",
                title=f"Erros de I/O em Disco ({len(matches)} ocorrência(s))",
                detail="Erros de leitura/escrita detectados no disco. Risco de perda de dados. Verifique S.M.A.R.T. imediatamente.",
                evidence=matches[:5],
            ))
            break
    return findings


def _rule_filesystem_errors(data: SystemData) -> list[Finding]:
    findings = []
    logs = _all_logs(data)
    matches = _find_lines(logs, r"EXT4-fs error|XFS.*error|BTRFS.*error")
    if matches:
        findings.append(Finding(
            severity="WARNING",
            category="Disco",
            title=f"Erros de Filesystem ({len(matches)} ocorrência(s))",
            detail="O kernel reportou erros no filesystem. Execute fsck no próximo boot.",
            evidence=matches[:5],
        ))
    return findings


def _rule_temperature(data: SystemData) -> list[Finding]:
    """Analisa temperaturas via hwmon e sensors."""
    findings = []

    # Identificar sensores por nome do hwmon
    import glob, os
    hwmon_names: dict[str, str] = {}  # hwmonN -> nome do chip
    for name_path in glob.glob("/sys/class/hwmon/hwmon*/name"):
        content = ""
        try:
            with open(name_path) as f:
                content = f.read().strip()
        except Exception:
            pass
        hwmon_id = os.path.basename(os.path.dirname(name_path))
        hwmon_names[hwmon_id] = content

    gpu_temps: list[float] = []
    cpu_temps: list[float] = []

    for path, val_str in data.hwmon_temps.items():
        try:
            val_mc = int(val_str)
            val_c = val_mc / 1000.0
        except ValueError:
            continue

        hwmon_id = path.split("/")[5]  # /sys/class/hwmon/hwmonX/temp..
        chip_name = hwmon_names.get(hwmon_id, "")

        if re.search(r"amdgpu|radeon|nouveau|nvidia", chip_name, re.I):
            gpu_temps.append(val_c)
        elif re.search(r"coretemp|k10temp|zenpower|cpu", chip_name, re.I):
            cpu_temps.append(val_c)

    if gpu_temps:
        max_gpu = max(gpu_temps)
        if max_gpu > 90:
            findings.append(Finding(
                severity="CRITICAL",
                category="Temperatura",
                title=f"GPU Superaquecendo: {max_gpu:.0f}°C",
                detail="Temperatura da GPU acima de 90°C. Risco de dano permanente. Verifique cooler, pasta térmica e fluxo de ar.",
            ))
        elif max_gpu > 80:
            findings.append(Finding(
                severity="WARNING",
                category="Temperatura",
                title=f"GPU Temperatura Alta: {max_gpu:.0f}°C",
                detail="Temperatura da GPU entre 80°C e 90°C. Monitorar durante carga.",
            ))

    if cpu_temps:
        max_cpu = max(cpu_temps)
        if max_cpu > 95:
            findings.append(Finding(
                severity="CRITICAL",
                category="Temperatura",
                title=f"CPU Superaquecendo: {max_cpu:.0f}°C",
                detail="Temperatura de CPU acima de 95°C. Checar cooler e pasta térmica imediatamente.",
            ))
        elif max_cpu > 85:
            findings.append(Finding(
                severity="WARNING",
                category="Temperatura",
                title=f"CPU Temperatura Alta: {max_cpu:.0f}°C",
                detail="Temperatura de CPU entre 85°C e 95°C.",
            ))

    return findings


def _rule_crash_loop(data: SystemData) -> list[Finding]:
    """Detecta padrão de múltiplos boots rápidos (crash loop)."""
    findings = []
    boots = data.boot_history

    if len(boots) < 3:
        return findings

    # Boots com duração suspeita (< 5 minutos)
    short_boots = [b for b in boots if b["duration_min"] is not None and b["duration_min"] < 5]

    if short_boots:
        details = []
        for b in short_boots[:5]:
            dur = f"{b['duration_min']:.1f}min" if b['duration_min'] is not None else "?"
            details.append(f"Boot {b['idx']}: {b['start']} → {b['end']} ({dur})")
        findings.append(Finding(
            severity="CRITICAL" if len(short_boots) >= 3 else "WARNING",
            category="Boot",
            title=f"Boots de Curta Duração: {len(short_boots)} sessão(ões) < 5 min",
            detail=(
                f"Detectado {len(short_boots)} boot(s) com duração inferior a 5 minutos, "
                "indicando provável crash loop ou instabilidade grave."
            ),
            evidence=details,
        ))

    # Muitos boots em janela de 2 horas
    now = datetime.now()
    recent = [b for b in boots if b["start_dt"] is not None and
              (now - b["start_dt"].replace(tzinfo=None)).total_seconds() < 7200]
    if len(recent) >= 4:
        findings.append(Finding(
            severity="CRITICAL",
            category="Boot",
            title=f"Múltiplos Boots em 2 Horas: {len(recent)} boots",
            detail=f"Detectado {len(recent)} boots nas últimas 2 horas. Padrão consistente com crash loop.",
        ))

    return findings


def _rule_kernel_panic_config(data: SystemData) -> list[Finding]:
    """Verifica configuração de reboot automático após kernel panic."""
    findings = []
    try:
        val = int(data.kernel_panic or "0")
    except ValueError:
        val = 0

    if val == 0:
        findings.append(Finding(
            severity="INFO",
            category="Configuração",
            title="Kernel Panic sem Reboot Automático (kernel.panic=0)",
            detail="O sistema não está configurado para reiniciar automaticamente após um kernel panic. Considere definir kernel.panic=10.",
            fix_id="kernel_panic_reboot",
            fix_available=True,
        ))
    return findings


def _rule_amdgpu_sdma_params(data: SystemData) -> list[Finding]:
    """
    Verifica se os parâmetros de contorno para instabilidade do SDMA (Navi 10/14 e similares)
    estão presentes no cmdline do kernel. Emite WARNING se GPU AMD estiver presente e
    os parâmetros críticos de estabilidade estiverem ausentes.
    """
    findings = []
    if data.gpu_vendor != "amd":
        return findings

    cmdline = data.cmdline

    # Parâmetros de estabilidade e seus valores esperados
    recommended: list[tuple[str, str, str]] = [
        ("amdgpu.gpu_recovery",   "1",    "habilita reset de GPU em lockup"),
        ("amdgpu.lockup_timeout", "4000", "detecta lockup em 4s (padrão 10s é muito longo)"),
        ("amdgpu.vm_update_mode", "3",    "força CPU para atualizações de VM (contorna bug SDMA)"),
        ("amdgpu.runpm",          "0",    "desativa BACO runtime PM (causa freeze no SDMA)"),
    ]

    missing_or_wrong: list[str] = []
    for key, expected_val, reason in recommended:
        m = re.search(rf'{re.escape(key)}=(\S+)', cmdline)
        if not m:
            missing_or_wrong.append(f"{key}={expected_val}  [{reason}]")
        elif m.group(1) != expected_val:
            missing_or_wrong.append(f"{key}={expected_val}  [atual: {m.group(1)}, {reason}]")

    if missing_or_wrong:
        findings.append(Finding(
            severity="WARNING",
            category="GPU / Driver",
            title=f"AMDGPU — Parâmetros de Estabilidade SDMA Ausentes/Incorretos ({len(missing_or_wrong)})",
            detail=(
                "GPU AMD detectada sem os parâmetros recomendados para estabilidade do SDMA. "
                "Esses parâmetros reduzem a ocorrência de 'Fence fallback timer expired on ring sdma0' "
                "e previnem freezes causados pelo runtime PM (BACO)."
            ),
            evidence=missing_or_wrong,
            fix_id="amdgpu_recovery",
            fix_available=True,
        ))
    return findings


def _rule_sysrq_config(data: SystemData) -> list[Finding]:
    """
    Verifica se o SysRq está totalmente habilitado (kernel.sysrq=1).
    SysRq é essencial para recuperação manual quando o sistema trava
    (sequência REISUB: sync → remount-ro → reboot).
    """
    findings = []
    sysrq_path = "/proc/sys/kernel/sysrq"
    try:
        with open(sysrq_path) as f:
            val = int(f.read().strip())
    except Exception:
        val = -1

    if val == 1:
        return findings  # totalmente habilitado — OK

    if val == 0:
        severity = "WARNING"
        detail = (
            "SysRq está completamente desabilitado (kernel.sysrq=0). "
            "Sem SysRq, não é possível usar Alt+SysRq+B para reboot de emergência "
            "quando o sistema trava. Habilite com kernel.sysrq=1."
        )
    elif val > 1:
        severity = "INFO"
        detail = (
            f"SysRq está parcialmente habilitado (kernel.sysrq={val}). "
            "Para acesso completo à sequência REISUB (recuperação de emergência), "
            "configure kernel.sysrq=1."
        )
    else:
        return findings  # não conseguiu ler — não reportar

    findings.append(Finding(
        severity=severity,
        category="Configuração",
        title=f"SysRq não está totalmente habilitado (valor atual: {val})",
        detail=detail,
        fix_id="sysrq",
        fix_available=True,
    ))
    return findings


# ── Entrada principal ─────────────────────────────────────────────────────────

ALL_RULES = [
    _rule_amdgpu_fence_timeout,
    _rule_amdgpu_gpu_reset,
    _rule_amdgpu_vram_error,
    _rule_gpu_driver_missing,
    _rule_amdgpu_sdma_params,
    _rule_kernel_panic,
    _rule_lockup,
    _rule_oom,
    _rule_unclean_shutdown,
    _rule_edac_ecc,
    _rule_budget_board_ram,
    _rule_mce,
    _rule_usb_resets,
    _rule_usb_disconnect_loop,
    _rule_nvme_unchecked,
    _rule_disk_io_errors,
    _rule_filesystem_errors,
    _rule_temperature,
    _rule_crash_loop,
    _rule_kernel_panic_config,
    _rule_sysrq_config,
]


def analyze(data: SystemData) -> list[Finding]:
    """Aplica todas as regras de detecção e retorna a lista de Findings."""
    findings: list[Finding] = []
    for rule in ALL_RULES:
        try:
            results = rule(data)
            findings.extend(results)
        except Exception as e:
            # Nunca deixar uma regra travar a análise
            findings.append(Finding(
                severity="INFO",
                category="Interno",
                title=f"Erro interno na regra {rule.__name__}",
                detail=str(e),
            ))

    # Ordenar: CRITICAL primeiro, depois WARNING, depois INFO
    order = {"CRITICAL": 0, "WARNING": 1, "INFO": 2}
    findings.sort(key=lambda f: order.get(f.severity, 3))
    return findings
