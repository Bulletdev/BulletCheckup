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
Geração do relatório em Markdown e saída colorida no terminal.
"""

from __future__ import annotations

import os
import re
import glob
from datetime import datetime
from pathlib import Path
from typing import Optional

from .collector import SystemData
from .analyzer import Finding
from .repairer import FixResult
from .utils import (
    bar, section, c_critical, c_warning, c_info, c_ok, c_bold, c_dim,
    c_header, severity_color, now_str, timestamp_str, color, C,
)


# ── Terminal ───────────────────────────────────────────────────────────────────

BANNER = """\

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
>    """


def print_banner() -> None:
    print(color(BANNER, C.BOLD, C.B_CYAN))
    print()


def print_findings_terminal(findings: list[Finding]) -> None:
    print(section("FINDINGS"))
    print()

    if not findings:
        print(c_ok("  Nenhum problema detectado."))
        return

    for f in findings:
        badge = f"[{f.severity}]"
        colored_badge = severity_color(f.severity, f"{badge:<10}")
        print(f" {colored_badge} {c_bold(f.category)} — {f.title}")

        if f.evidence:
            for ev in f.evidence[:2]:
                print(c_dim(f"            {ev[:100]}"))

        if f.fix_available:
            fix_note = c_ok(f"fix disponível: {f.fix_id}")
            print(f"            {fix_note}")
        print()


def print_summary_terminal(findings: list[Finding], fix_results: list[FixResult]) -> None:
    n_critical = sum(1 for f in findings if f.severity == "CRITICAL")
    n_warning  = sum(1 for f in findings if f.severity == "WARNING")
    n_info     = sum(1 for f in findings if f.severity == "INFO")

    if n_critical > 0:
        status = c_critical("INSTAVEL")
    elif n_warning > 0:
        status = c_warning("DEGRADADO")
    else:
        status = c_ok("ESTAVEL")

    print(bar("━"))
    print(f" RESUMO: "
          f"{c_critical(str(n_critical) + ' CRITICAL')} | "
          f"{c_warning(str(n_warning) + ' WARNING')} | "
          f"{c_info(str(n_info) + ' INFO')}")
    print(f" Status: {status}")
    print(bar("━"))
    print()

    if fix_results:
        applied = [r for r in fix_results if r.success and not r.dry_run]
        if applied:
            print(c_ok(f"  {len(applied)} fix(es) aplicado(s) com sucesso."))
            for r in applied:
                print(c_dim(f"    • {r.fix_id}: {r.message}"))
            print()


def print_report_path(path: str) -> None:
    print(c_ok(f"  Salvo em: {path}"))
    print()


# ── Markdown ───────────────────────────────────────────────────────────────────

def _overall_status(findings: list[Finding]) -> str:
    if any(f.severity == "CRITICAL" for f in findings):
        return "INSTAVEL"
    if any(f.severity == "WARNING" for f in findings):
        return "DEGRADADO"
    return "ESTAVEL"


def _get_cpu_info(data: SystemData) -> tuple[str, str]:
    """Retorna (modelo, cores) do /proc/cpuinfo."""
    model = ""
    cores = "?"
    threads = "?"
    for line in data.cpuinfo.splitlines():
        if "model name" in line and not model:
            model = line.split(":", 1)[1].strip()
        if "cpu cores" in line:
            cores = line.split(":", 1)[1].strip()
        if "siblings" in line:
            threads = line.split(":", 1)[1].strip()
    return model, f"{cores} físicos / {threads} threads"


def _get_gpu_info(data: SystemData) -> str:
    """Extrai modelo da GPU do lspci."""
    for line in data.lspci.splitlines():
        if re.search(r"VGA|3D controller|Display", line, re.I):
            return line.strip()
    return data.gpu_pci_info.strip() or "Não detectada"


def _get_ram_total(data: SystemData) -> str:
    m = re.search(r"MemTotal:\s+(\d+) kB", data.meminfo)
    if m:
        kb = int(m.group(1))
        gb = kb / 1024 / 1024
        return f"{gb:.1f} GB"
    return "?"


def _has_ecc(data: SystemData) -> str:
    """Retorna string descritiva do estado ECC com contexto de SPD/board."""
    spd_ok = bool(data.spd_addresses)
    budget = data.is_budget_board
    board  = f"{data.board_vendor} {data.board_product}".strip()

    # Kit budget sem SPD: ECC não suportado — prioridade máxima
    if budget and not spd_ok:
        return (
            f"Não suportado — kit budget ({board}), SPD ausente no SMBus. "
            "Comportamento esperado."
        )

    # ECC confirmada habilitada (dmidecode)
    if re.search(r"Error Correction Type.*(Single|Multi|ECC)", data.dmidecode_memory, re.I):
        return "**Habilitada**"

    # ECC explicitamente None (dmidecode)
    if re.search(r"Error Correction Type.*None", data.dmidecode_memory, re.I):
        if spd_ok:
            return f"Disponível mas desabilitada na BIOS (SPD OK em {', '.join(data.spd_addresses)})"
        return "Não habilitado (`Error Correction Type: None`)"

    # SPD ausente em placa não-budget
    if not spd_ok:
        return "Não detectado — SPD ausente no SMBus (0x50–0x57 vazios)"

    return "Indeterminado"


def _get_spd_status(data: SystemData) -> str:
    """Retorna descrição do estado do SPD no SMBus."""
    if not data.i2c_buses:
        return "i2cdetect não disponível"
    if not data.spd_bus:
        return "SMBus I801 não encontrado nos buses i2c"
    if data.spd_addresses:
        return f"OK — {len(data.spd_addresses)} DIMM(s) respondendo ({', '.join(data.spd_addresses)})"
    return f"Ausente — 0x50–0x57 vazios no bus {data.spd_bus} (SMBus I801)"


def _get_board_info(data: SystemData) -> str:
    """Retorna string descritiva da placa-mãe."""
    vendor  = data.board_vendor  or "?"
    product = data.board_product or "?"
    budget  = " *(kit budget)*" if data.is_budget_board else ""
    return f"{vendor} — {product}{budget}"


def _get_gpu_temp(data: SystemData) -> str:
    import glob as g
    for path, val in data.hwmon_temps.items():
        hwmon_id = path.split("/")[5]
        name_path = f"/sys/class/hwmon/{hwmon_id}/name"
        try:
            with open(name_path) as f:
                name = f.read().strip()
        except Exception:
            name = ""
        if re.search(r"amdgpu|radeon|nouveau|nvidia", name, re.I):
            try:
                return f"{int(val) / 1000:.0f}°C"
            except Exception:
                pass
    return "N/A"


def _get_amdgpu_params_str(data: SystemData) -> str:
    if not data.amdgpu_params:
        return "N/A"
    relevant = ["gpu_recovery", "lockup_timeout", "dpm", "dc"]
    parts = [f"`{k}={data.amdgpu_params[k]}`" for k in relevant if k in data.amdgpu_params]
    return ", ".join(parts) or "N/A"


def _boot_table(data: SystemData) -> str:
    boots = data.boot_history[:10]
    if not boots:
        return "_Histórico de boots não disponível._\n"

    lines = ["| Boot | Início | Fim | Duração | Status |",
             "|------|--------|-----|---------|--------|"]
    for b in boots:
        dur = f"{b['duration_min']:.0f}min" if b['duration_min'] is not None else "?"
        if b['duration_min'] is not None and b['duration_min'] < 5:
            status = "**SUSPEITO (crash?)**"
        else:
            status = "Normal"
        start = b['start'].split(".")[0] if b['start'] else "?"
        end   = b['end'].split(".")[0] if b['end'] else "?"
        lines.append(f"| {b['idx']} | {start} | {end} | {dur} | {status} |")
    return "\n".join(lines) + "\n"


def generate_markdown(
    data: SystemData,
    findings: list[Finding],
    fix_results: Optional[list[FixResult]] = None,
) -> str:
    fix_results = fix_results or []
    n_critical = sum(1 for f in findings if f.severity == "CRITICAL")
    n_warning  = sum(1 for f in findings if f.severity == "WARNING")
    n_info     = sum(1 for f in findings if f.severity == "INFO")
    status     = _overall_status(findings)

    cpu_model, cpu_cores = _get_cpu_info(data)

    lines: list[str] = []

    # ── Cabeçalho ──────────────────────────────────────────────────────────────
    lines += [
        "# BulletCheckup Report",
        f"**Data:** {now_str()}",
        f"**Hostname:** {data.hostname}",
        f"**Kernel:** {data.kernel_version}",
        f"**Uptime:** {data.uptime.strip()}",
        "",
        "---",
        "",
        "## Resumo Executivo",
        "",
        "| Severidade | Quantidade |",
        "|---|---|",
        f"| CRITICAL | {n_critical} |",
        f"| WARNING  | {n_warning} |",
        f"| INFO     | {n_info} |",
        "",
        f"**Status geral:** {status}",
        "",
        "---",
        "",
        "## Findings",
        "",
    ]

    # ── Findings ───────────────────────────────────────────────────────────────
    if not findings:
        lines.append("_Nenhum problema detectado._\n")
    else:
        for f in findings:
            lines.append(f"### [{f.severity}] {f.category} — {f.title}")
            lines.append("")
            lines.append(f"**Categoria:** {f.category}")
            if f.evidence:
                lines.append("")
                lines.append("**Evidência no log:**")
                lines.append("```")
                for ev in f.evidence[:5]:
                    lines.append(ev)
                lines.append("```")
            lines.append("")
            lines.append(f"**Detalhe:** {f.detail}")
            lines.append("")
            if f.fix_available:
                applied = f.fix_applied
                fix_status = f"Sim (automático com --auto-fix)"
                applied_str = f"Sim ({f.fix_applied_at})" if applied else "Não"
                lines.append(f"**Fix disponível:** {fix_status}")
                lines.append(f"**Fix aplicado:** {applied_str}")
            lines.append("")
            lines.append("---")
            lines.append("")

    # ── Histórico de boots ─────────────────────────────────────────────────────
    lines += [
        "## Histórico de Boots (Últimos 10)",
        "",
        _boot_table(data),
        "---",
        "",
    ]

    # ── Hardware ───────────────────────────────────────────────────────────────
    lines += [
        "## Hardware",
        "",
        "### Placa-mãe",
        f"- {_get_board_info(data)}",
        "",
        "### CPU",
        f"- Modelo: {cpu_model}",
        f"- Cores: {cpu_cores}",
        "",
        "### GPU",
        f"- {_get_gpu_info(data)}",
        f"- Driver: {data.lsmod_gpu.split()[0] if data.lsmod_gpu else 'N/A'}",
        f"- Temperatura atual: {_get_gpu_temp(data)}",
        f"- Parâmetros ativos: {_get_amdgpu_params_str(data)}",
        "",
        "### Memória",
        f"- Total: {_get_ram_total(data)}",
        f"- ECC: {_has_ecc(data)}",
        f"- SPD (SMBus): {_get_spd_status(data)}",
        "",
        "### Armazenamento",
        f"```",
        data.lsblk,
        f"```",
        "",
        "---",
        "",
    ]

    # ── Fixes aplicados ────────────────────────────────────────────────────────
    applied_fixes = [r for r in fix_results if r.success and not r.dry_run]
    lines.append("## Fixes Aplicados Nesta Sessão")
    lines.append("")
    if applied_fixes:
        lines.append("| Fix | Arquivos Modificados | Backups |")
        lines.append("|---|---|---|")
        for r in applied_fixes:
            files = ", ".join(r.files_modified) or "-"
            backups = ", ".join(r.backups) or "-"
            lines.append(f"| {r.fix_id} | {files} | {backups} |")
    else:
        lines.append("_Nenhum fix aplicado nesta sessão._")
    lines += ["", "---", ""]

    # ── Recomendações manuais ──────────────────────────────────────────────────
    lines.append("## Recomendações Manuais")
    lines.append("")

    manual_recs = _build_manual_recs(data, findings)
    for i, rec in enumerate(manual_recs, 1):
        lines.append(f"{i}. {rec}")

    lines += [
        "",
        "---",
        "",
        "*Gerado por BulletCheckup v1.0*",
    ]

    return "\n".join(lines)


def _build_manual_recs(data: SystemData, findings: list[Finding]) -> list[str]:
    recs = []
    cats = {f.category for f in findings}
    sevs = {f.severity for f in findings}

    if any("ECC" in f.title for f in findings):
        recs.append("**Habilitar ECC na BIOS** — Entrar na BIOS (DEL/F2), procurar *Memory Configuration > ECC Mode*")

    if "Hardware" in cats or "Memória" in cats:
        recs.append("**Executar memtest86+** — Testar memória RAM por 1+ ciclo completo")

    if "GPU / Driver" in cats:
        recs.append("**Verificar conexão física da GPU** — Limpar slot PCIe, reconectar cabos de alimentação")
        recs.append("**Atualizar firmware da GPU** — Verificar `amdvlk`/ROCm no repositório AMD")

    recs.append("**Manter kernel atualizado** — `sudo apt update && sudo apt upgrade`")

    if "Disco" in cats and "CRITICAL" in sevs:
        recs.append("**Verificar S.M.A.R.T. do disco** — `sudo smartctl -a /dev/nvme0n1`")

    kernels = data.available_kernels
    if len(kernels) > 1:
        recs.append(f"**Kernels disponíveis:** {', '.join(k.replace('/boot/vmlinuz-', '') for k in kernels[:3])}")

    return recs


def save_report(content: str, output_dir: str) -> str:
    """Salva o relatório em output_dir e retorna o caminho completo."""
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    filename = f"{timestamp_str()}_report.md"
    full_path = os.path.join(output_dir, filename)
    with open(full_path, "w", encoding="utf-8") as f:
        f.write(content)
    return full_path
