
```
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
```

<div align="center">

[![Python](https://img.shields.io/badge/python-3.11+-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/platform-Linux-FCC624?logo=linux&logoColor=black)](https://kernel.org/)
[![Kernel](https://img.shields.io/badge/kernel-6.x-informational?logo=linux)](https://kernel.org/)
[![Stdlib Only](https://img.shields.io/badge/deps-stdlib%20only-brightgreen)](https://docs.python.org/3/library/)
[![License](https://img.shields.io/badge/license-MIT-lightgrey.svg)](LICENSE)

</div>

---

```
╔══════════════════════════════════════════════════════════════════════════════╗
║  BULLETCHECKUP v1.0 — Python 3.11+ · stdlib only · sudo CLI                  ║
╠══════════════════════════════════════════════════════════════════════════════╣
║  Coleta logs do kernel, analisa hardware, detecta causas de crash e aplica   ║
║  correções seguras com backup automático. Gera relatório .md com timestamp.  ║
║  18 regras de detecção · 4 fixes automáticos · modo watch · dry-run          ║
╚══════════════════════════════════════════════════════════════════════════════╝
```

---

<details>
<summary><kbd>▶ Funcionalidades (clique para expandir)</kbd></summary>

```
┌─────────────────────────────────────────────────────────────────────────────┐
│  [■] Coleta de Logs          — journalctl (boots anteriores) + dmesg        │
│  [■] Detecção de GPU         — Fence timeout, reset, VRAM error, sem driver │
│  [■] Detecção de Crashes     — Kernel panic, lockup, OOM, shutdown abrupto  │
│  [■] Detecção de Memória     — EDAC/ECC, MCE, erros corrigíveis/fatais      │
│  [■] Detecção de USB         — Reset excessivo, loop de desconexão          │
│  [■] Detecção de Disco       — I/O error, filesystem error, NVMe buffer     │
│  [■] Detecção de Temperatura — GPU/CPU via hwmon (todos os sensores)        │
│  [■] Análise de Boots        — Crash loop, sessões < 5 min, muitos reboots  │
│  [■] Fix: AMDGPU Recovery    — gpu_recovery=1 + lockup_timeout no GRUB      │
│  [■] Fix: Kernel Panic       — Configura reboot automático (sysctl)         │
│  [■] Fix: Watchdog           — Ajusta thresh e softlockup_panic             │
│  [■] Fix: USB Autosuspend    — Regra udev por vendor:product                │
│  [■] Backup automático       — Antes de qualquer modificação de sistema     │
│  [■] Idempotência            — Rodar duas vezes não duplica nada            │
│  [■] Dry-run                 — Ver o que seria feito sem aplicar            │
│  [■] Modo Watch              — Monitoramento contínuo a cada 30 min         │
│  [■] Relatório Markdown      — reports/YYYY-MM-DD_HH-MM_report.md           │
│  [■] Saída colorida          — ANSI com badge por severidade                │
└─────────────────────────────────────────────────────────────────────────────┘
```

</details>

---

## Índice

```
┌──────────────────────────────────────────────────────┐
│  01 · Quick Start                                    │
│  02 · Requisitos                                     │
│  03 · Uso e Opções                                   │
│  04 · O que é detectado                              │
│  05 · Fixes automáticos                              │
│  06 · Relatório gerado                               │
│  07 · Estrutura do projeto                           │
│  08 · Regras de segurança                            │
└──────────────────────────────────────────────────────┘
```

---

## 01 · Quick Start

```bash
# Diagnóstico completo
sudo python3 bulletcheckup.py

# Ver o que seria corrigido, sem aplicar nada
sudo python3 bulletcheckup.py --dry-run

# Aplicar todos os fixes disponíveis
sudo python3 bulletcheckup.py --auto-fix
```

```
  Terminal:  saída colorida com badge [CRITICAL] / [WARNING] / [INFO]
  Relatório: reports/YYYY-MM-DD_HH-MM_report.md
```

---

## 02 · Requisitos

```
[✓] Python 3.11+
[✓] Linux com systemd (journalctl)
[✓] sudo (para logs de kernel completos)
```

**Opcionais** — enriquecem a coleta se disponíveis:

```bash
sudo apt install lm-sensors dmidecode nvme-cli python3-psutil
```

Sem `pip install`. Sem virtualenv. Roda direto com stdlib.

---

## 03 · Uso e Opções

```
sudo python3 bulletcheckup.py [opções]

  --auto-fix          Aplicar correções seguras automaticamente
  --fix NOME          Aplicar um fix específico pelo nome
  --list-fixes        Listar todos os fixes disponíveis
  --boot N            Analisar N boots anteriores (padrão: 5)
  --output DIR        Diretório para salvar o relatório
  --no-report         Não gerar arquivo .md, apenas exibir no terminal
  --verbose           Mostrar dados brutos coletados
  --dry-run           Simular fixes sem aplicar
  --watch             Monitoramento contínuo (a cada 30 min)
```

<details>
<summary><kbd>▶ Exemplos de uso (clique para expandir)</kbd></summary>

```bash
# Diagnóstico completo com relatório
sudo python3 bulletcheckup.py

# Ver o que seria corrigido, sem tocar no sistema
sudo python3 bulletcheckup.py --dry-run

# Aplicar todos os fixes disponíveis
sudo python3 bulletcheckup.py --auto-fix

# Fix específico
sudo python3 bulletcheckup.py --fix amdgpu_recovery

# Analisar os últimos 10 boots
sudo python3 bulletcheckup.py --boot 10

# Salvar relatório em local personalizado
sudo python3 bulletcheckup.py --output /tmp/diagnostico/

# Apenas terminal, sem gerar arquivo
sudo python3 bulletcheckup.py --no-report

# Monitoramento contínuo com alerta de novos CRITICAL
sudo python3 bulletcheckup.py --watch

# Listar fixes disponíveis
python3 bulletcheckup.py --list-fixes
```

</details>

---

## 04 · O que é detectado

```
╔══════════════════════╦════════════════╦═══════════════════════════════════════════╗
║  CATEGORIA           ║  SEVERIDADE    ║  DESCRIÇÃO                                ║
╠══════════════════════╬════════════════╬═══════════════════════════════════════════╣
║  GPU / Driver        ║  CRITICAL      ║  Fence fallback timer (SDMA/GFX ring)     ║
║  GPU / Driver        ║  WARNING       ║  GPU reset forçado pelo driver            ║
║  GPU / Driver        ║  CRITICAL      ║  Erro fatal/não-corrigível na VRAM        ║
║  GPU / Driver        ║  CRITICAL      ║  Driver de GPU não carregado              ║
╠══════════════════════╬════════════════╬═══════════════════════════════════════════╣
║  Crash               ║  CRITICAL      ║  Kernel panic / BUG: unable to handle     ║
║  Crash               ║  CRITICAL      ║  Soft/Hard lockup · hung task             ║
║  Crash               ║  WARNING       ║  OOM killer ativado                       ║
║  Crash               ║  WARNING/CRIT  ║  Desligamento abrupto / filesystem sujo   ║
╠══════════════════════╬════════════════╬═══════════════════════════════════════════╣
║  Memória             ║  WARNING       ║  ECC disponível mas desabilitado na BIOS  ║
║  Memória             ║  WARNING       ║  EDAC: erros corrigíveis (CE)             ║
║  Memória             ║  CRITICAL      ║  EDAC: erros não-corrigíveis (UE)         ║
║  Memória             ║  CRITICAL      ║  MCE — Machine Check Exception            ║
╠══════════════════════╬════════════════╬═══════════════════════════════════════════╣
║  USB                 ║  WARNING       ║  Device com > 10 resets no boot           ║
║  USB                 ║  WARNING       ║  Loop de desconexão/reconexão             ║
╠══════════════════════╬════════════════╬═══════════════════════════════════════════╣
║  Disco               ║  CRITICAL      ║  I/O error em sd*/nvme*                   ║
║  Disco               ║  WARNING       ║  Erros de EXT4/XFS/BTRFS                  ║
║  Disco               ║  INFO          ║  NVMe: unchecked data buffer              ║
╠══════════════════════╬════════════════╬═══════════════════════════════════════════╣
║  Temperatura         ║  WARNING       ║  GPU > 80°C / CPU > 85°C                  ║
║  Temperatura         ║  CRITICAL      ║  GPU > 90°C / CPU > 95°C                  ║
╠══════════════════════╬════════════════╬═══════════════════════════════════════════╣
║  Boot                ║  WARNING/CRIT  ║  Sessões < 5 min (crash loop)             ║
║  Boot                ║  CRITICAL      ║  > 4 boots em 2 horas                     ║
║  Configuração        ║  INFO          ║  kernel.panic=0 (sem reboot automático)   ║
╚══════════════════════╩════════════════╩═══════════════════════════════════════════╝
```

---

## 05 · Fixes automáticos

Todos os fixes seguem o ciclo: **backup → validar idempotência → aplicar → registrar**.

```
╔══════════════════════════╦══════════════════════════════════════════════════════╗
║  FIX                     ║  AÇÃO                                                ║
╠══════════════════════════╬══════════════════════════════════════════════════════╣
║  amdgpu_recovery         ║  Adiciona gpu_recovery=1 + lockup_timeout ao GRUB    ║
║  kernel_panic_reboot     ║  Cria sysctl com kernel.panic=10                     ║
║  watchdog                ║  Cria sysctl com watchdog_thresh=20                  ║
║  usb_autosuspend_*       ║  Cria regra udev por vendor:product (dinâmico)       ║
╚══════════════════════════╩══════════════════════════════════════════════════════╝
```

<details>
<summary><kbd>▶ Detalhes de cada fix (clique para expandir)</kbd></summary>

### `amdgpu_recovery`

**Trigger:** `Fence fallback timer expired on ring sdma*` nos logs

Modifica `GRUB_CMDLINE_LINUX_DEFAULT` e executa `update-grub`.
Cria backup automático em `/etc/default/grub.bulletbackup.TIMESTAMP`.

```
/etc/default/grub  →  + amdgpu.gpu_recovery=1 amdgpu.lockup_timeout=10000
```

---

### `kernel_panic_reboot`

**Trigger:** `kernel.panic=0` (sistema não reinicia após panic)

Cria `/etc/sysctl.d/99-bulletfix-panic.conf`:

```
kernel.panic = 10
kernel.softlockup_panic = 0
```

---

### `watchdog`

**Trigger:** Soft lockup detectado nos logs

Cria `/etc/sysctl.d/99-bulletfix-watchdog.conf`:

```
kernel.watchdog_thresh = 20
kernel.softlockup_panic = 0
```

---

### `usb_autosuspend` _(dinâmico)_

**Trigger:** Device USB com > 10 resets no boot atual

Cria regra udev específica por `vendor:product`:

```
/etc/udev/rules.d/99-bulletfix-usb-VENDOR_PRODUCT.rules
```

E recarrega: `udevadm control --reload-rules && udevadm trigger`

</details>

---

## 06 · Relatório gerado

Salvo em `reports/YYYY-MM-DD_HH-MM_report.md`, contém:

```
[✓] Resumo executivo         — tabela CRITICAL / WARNING / INFO + status geral
[✓] Findings detalhados      — evidência direta do log + explicação + status do fix
[✓] Histórico de boots       — duração de cada sessão + marcação de suspeitos
[✓] Inventário de hardware   — CPU, GPU, RAM, Disco, temperaturas
[✓] Tabela de fixes          — arquivos modificados + caminhos de backup
[✓] Recomendações manuais    — geradas dinamicamente conforme os findings
```

**Exemplo de saída no terminal:**

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
 FINDINGS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

 [CRITICAL]  GPU / Driver — AMDGPU — Fence Fallback Timer Expirado (sdma0)
             amdgpu 0000:05:00.0: Fence fallback timer expired on ring sdma0
             fix disponível: amdgpu_recovery

 [WARNING]   Crash — Desligamento Abrupto Detectado (1 ocorrência)

 [WARNING]   Memória — ECC Disponível mas Desabilitado na BIOS

 [INFO]      Disco — NVMe — Buffer Não-Checado (baixo impacto)

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
 RESUMO: 1 CRITICAL | 2 WARNING | 1 INFO
 Status: INSTAVEL
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```

---

## 07 · Estrutura do projeto

```
BulletCheckup/
├── bulletcheckup.py          — Entrypoint CLI (argparse, orquestra tudo)
├── modules/
│   ├── __init__.py
│   ├── collector.py          — Coleta dados via subprocess + /proc + /sys
│   ├── analyzer.py           — 18 regras de detecção → lista de Finding
│   ├── repairer.py           — Fixes com backup, idempotência, dry-run
│   ├── reporter.py           — Terminal colorido + geração de Markdown
│   └── utils.py              — ANSI colors, run(), read_file(), read_glob()
└── reports/
    └── YYYY-MM-DD_HH-MM_report.md
```

Cada módulo é importável e testável de forma independente:

```bash
python3 -c "from modules.collector import collect; d = collect(); print(d.kernel_version)"
python3 -c "from modules.analyzer import analyze; from modules.collector import collect; print(analyze(collect()))"
```

---

## 08 · Regras de segurança

```
╔══════════════════════════╦══════════════════════════════════════════════════════╗
║  REGRA                   ║  IMPLEMENTAÇÃO                                       ║
╠══════════════════════════╬══════════════════════════════════════════════════════╣
║  Nunca destruir          ║  Backup antes de qualquer modificação de sistema     ║
║  Nunca reiniciar         ║  Nenhum serviço ou sistema reiniciado automaticamente║
║  Idempotente             ║  Rodar duas vezes não duplica fixes nem parâmetros   ║
║  Falha segura            ║  try/except em cada coleta — uma falha não trava     ║
║  Sem deps externas       ║  Stdlib pura; psutil/sensors/dmidecode são opcionais ║
║  Opt-in explícito        ║  Fixes só com --auto-fix ou --fix NOME               ║
╚══════════════════════════╩══════════════════════════════════════════════════════╝
```

---

<div align="center">

```
▓▒░ · © 2026 BULLETCHECKUP · BULLETONRAILS · ░▒▓
```

</div>
