#!/usr/bin/env python3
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
>                 Diagnóstico e Auto-Reparo de Sistema Linux

Uso:
  sudo python3 bulletcheckup.py [opções]

Requer Python 3.11+
"""

import argparse
import os
import sys
import time

# Garantir que o diretório do script está no path para imports relativos
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from modules.collector import collect
from modules.analyzer  import analyze, Finding
from modules.repairer  import apply_fix, list_fixes, FixResult, AVAILABLE_FIXES
from modules.reporter  import (
    print_banner, print_findings_terminal, print_summary_terminal,
    print_report_path, generate_markdown, save_report,
)
from modules.utils import (
    c_ok, c_warning, c_critical, c_dim, c_bold, c_info, progress,
    status_line, section, bar, now_str, color, C,
)


DEFAULT_REPORTS_DIR = os.path.join(SCRIPT_DIR, "reports")


# ── Argumentos CLI ─────────────────────────────────────────────────────────────

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="bulletcheckup",
        description="BulletCheckup — Diagnóstico e auto-reparo de sistema Linux",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Exemplos:
  sudo python3 bulletcheckup.py                    # Diagnóstico completo
  sudo python3 bulletcheckup.py --auto-fix         # Diagnóstico + aplicar fixes
  sudo python3 bulletcheckup.py --dry-run          # Ver o que seria corrigido
  sudo python3 bulletcheckup.py --boot -5          # Analisar últimos 5 boots
  sudo python3 bulletcheckup.py --fix amdgpu_recovery  # Fix específico
  sudo python3 bulletcheckup.py --list-fixes       # Listar fixes disponíveis
  sudo python3 bulletcheckup.py --watch            # Monitoramento contínuo
        """,
    )

    p.add_argument(
        "--auto-fix",
        action="store_true",
        help="Aplicar correções seguras automaticamente",
    )
    p.add_argument(
        "--fix",
        metavar="NOME",
        help="Aplicar um fix específico pelo nome",
    )
    p.add_argument(
        "--list-fixes",
        action="store_true",
        help="Listar todos os fixes disponíveis",
    )
    p.add_argument(
        "--boot",
        metavar="N",
        type=int,
        default=5,
        help="Quantidade de boots anteriores a analisar (padrão: 5)",
    )
    p.add_argument(
        "--output",
        metavar="DIR",
        default=DEFAULT_REPORTS_DIR,
        help=f"Diretório para salvar o relatório (padrão: {DEFAULT_REPORTS_DIR})",
    )
    p.add_argument(
        "--no-report",
        action="store_true",
        help="Não gerar arquivo .md, apenas exibir no terminal",
    )
    p.add_argument(
        "--verbose",
        action="store_true",
        help="Mostrar dados brutos coletados",
    )
    p.add_argument(
        "--dry-run",
        action="store_true",
        help="Simular fixes sem aplicar (mostra o que seria feito)",
    )
    p.add_argument(
        "--watch",
        action="store_true",
        help="Modo contínuo: rodar a cada 30min e alertar se novo problema",
    )
    return p


# ── Lógica principal ───────────────────────────────────────────────────────────

def check_root() -> None:
    if os.geteuid() != 0:
        print(c_warning("[AVISO] Execute com sudo para acesso completo aos logs de kernel."))
        print(c_dim("         Alguns dados podem estar incompletos sem privilégios de root.\n"))


def run_diagnosis(args: argparse.Namespace) -> tuple[list[Finding], list[FixResult], str | None]:
    """Executa coleta → análise → [fix] → relatório. Retorna (findings, fix_results, report_path)."""

    # Coleta
    print(progress("Coletando dados do sistema..."))
    data = collect(verbose=args.verbose, boots_back=args.boot)

    if args.verbose:
        print(section("DADOS BRUTOS"))
        print(c_dim(f"  Kernel: {data.kernel_version}"))
        print(c_dim(f"  GPU: {data.gpu_vendor} — {data.gpu_pci_info.strip()[:80]}"))
        print(c_dim(f"  Parâmetros GRUB: {data.cmdline[:120]}"))
        print()

    # Análise
    print(progress("Analisando..."))
    findings = analyze(data)
    print()

    # Exibir findings no terminal
    print_findings_terminal(findings)

    # Fixes
    fix_results: list[FixResult] = []

    if args.fix:
        _print_fix_header(args.fix, args.dry_run)
        result = apply_fix(args.fix, dry_run=args.dry_run)
        fix_results.append(result)
        _print_fix_result(result)
        # Marcar finding correspondente
        for f in findings:
            if f.fix_id == args.fix:
                f.fix_applied = result.success and not result.dry_run
                f.fix_applied_at = result.applied_at

    elif args.auto_fix or args.dry_run:
        fixable = [f for f in findings if f.fix_available and f.fix_id]
        if fixable:
            mode_label = "[DRY-RUN]" if args.dry_run else "[AUTO-FIX]"
            print(section(f"{mode_label} Aplicando fixes"))
            print()
            for f in fixable:
                _print_fix_header(f.fix_id, args.dry_run)
                result = apply_fix(f.fix_id, dry_run=args.dry_run)
                fix_results.append(result)
                _print_fix_result(result)
                if result.success and not result.dry_run:
                    f.fix_applied = True
                    f.fix_applied_at = result.applied_at

    # Sumário
    print_summary_terminal(findings, fix_results)

    # Relatório
    report_path: str | None = None
    if not args.no_report:
        print(progress("Gerando relatório..."))
        md = generate_markdown(data, findings, fix_results)
        report_path = save_report(md, args.output)
        print_report_path(report_path)

    # Dica final
    fixable_count = sum(1 for f in findings if f.fix_available and not f.fix_applied)
    if fixable_count > 0 and not args.auto_fix and not args.dry_run and not args.fix:
        print(c_dim(f"Dica: {fixable_count} fix(es) disponível(is) — rode com --auto-fix para aplicar."))
        print()

    return findings, fix_results, report_path


def _print_fix_header(fix_id: str, dry_run: bool) -> None:
    label = "[DRY-RUN]" if dry_run else "[FIX]"
    print(f"  {c_info(label)} {fix_id}")


def _print_fix_result(result: FixResult) -> None:
    if result.success:
        print(c_ok(f"    ✓ {result.message}"))
    else:
        print(c_critical(f"    ✗ {result.message}"))
    if result.backups:
        for bk in result.backups:
            print(c_dim(f"      Backup: {bk}"))
    print()


# ── Modo watch ─────────────────────────────────────────────────────────────────

def run_watch(args: argparse.Namespace) -> None:
    interval = 30 * 60  # 30 minutos
    prev_severities: set[str] = set()

    print(c_bold(f"Modo watch ativo (intervalo: 30 min). Ctrl+C para sair.\n"))

    while True:
        print(f"\n{c_dim(now_str())} — Executando diagnóstico...")
        findings, _, _ = run_diagnosis(args)

        current_critical = {f.title for f in findings if f.severity == "CRITICAL"}
        new_critical = current_critical - prev_severities
        if new_critical:
            print(c_critical(f"\n[ALERTA] Novos problemas CRITICAL detectados:"))
            for t in new_critical:
                print(c_critical(f"  • {t}"))
        prev_severities = current_critical

        print(c_dim(f"\nPróxima verificação em 30 minutos. Ctrl+C para sair."))
        try:
            time.sleep(interval)
        except KeyboardInterrupt:
            print("\nModo watch encerrado.")
            break


# ── Entry point ────────────────────────────────────────────────────────────────

def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    print_banner()

    # --list-fixes: apenas listar e sair
    if args.list_fixes:
        list_fixes()
        sys.exit(0)

    check_root()

    if args.watch:
        run_watch(args)
    else:
        run_diagnosis(args)


if __name__ == "__main__":
    main()
