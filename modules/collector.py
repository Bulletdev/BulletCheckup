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
Coleta de dados brutos do sistema: logs, hardware, GPU, drivers, etc.
"""

import os
import re
import socket
from datetime import datetime
from .utils import run, run_out, read_file, read_glob, command_exists, status_line, progress


class SystemData:
    """Contêiner com todos os dados coletados do sistema."""

    def __init__(self):
        # Logs
        self.journal_current: str = ""
        self.journal_prev: str = ""
        self.journal_errors: str = ""
        self.journal_boots: str = ""
        self.dmesg: str = ""

        # Hardware
        self.lspci: str = ""
        self.lsusb: str = ""
        self.dmidecode_memory: str = ""
        self.dmidecode_system: str = ""
        self.cpuinfo: str = ""
        self.meminfo: str = ""
        self.lsblk: str = ""
        self.nvme_list: str = ""

        # GPU
        self.gpu_vendor: str = ""       # "amd", "nvidia", "intel", "unknown"
        self.gpu_pci_info: str = ""
        self.amdgpu_pm_info: str = ""
        self.gpu_busy: str = ""
        self.hwmon_temps: dict[str, str] = {}   # path -> valor (miligraus)
        self.hwmon_fans: dict[str, str] = {}
        self.sensors: str = ""

        # Drivers
        self.lsmod_gpu: str = ""
        self.modinfo_amdgpu: str = ""
        self.amdgpu_params: dict[str, str] = {}

        # Sistema
        self.free_h: str = ""
        self.df_h: str = ""
        self.uptime: str = ""
        self.loadavg: str = ""
        self.vmstat: str = ""
        self.kernel_panic: str = ""
        self.kernel_panic_on_oops: str = ""
        self.sysctl_panic: str = ""

        # GRUB e kernel
        self.grub_config: str = ""
        self.cmdline: str = ""
        self.available_kernels: list[str] = []

        # Crash
        self.crash_dir: str = ""
        self.pstore_dir: str = ""
        self.unclean_count: int = 0
        self.boot_history: list[dict] = []

        # Placa-mãe e SPD
        self.dmidecode_baseboard: str = ""
        self.board_vendor: str = ""          # ex: "Machinist", "Huananzhi", "ASRock", ...
        self.board_product: str = ""         # ex: "X99-RS9", "MR9A PRO", ...
        self.is_budget_board: bool = False   # True se fabricante for de kit X99 budget
        self.i2c_buses: str = ""             # saída de i2cdetect -l
        self.spd_bus: str = ""               # bus SMBus I801 detectado (ex: "0")
        self.spd_scan: str = ""              # saída de i2cdetect -y <bus>
        self.spd_addresses: list[str] = []   # endereços 0x50-0x57 respondendo
        self.decode_dimms: str = ""          # saída de decode-dimms

        # Metadados
        self.hostname: str = ""
        self.kernel_version: str = ""
        self.collected_at: str = ""


def collect(verbose: bool = False, boots_back: int = 5) -> SystemData:
    """Coleta todos os dados do sistema. Nunca levanta exceção."""
    d = SystemData()
    d.collected_at = datetime.now().isoformat()
    d.hostname = socket.gethostname()
    d.kernel_version = run_out(["uname", "-r"])

    # ── 1.1 Logs do kernel ────────────────────────────────────────────────────
    print(progress("Coletando logs do kernel..."))

    d.journal_boots = run_out(["journalctl", "--list-boots", "--no-pager"], timeout=15)
    d.journal_current = run_out(
        ["journalctl", "-k", "--no-pager", "-b", "0"], timeout=30
    )

    # boot anterior
    d.journal_prev = run_out(
        ["journalctl", "-k", "--no-pager", "-b", "-1"], timeout=30
    )

    # todos os erros de kernel (p 3 = ERR e acima)
    d.journal_errors = run_out(
        ["journalctl", "-k", "-p", "3", "--no-pager", "-n", "500"], timeout=30
    )

    d.dmesg = run_out(["dmesg"], timeout=20)

    # Histórico de boots parseado
    d.boot_history = _parse_boot_history(d.journal_boots)

    # Contar unclean shutdowns (pesquisa nos últimos boots)
    combined_logs = d.journal_current + "\n" + d.journal_prev + "\n" + d.journal_errors
    d.unclean_count = len(re.findall(r"corrupted or uncleanly shut down", combined_logs, re.I))

    print(status_line(f"Logs do kernel (boot atual + {boots_back} anteriores)"))

    # ── 1.2 Hardware ──────────────────────────────────────────────────────────
    print(progress("Coletando informações de hardware..."))

    d.lspci  = run_out(["lspci", "-v"], timeout=15)
    d.lsusb  = run_out(["lsusb"], timeout=10)  # lsusb -v é muito lento/precisa root
    d.cpuinfo  = read_file("/proc/cpuinfo")
    d.meminfo  = read_file("/proc/meminfo")
    d.lsblk  = run_out(
        ["lsblk", "-o", "NAME,SIZE,TYPE,FSTYPE,MOUNTPOINT,MODEL,SERIAL"], timeout=10
    )

    if command_exists("dmidecode"):
        d.dmidecode_memory = run_out(["dmidecode", "-t", "memory"], timeout=15)
        d.dmidecode_system = run_out(["dmidecode", "-t", "system"], timeout=10)

    if command_exists("nvme"):
        d.nvme_list = run_out(["nvme", "list"], timeout=10)

    print(status_line("Informações de hardware (CPU, RAM, Disco)"))

    # ── 1.3 GPU ───────────────────────────────────────────────────────────────
    print(progress("Detectando GPU e sensores..."))

    gpu_line = run_out(["bash", "-c", "lspci | grep -iE 'vga|3d|display'"], timeout=10)
    d.gpu_pci_info = gpu_line

    if re.search(r"AMD|ATI|Radeon|amdgpu", gpu_line, re.I):
        d.gpu_vendor = "amd"
    elif re.search(r"NVIDIA|GeForce|Quadro", gpu_line, re.I):
        d.gpu_vendor = "nvidia"
    elif re.search(r"Intel.*Graphics|i915", gpu_line, re.I):
        d.gpu_vendor = "intel"
    else:
        d.gpu_vendor = "unknown"

    if d.gpu_vendor == "amd":
        d.amdgpu_pm_info = read_file("/sys/kernel/debug/dri/0/amdgpu_pm_info")
        busy_files = read_glob("/sys/class/drm/card*/device/gpu_busy_percent")
        d.gpu_busy = "\n".join(f"{k}: {v}" for k, v in busy_files.items())

    # Temperaturas (todos os hwmon)
    import glob
    for temp_path in sorted(glob.glob("/sys/class/hwmon/hwmon*/temp*_input")):
        val = read_file(temp_path).strip()
        if val:
            d.hwmon_temps[temp_path] = val

    for fan_path in sorted(glob.glob("/sys/class/hwmon/hwmon*/fan*_input")):
        val = read_file(fan_path).strip()
        if val:
            d.hwmon_fans[fan_path] = val

    if command_exists("sensors"):
        d.sensors = run_out(["sensors"], timeout=10)

    print(status_line("GPU e sensores de temperatura"))

    # ── 1.4 Drivers e módulos ─────────────────────────────────────────────────
    print(progress("Verificando drivers e módulos..."))

    d.lsmod_gpu = run_out(
        ["bash", "-c", "lsmod | grep -iE 'amdgpu|nvidia|i915|nouveau|radeon'"],
        timeout=5,
    )

    if d.gpu_vendor == "amd":
        d.modinfo_amdgpu = run_out(["modinfo", "amdgpu"], timeout=10)
        params = read_glob("/sys/module/amdgpu/parameters/*")
        d.amdgpu_params = {os.path.basename(k): v.strip() for k, v in params.items()}

    print(status_line("Drivers e módulos de GPU"))

    # ── 1.5 Sistema e recursos ────────────────────────────────────────────────
    print(progress("Coletando métricas do sistema..."))

    d.free_h    = run_out(["free", "-h"], timeout=5)
    d.df_h      = run_out(["df", "-h"], timeout=5)
    d.uptime    = run_out(["uptime"], timeout=5)
    d.loadavg   = read_file("/proc/loadavg")
    d.vmstat    = run_out(["vmstat", "1", "3"], timeout=15)
    d.kernel_panic         = read_file("/proc/sys/kernel/panic").strip()
    d.kernel_panic_on_oops = read_file("/proc/sys/kernel/panic_on_oops").strip()
    d.sysctl_panic = run_out(
        ["bash", "-c", "sysctl -a 2>/dev/null | grep -iE 'panic|watchdog|oops'"],
        timeout=10,
    )

    print(status_line("Métricas de sistema (memória, disco, carga)"))

    # ── 1.6 GRUB e parâmetros do kernel ──────────────────────────────────────
    d.grub_config        = read_file("/etc/default/grub")
    d.cmdline            = read_file("/proc/cmdline").strip()
    d.available_kernels  = sorted(
        glob.glob("/boot/vmlinuz-*"), reverse=True
    )

    # ── 1.7 Arquivos de crash ─────────────────────────────────────────────────
    d.crash_dir  = run_out(["bash", "-c", "ls -la /var/crash/ 2>/dev/null"], timeout=5)
    d.pstore_dir = run_out(["bash", "-c", "ls -la /sys/fs/pstore/ 2>/dev/null"], timeout=5)

    print(status_line(f"Histórico de boots ({len(d.boot_history)} entradas)"))

    # ── 1.8 Placa-mãe, SPD e diagnóstico de RAM ──────────────────────────────
    print(progress("Identificando placa-mãe e verificando SPD da RAM..."))

    if command_exists("dmidecode"):
        d.dmidecode_baseboard = run_out(["dmidecode", "-t", "baseboard"], timeout=10)
        d.board_vendor, d.board_product = _parse_board_info(d.dmidecode_baseboard)
        d.is_budget_board = _is_budget_board(d.board_vendor, d.board_product)

    # Listar buses i2c disponíveis
    if command_exists("i2cdetect"):
        d.i2c_buses = run_out(["i2cdetect", "-l"], timeout=5)
        d.spd_bus   = _find_smbus_bus(d.i2c_buses)

        if d.spd_bus:
            d.spd_scan     = run_out(["i2cdetect", "-y", d.spd_bus], timeout=10)
            d.spd_addresses = _scan_spd_addresses(d.spd_scan)

    if command_exists("decode-dimms"):
        d.decode_dimms = run_out(["decode-dimms"], timeout=15)

    board_label = f"{d.board_vendor} {d.board_product}".strip() or "desconhecida"
    spd_label   = f"{len(d.spd_addresses)} DIMM(s) com SPD" if d.spd_addresses else "SPD não detectado"
    print(status_line(f"Placa-mãe: {board_label} | RAM SPD: {spd_label}"))

    return d


# ── Helpers de board/SPD ──────────────────────────────────────────────────────

# Fabricantes conhecidos de kits X99 budget (China)
_BUDGET_BOARD_VENDORS = {
    "machinist", "huananzhi", "jingsha", "kllisre", "atermiter",
    "onda", "colorful", "soyo", "maxsun", "zxun", "qiyida",
}

def _parse_board_info(raw: str) -> tuple[str, str]:
    """
    Extrai fabricante e produto da placa-mãe.
    Prioriza /sys/class/dmi/id/ (disponível sem sudo e mais confiável em kits budget)
    e usa dmidecode como fallback.
    """
    # 1) sysfs DMI — sempre disponível, não precisa de sudo
    _JUNK = {"default string", "to be filled by o.e.m.", "to be filled", ""}
    sysfs_vendor  = read_file("/sys/class/dmi/id/board_vendor").strip()
    sysfs_product = read_file("/sys/class/dmi/id/board_name").strip()

    vendor  = sysfs_vendor  if sysfs_vendor.lower()  not in _JUNK else ""
    product = sysfs_product if sysfs_product.lower() not in _JUNK else ""

    if vendor or product:
        return vendor, product

    # 2) Fallback: dmidecode -t baseboard
    for line in raw.splitlines():
        line = line.strip()
        if line.lower().startswith("manufacturer:") and not vendor:
            v = line.split(":", 1)[1].strip()
            if v.lower() not in _JUNK:
                vendor = v
        elif line.lower().startswith("product name:") and not product:
            p = line.split(":", 1)[1].strip()
            if p.lower() not in _JUNK:
                product = p

    return vendor, product


def _is_budget_board(vendor: str, product: str) -> bool:
    """Detecta se é uma placa de kit X99 budget chinês."""
    combined = (vendor + " " + product).lower()
    return any(b in combined for b in _BUDGET_BOARD_VENDORS)


def _find_smbus_bus(i2c_list: str) -> str:
    """
    Encontra o número do bus SMBus I801 (onde ficam os SPD dos DIMMs).
    Retorna o número como string (ex: "0") ou "" se não encontrar.
    """
    for line in i2c_list.splitlines():
        # Exemplo: "i2c-0    smbus   SMBus I801 adapter at 0000:00:1f.3   SMBus adapter"
        if re.search(r"i801|smbus.*adapter", line, re.I):
            m = re.match(r"i2c-(\d+)", line.strip())
            if m:
                return m.group(1)
    return ""


def _scan_spd_addresses(scan_output: str) -> list[str]:
    """
    Parseia a saída de `i2cdetect -y N` e retorna os endereços no range
    0x50–0x57 que estão respondendo (SPD EEPROMs dos DIMMs DDR3/DDR4).
    Endereços que respondem aparecem como hex, não como '--'.
    """
    found = []
    for line in scan_output.splitlines():
        # Linha de prefixo "50:" contém os endereços 0x50-0x5f
        m = re.match(r"\s*5([0-9a-f]):\s*(.+)", line, re.I)
        if not m:
            continue
        row_nibble = m.group(1)   # "0" para linha 50:, "1" para 60: etc
        cells = m.group(2).split()
        for i, cell in enumerate(cells):
            if cell == "--" or not re.match(r"^[0-9a-fA-F]{2}$", cell):
                continue
            addr = int(cell, 16)
            if 0x50 <= addr <= 0x57:
                found.append(f"0x{addr:02x}")
    return found


# ── Parsing do histórico de boots ─────────────────────────────────────────────

def _parse_boot_history(raw: str) -> list[dict]:
    """
    Parseia a saída de `journalctl --list-boots --no-pager`.
    Retorna lista de dicts: {idx, boot_id, start, end, duration_min}
    Exemplo de linha:
      -1  abc123  Fri 2026-02-27 03:33:46 -03—Fri 2026-02-27 09:28:00 -03
    """
    boots = []
    # padrão: idx  boot_id  data_início—data_fim (formato variável de locale)
    line_re = re.compile(
        r"^\s*(-?\d+)\s+(\S+)\s+(.+?)\s+—\s+(.+?)\s*$"
    )
    for line in raw.splitlines():
        m = line_re.match(line)
        if not m:
            continue
        idx = int(m.group(1))
        boot_id = m.group(2)
        start_str = m.group(3).strip()
        end_str   = m.group(4).strip()

        start_dt = _parse_journal_dt(start_str)
        end_dt   = _parse_journal_dt(end_str)

        duration_min: float | None = None
        if start_dt and end_dt:
            duration_min = (end_dt - start_dt).total_seconds() / 60

        boots.append({
            "idx": idx,
            "boot_id": boot_id,
            "start": start_str,
            "end": end_str,
            "start_dt": start_dt,
            "end_dt": end_dt,
            "duration_min": duration_min,
        })

    return boots


_DT_FORMATS = [
    "%a %Y-%m-%d %H:%M:%S %z",
    "%a %Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M:%S %z",
    "%Y-%m-%d %H:%M:%S",
]

def _parse_journal_dt(s: str) -> datetime | None:
    """Tenta parsear data/hora da saída do journalctl."""
    # remover timezone por nome (ex: "-03") já está no formato ISO
    for fmt in _DT_FORMATS:
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            pass
    # fallback: pegar apenas a parte numérica
    m = re.search(r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})", s)
    if m:
        try:
            return datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S")
        except ValueError:
            pass
    return None
