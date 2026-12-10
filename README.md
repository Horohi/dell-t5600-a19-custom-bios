# Dell Precision T5600 (A19) Custom BIOS Patchset (Custom 2.6)

A source-only firmware modification kit for **Dell Precision T5600 (`0GN6JF`, stock BIOS A19)** that builds patched `Vol2_Main` images directly on top of your own SPI flash dump.

> **No proprietary Dell firmware binaries, MAC addresses, Intel ME regions, Service Tags, or NVRAM dumps are included.**  
> You supply your own stock dump read from your board; the build script patches **only `Vol2_Main` (`0x660000..0xa9ffff`)**, leaving Flash Descriptor, GbE, ME, NVRAM, `Vol1_Resv`, `Vol3_FIT`, and `Vol4_PEI` byte-for-byte untouched.

---

## Features

| Module / Component | Change | NVRAM Control / Behavior |
|---|---|---|
| **`GSet`** (`2FB92EFA`) | Custom **Dark / Light F2 Setup theme** toggle (`F9`), live POST header readout | `T5600Theme` (`1` = Dark default, `0` = Light stock) |
| **`CsmVideo`** (`29CF55F8`) | **1920×1080 VBE / UEFI GOP mode unlock** from display EDID | `T5600CsmUnlock` (**ArmOnce**: `0`/`1`/`2`) |
| **`AMITSE`** (`B1DA0ADF`) | Selects **1920×1080** console/splash with `800×600` fallback; suppresses stock BIOS Rev overlay & Dell progress bar | Automatic |
| **`ProgressBar`** (`76BE1ABF`) | Early `EFI_SUCCESS` return — removes stock progress bar & 10×200 ms stalls | Always active |
| **`OemBadgingSupport`** & Splash BMPs (`E3932A34`, `EB3001D5`, `F8C4B76D`) | Custom `760×380` center splash + `172×52` F12 badge positioned for **1920×1080** (and `800×600`); subtitle BMP disabled | Always active |
| **`CSMCORE`** (`A062CF1F`) | Skips **Intel C602 SCU (`05:00.0`) Legacy Option ROM** during POST (keeps OS SAS/SATA access intact via `isci` / Windows driver) | `T5600SkipScu` (**ArmOnce**: `0`/`1`/`2`) |
| **`CORE_DXE`** (`5AE3F37E`) | Skips **PS/2 mouse `DetectMouse()` (`0xD4 0xFF`) probe** inside `InitKeyboard` while keeping USB keyboard and USB mouse (`DellUsbMouse`) working | `T5600SkipPs2Mouse` (**ArmOnce**: `0`/`1`/`2`) |
| **`T5600PostTimerDxe`** (`54543536-...-543536303001`) | Standalone DXE telemetry driver calibrated via **ACPI PM Timer (`0x0408`)**: writes volatile `T5600PostTimings`, `T5600BlockIoLog`, `T5600TailLog`, and one-shot `T5600SlowLog` (`DriverBinding` / `ConnectController` latency profiler) | `T5600TimerMode` (**ArmOnce** `0`/`1`/`2`), `T5600ProfMode` (**one-shot** `0`/`1`) |

---

## Measured POST Benchmarks (2× Xeon, 64 GB ECC RDIMM, GTX 1660)

Measured via `T5600PostTimerDxe` (`ACPI PM Timer` calibrated, reset `TSC = 0` to `ReadyToBoot`):

| Build | Full Cold POST | DXE/BDS Tail (`BlockIoLast -> ReadyToBoot`) | Gain vs Stock |
|---|---:|---:|---|
| **Stock A19** | ~27–29 s | — | Baseline |
| **Custom 2.3 / 2.4** (`SkipScu=2` + `ProgressBar` off + F2/NVRAM tweaks) | 22.6 s | 7.93 s *(warm: 8.30 s)* | **~4.5–6.5 s** |
| **Custom 2.6** (+ `SkipPs2Mouse=1`) | **~20.8 s\*** | **6.20 s** | **~6–8 s total** (**−23% to −28%**) |

*\*Hardware `PEI + QPI + 64 GB ECC RAM MRC` alone takes `12.25 s` and is left untouched. The software `DXE/BDS` phase (`12.25 s -> ReadyToBoot`) drops from ~15–17 s to **~8.5 s**, with `BlockIoLast -> ConInStarted` cut from `4.08–6.29 s` down to **28 ms** (`-4.0` to `-6.2 s`). Note that disabling `CSM` outright is NOT supported on this firmware because `GSet`, `SMBios64`, `BBSManager`, `ACPI`, and `AMITSE` have hard `DEPEX`/runtime dependencies on it.*

---

## ArmOnce Safety Architecture

All high-impact runtime hooks (`T5600CsmUnlock`, `T5600SkipScu`, `T5600SkipPs2Mouse`, `T5600TimerMode`, and one-shot `T5600ProfMode`) default to **`0 = OFF` (stock behavior)** in the flashed image:

- **`0` (OFF)**: Stock Dell A19 behavior — safest default after flashing.
- **`1` (ARMED — 1 boot)**: Hook runs **once** and **writes `0` back to NVRAM *before* executing the modified path**. If that boot hangs or fails video init, the next power cycle automatically reverts to stock (`0`).
- **`2` (CONFIRMED)**: Persistent activation after you verify a clean boot. (`T5600ProfMode` is strictly one-shot and does not have a persistent mode.)

---

## Prerequisites

- **Hardware / Target**: Dell Precision T5600 motherboard (`0GN6JF`) running **BIOS A19** (must be unlocked via the motherboard `SERVICE_MODE` jumper `BIOS_CNTL=08` for internal `flashrom`, or flashed with an external SPI programmer).
- **Toolchain**: `gcc`, GNU `ld`, `objcopy`, `clang`, `lld-link` (`lld`), `python3` (3.10+), `Pillow` (`python3-pillow`), `flashrom`.
- **`UEFIExtract`** (from UEFITool NE, binary named `uefiextract` on `$PATH` or passed via `--uefiextract`). Required to unpack Tiano-compressed (`CType=1`) `GSet` from your stock dump and run unpacked static verification.

---

## Build & Flash Workflow

### 1. Back up your stock 12 MiB SPI flash
Power off, set the **`SERVICE_MODE`** jumper on the T5600 board (or connect an external SPI programmer), boot Linux, confirm flash write unlock (`08`), and save **two independent backups** before modifying anything:

```bash
sudo setpci -s 00:1f.0 dc.b        # should print 08 in SERVICE_MODE
sudo flashrom -p internal -r stock-12MiB-backup1.bin
sudo flashrom -p internal -r stock-12MiB-backup2.bin
sha256sum stock-12MiB-backup1.bin stock-12MiB-backup2.bin   # MUST match
```

### 2. Compile hooks, DXE driver, and splash BMPs

```bash
make clean && make
```

This builds `build/*_hooks.bin`, `build/T5600PostTimerDxe.efi`, and `build/logo_e_*.bmp`, and verifies zero GOT / `R_X86_64_32` / `R_X86_64_64` relocations and zero SSE/x87 instructions.

### 3. Patch your stock dump and run static verification

```bash
python3 scripts/build_firmware.py --full-dump stock-12MiB-backup1.bin
```

If `uefiextract` is not in `$PATH`, pass `--uefiextract /path/to/uefiextract`.  
Wait for every `PASS:` check (FV/FFS checksums, byte isolation outside `Vol2_Main`, `UEFIExtract` diff across all modules, unpacked hook disassembly checks, `sha256sum -c SHA256SUMS`).

### 4. Flash **only `vol2_main`**

```bash
sudo flashrom -p internal \
  -l out/flashrom-t5600.layout \
  -i vol2_main \
  -w out/T5600-A19-Custom-2.6-full-12MiB.bin
```

Confirm `Verifying flash... VERIFIED.` before rebooting.

### 5. Test features one by one via ArmOnce & confirm

All features start disabled (`0`) on first boot. Enable and test in Linux:

```bash
# 1) Trial-boot the POST timer & 1080p CSM video unlock (auto-resets to 0)
sudo python3 scripts/arm_flags.py arm-all
# reboot, check display/F2/timings:
python3 scripts/read_post_timings.py

# Once verified, lock timer + video permanently:
sudo python3 scripts/arm_flags.py confirm-all

# 2) Optional POST speedups (do one trial boot each with arm-*, then confirm-*):
sudo python3 scripts/arm_flags.py arm-scu    # skips Intel C602 SCU Option ROM
# reboot -> verify OS disks & timings -> sudo python3 scripts/arm_flags.py confirm-scu

sudo python3 scripts/arm_flags.py arm-ps2    # skips 4-6s PS/2 mouse probe
# reboot -> verify USB kbd/mouse & timings -> sudo python3 scripts/arm_flags.py confirm-ps2

# Optional: inspect slow DXE DriverBinding/ConnectController calls for one boot:
sudo python3 scripts/arm_flags.py arm-prof
```

Optional boot timeout & safe Setup NVRAM tweaks:

```bash
sudo efibootmgr -t 1                               # keeps a 1-second F2/F12 window
python3 scripts/apply_setup_speedups.py status     # inspect 4 safe NVRAM offsets
sudo python3 scripts/apply_setup_speedups.py apply # backs up Setup first, applies safe tweaks
```

Finally, shut down and **remove the `SERVICE_MODE` jumper**.

---

## Caveats & Recovery

- **1920×1080 Splash Coordinates**: `OemBadgingSupport` logo coordinates target `1920×1080` (with an `800×600` entry). You can adjust `assets/*.png` or the coordinate table in `scripts/build_firmware.py` for other monitors.
- **Intel C602 SCU (`T5600SkipScu`)**: Skipping `SCURom` disables Legacy BIOS booting from SAS/HDD0–3 SCU ports and the Ctrl+I SCU menu. Your OS drives on AHCI (`00:1f.2`) and OS-level access to SCU disks (Linux `isci` / Windows driver) continue working normally.
- **PS/2 Mouse Probe (`T5600SkipPs2Mouse`)**: Skips probing for a physical PS/2 mouse. USB keyboards and USB mice (`DellUsbMouse`) are unaffected.
- **Dell Setup Tokens**: Dell's SMBIOS DA tokens overwrite certain visible Setup options (e.g., `Allow OROMs Keyboard Access`, `Serial Port`, `USB Boot Support`) if modified solely via `efivarfs`; change those directly in the `F2` Setup UI if needed.
- **Recovery**:
  - If an ArmOnce trial flag (`=1`) causes an issue, simply power-cycle: it auto-resets to `0`.
  - If an already-confirmed flag (`=2`) causes trouble, reset CMOS (`RTCRST` jumper / battery pull) or re-enable stock behavior via `arm_flags.py`.
  - If a flash goes bad (power loss mid-write), restore `stock-12MiB-backup1.bin` (`SPI-low-8MiB` + `SPI-high-4MiB`) using an external SOIC-8 SPI programmer.

---

## License

All original source code, build scripts, and custom artwork in this repository are licensed under the [MIT License](LICENSE).
