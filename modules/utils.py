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
Helpers: cores ANSI, runner de comandos, formatação.
"""

import subprocess
import sys
import os
from datetime import datetime


# ── Cores ANSI ────────────────────────────────────────────────────────────────

class C:
    RESET   = "\033[0m"
    BOLD    = "\033[1m"
    DIM     = "\033[2m"

    RED     = "\033[31m"
    GREEN   = "\033[32m"
    YELLOW  = "\033[33m"
    BLUE    = "\033[34m"
    MAGENTA = "\033[35m"
    CYAN    = "\033[36m"
    WHITE   = "\033[37m"

    B_RED     = "\033[91m"
    B_GREEN   = "\033[92m"
    B_YELLOW  = "\033[93m"
    B_BLUE    = "\033[94m"
    B_CYAN    = "\033[96m"
    B_WHITE   = "\033[97m"


def _no_color() -> bool:
    return not sys.stdout.isatty() or os.environ.get("NO_COLOR") is not None


def color(text: str, *codes: str) -> str:
    if _no_color():
        return text
    return "".join(codes) + text + C.RESET


def c_critical(text: str) -> str:
    return color(text, C.BOLD, C.B_RED)

def c_warning(text: str) -> str:
    return color(text, C.BOLD, C.B_YELLOW)

def c_info(text: str) -> str:
    return color(text, C.CYAN)

def c_ok(text: str) -> str:
    return color(text, C.B_GREEN)

def c_dim(text: str) -> str:
    return color(text, C.DIM)

def c_bold(text: str) -> str:
    return color(text, C.BOLD)

def c_header(text: str) -> str:
    return color(text, C.BOLD, C.B_BLUE)

def severity_color(severity: str, text: str) -> str:
    if severity == "CRITICAL":
        return c_critical(text)
    elif severity == "WARNING":
        return c_warning(text)
    else:
        return c_info(text)


# ── Runner de comandos ────────────────────────────────────────────────────────

def run(cmd: list[str] | str, timeout: int = 30, shell: bool = False) -> tuple[str, str, int]:
    """
    Executa um comando e retorna (stdout, stderr, returncode).
    Nunca levanta exceção — falha silenciosa com returncode != 0.
    """
    try:
        result = subprocess.run(
            cmd,
            shell=shell,
            capture_output=True,
            text=True,
            timeout=timeout,
            errors="replace",
        )
        return result.stdout, result.stderr, result.returncode
    except subprocess.TimeoutExpired:
        return "", f"[timeout após {timeout}s]", -1
    except FileNotFoundError:
        cmd_str = cmd if isinstance(cmd, str) else cmd[0]
        return "", f"[comando não encontrado: {cmd_str}]", -1
    except Exception as e:
        return "", f"[erro: {e}]", -1


def run_out(cmd: list[str] | str, timeout: int = 30, shell: bool = False) -> str:
    """Retorna apenas stdout; string vazia se falhar."""
    stdout, _, _ = run(cmd, timeout=timeout, shell=shell)
    return stdout.strip()


def command_exists(cmd: str) -> bool:
    """Verifica se um comando está disponível no PATH."""
    stdout, _, rc = run(["which", cmd], timeout=5)
    return rc == 0


def read_file(path: str) -> str:
    """Lê um arquivo do sistema; retorna string vazia se não existir."""
    try:
        with open(path, "r", errors="replace") as f:
            return f.read()
    except Exception:
        return ""


def read_glob(pattern: str) -> dict[str, str]:
    """Lê todos os arquivos que casam com um glob; retorna {path: conteúdo}."""
    import glob
    result = {}
    for path in sorted(glob.glob(pattern)):
        content = read_file(path)
        if content:
            result[path] = content
    return result


# ── Formatação ────────────────────────────────────────────────────────────────

def bar(char: str = "─", width: int = 50) -> str:
    return char * width


def section(title: str, width: int = 50) -> str:
    return f"\n{bar('━', width)}\n {c_bold(title)}\n{bar('━', width)}"


def status_line(label: str, ok: bool = True) -> str:
    icon = c_ok("✓") if ok else color("✗", C.B_RED)
    return f"  {icon} {label}"


def progress(label: str) -> str:
    return f"  {color('~', C.CYAN)} {label}"


def timestamp_str() -> str:
    return datetime.now().strftime("%Y-%m-%d_%H-%M")


def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")
