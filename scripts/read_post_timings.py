#!/usr/bin/env python3
"""Read Dell Precision T5600 Custom 2.6 POST stage timings, TailLog, and SlowLog from Linux efivars."""

import argparse
import json
import pathlib
import struct
import sys
import uuid

GUID = "54543536-2026-4139-a190-543536303020"
EFIVARS = pathlib.Path("/sys/firmware/efi/efivars")
REPO_DIR = pathlib.Path(__file__).resolve().parent.parent
DEFAULT_GUID_MAP = REPO_DIR / "data" / "a19_module_guids.json"

TIMINGS_PATH = EFIVARS / f"T5600PostTimings-{GUID}"
BLOCKIO_LOG_PATH = EFIVARS / f"T5600BlockIoLog-{GUID}"
TAIL_LOG_PATH = EFIVARS / f"T5600TailLog-{GUID}"
SLOW_LOG_PATH = EFIVARS / f"T5600SlowLog-{GUID}"
THEME_PATH = EFIVARS / f"T5600Theme-{GUID}"
TIMER_MODE_PATH = EFIVARS / f"T5600TimerMode-{GUID}"
CSM_UNLOCK_PATH = EFIVARS / f"T5600CsmUnlock-{GUID}"
SCU_SKIP_PATH = EFIVARS / f"T5600SkipScu-{GUID}"
PS2_SKIP_PATH = EFIVARS / f"T5600SkipPs2Mouse-{GUID}"
PROF_MODE_PATH = EFIVARS / f"T5600ProfMode-{GUID}"

STRUCT_FMT = "<IHHIIIIIIIIIIQQ64s"
STRUCT_SIZE = struct.calcsize(STRUCT_FMT)
assert STRUCT_SIZE == 128

BLOCKIO_FMT = "<IHHII24I"
BLOCKIO_SIZE = struct.calcsize(BLOCKIO_FMT)
assert BLOCKIO_SIZE == 112

TAIL_FMT = "<IHH16I16I"
TAIL_SIZE = struct.calcsize(TAIL_FMT)
assert TAIL_SIZE == 136

SLOW_HDR_FMT = "<IHHIIIIII"
SLOW_HDR_SIZE = struct.calcsize(SLOW_HDR_FMT)
SLOW_ENTRY_FMT = "<II8BHHI16s"
SLOW_ENTRY_SIZE = struct.calcsize(SLOW_ENTRY_FMT)
SLOW_MAX = 48
assert SLOW_HDR_SIZE == 32 and SLOW_ENTRY_SIZE == 40


def load_guid_names(guid_map_path: pathlib.Path) -> dict[str, str]:
    names: dict[str, str] = {"54543536-2026-4139-A190-543536303001": "T5600PostTimerDxe"}
    if not guid_map_path.is_file():
        return names
    try:
        data = json.loads(guid_map_path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            for k, v in data.items():
                names[str(k).upper()] = str(v)
    except Exception:
        pass
    return names


def read_arm_state(path: pathlib.Path) -> tuple[int | None, str]:
    if not path.exists():
        return None, "unset (OFF = 0)"
    raw = path.read_bytes()
    if len(raw) < 5:
        return None, f"invalid size ({len(raw)} B)"
    attr, val = struct.unpack_from("<IB", raw, 0)
    names = {
        0: "0 = OFF (stock / auto-reset)",
        1: "1 = ARMED (single-boot trial)",
        2: "2 = CONFIRMED (persistent)",
    }
    return val, f"{names.get(val, str(val))} [attr=0x{attr:x}]"


def fmt_sec(ms: int) -> str:
    return f"{ms / 1000.0:.3f} s ({ms} ms)"


def main() -> int:
    ap = argparse.ArgumentParser(description="Read T5600 Custom POST timing variables from Linux efivars.")
    ap.add_argument(
        "--guid-map",
        type=pathlib.Path,
        default=DEFAULT_GUID_MAP,
        help="Optional JSON mapping uppercase FFS GUIDs to module names.",
    )
    args = ap.parse_args()

    timer_mode_val, timer_mode_str = read_arm_state(TIMER_MODE_PATH)
    _, csm_unlock_str = read_arm_state(CSM_UNLOCK_PATH)
    _, scu_skip_str = read_arm_state(SCU_SKIP_PATH)
    _, ps2_skip_str = read_arm_state(PS2_SKIP_PATH)
    _, prof_mode_str = read_arm_state(PROF_MODE_PATH)

    print(f"Timer Guard (T5600TimerMode)    : {timer_mode_str}")
    print(f"Video Guard (T5600CsmUnlock)    : {csm_unlock_str}")
    print(f"SCU Skip Guard (T5600SkipScu)   : {scu_skip_str}")
    print(f"PS/2 Skip (T5600SkipPs2Mouse)   : {ps2_skip_str}")
    print(f"Slow Profiler (T5600ProfMode)   : {prof_mode_str}")

    if THEME_PATH.exists():
        raw_theme = THEME_PATH.read_bytes()
        if len(raw_theme) >= 5:
            attr = struct.unpack_from("<I", raw_theme, 0)[0]
            val = raw_theme[4]
            theme_str = "Dark (1)" if val else "Light / Stock Dell (0)"
            print(f"F2 Theme (T5600Theme)           : {theme_str} [attr=0x{attr:x}]")
    else:
        print("F2 Theme (T5600Theme)           : unset in NVRAM (defaults to Dark = 1)")

    if not TIMINGS_PATH.exists():
        print(f"\nVariable {TIMINGS_PATH} not found.")
        if timer_mode_val in (None, 0):
            print("Hint: T5600TimerMode is currently OFF (=0). For a single-boot measurement, run:")
            print("  sudo python3 scripts/arm_flags.py arm-timer")
            print("and reboot once.")
        else:
            print("Possible causes: Custom 2.3+ firmware is not flashed, or variable was not written.")
        return 1

    raw = TIMINGS_PATH.read_bytes()
    if len(raw) < 4 + STRUCT_SIZE:
        print(f"Invalid size for {TIMINGS_PATH}: {len(raw)} bytes (expected >= {4 + STRUCT_SIZE})")
        return 1

    attr = struct.unpack_from("<I", raw, 0)[0]
    (
        magic,
        version,
        flags,
        tsc_per_ms,
        pei_ms,
        pci_ms,
        video_ms,
        sto_first_ms,
        sto_last_ms,
        csm_ms,
        rtb_ms,
        blockio_cnt,
        _reserved0,
        tsc_dxe_start,
        tsc_last_update,
        summary_raw,
    ) = struct.unpack_from(STRUCT_FMT, raw, 4)

    if magic != 0x50363554:
        print(f"Invalid Magic: 0x{magic:08x} (expected 0x50363554 'T56P')")
        return 1

    summary = summary_raw.split(b"\x00", 1)[0].decode("ascii", errors="replace")
    cal_src = (
        "ACPI PM Timer (0x0408, 3.579545 MHz)"
        if (flags & 0x1)
        else ("MSR 0xCE fallback" if (flags & 0x2) else "default")
    )

    print(f"\n=== T5600 POST Timings (v{version}, attr=0x{attr:x}) ===")
    print(f"Calibration : {cal_src} | {tsc_per_ms / 1000.0:.3f} MHz ({tsc_per_ms} ticks/ms)")
    print(f"Flags       : 0x{flags:04x} (ReadyToBoot={bool(flags & 4)}, VarWritten={bool(flags & 8)})")
    print(f"Raw TSC     : DxeStart={tsc_dxe_start}, LastUpdate={tsc_last_update}")
    print(f"Summary     : {summary}\n")

    print("Milestones from Reset (TSC = 0):")
    print(f"  1. PEI + QPI + RAM MRC (DXE entry) : {fmt_sec(pei_ms)}")
    if pci_ms:
        print(f"  2. First PciRootBridgeIo           : {fmt_sec(pci_ms)}  (+{pci_ms - pei_ms} ms from DXE)")
    if video_ms:
        print(f"  3. First Video (GOP / CsmVideo)    : {fmt_sec(video_ms)}")
    if csm_ms:
        print(f"  4. CSM LegacyBios                  : {fmt_sec(csm_ms)}")
    if sto_first_ms or sto_last_ms:
        span = max(0, sto_last_ms - sto_first_ms)
        print(
            f"  5. Storage BlockIo (count={blockio_cnt:2d})      : "
            f"first={fmt_sec(sto_first_ms)}, last={fmt_sec(sto_last_ms)} (span={span} ms)"
        )
    if rtb_ms:
        print(f"  6. ReadyToBoot (OS handoff)        : {fmt_sec(rtb_ms)}")
        tail = max(0, rtb_ms - max(pei_ms, pci_ms, video_ms, sto_last_ms, csm_ms))
        print("\nMajor POST Breakdown:")
        print(f"  PEI + QPI + RAM (early init)       : {pei_ms / 1000.0:.3f} s ({100.0 * pei_ms / rtb_ms:.1f}%)")
        dxe_ms = max(0, rtb_ms - pei_ms)
        print(f"  DXE + PCI + Video + Storage + BDS  : {dxe_ms / 1000.0:.3f} s ({100.0 * dxe_ms / rtb_ms:.1f}%)")
        if tail:
            print(f"  DXE/BDS tail after last BlockIo    : {tail} ms")

    if BLOCKIO_LOG_PATH.exists():
        braw = BLOCKIO_LOG_PATH.read_bytes()
        if len(braw) >= 4 + BLOCKIO_SIZE:
            bmagic, bver, bcnt, btotal, _btsc, *entries = struct.unpack_from(BLOCKIO_FMT, braw, 4)
            if bmagic == 0x42363554:
                n = min(bcnt, len(entries))
                print(f"\n=== Per-Device BlockIo Log (v{bver}, logged={n}/{btotal}) ===")
                prev = pei_ms
                for i in range(n):
                    t_ms = entries[i]
                    delta = t_ms - prev
                    ref = "from DXE entry" if i == 0 else f"from BlockIo #{i}"
                    mark = "  <--- LARGE PAUSE!" if delta >= 1000 else ""
                    print(f"  BlockIo #{i+1:2d}: {t_ms / 1000.0:7.3f} s ({t_ms:6d} ms)  |  +{delta:6d} ms ({ref}){mark}")
                    prev = t_ms

    if TAIL_LOG_PATH.exists():
        traw = TAIL_LOG_PATH.read_bytes()
        if len(traw) >= 4 + TAIL_SIZE:
            unpacked = struct.unpack_from(TAIL_FMT, traw, 4)
            tmagic, tver, usb_logged, _ttsc = unpacked[0:4]
            (
                conout_ms,
                conin_ms,
                bbs_ms,
                amt_ms,
                conctrl_ms,
                smbios_ms,
                usbio_first_ms,
                usbio_last_ms,
                usbio_cnt,
                pointer_ms,
                fs_first_ms,
                fs_last_ms,
                fs_cnt,
                bds_conn_ms,
                bds_tse_ms,
            ) = unpacked[4:19]
            usb_entries = unpacked[19:35]
            if tmagic == 0x54363554:
                print(f"\n=== Tail Breakdown Log (T5600TailLog v{tver}) ===")
                milestones = [
                    ("PEI -> DXE Start", pei_ms),
                    ("First PciRootBridgeIo", pci_ms),
                    ("CSM LegacyBios", csm_ms),
                    ("First Video (GOP / CsmVideo)", video_ms),
                    ("SMBios Protocol", smbios_ms),
                    ("ConsoleControl Protocol", conctrl_ms),
                    ("ConOutStarted Protocol", conout_ms),
                    ("ConInStarted Protocol", conin_ms),
                    ("SimplePointer (Mouse / HID)", pointer_ms),
                    (f"UsbIo First (cnt={usbio_cnt})", usbio_first_ms),
                    (f"UsbIo Last  (cnt={usbio_cnt})", usbio_last_ms),
                    (f"BlockIo First (cnt={blockio_cnt})", sto_first_ms),
                    (f"BlockIo Last  (cnt={blockio_cnt})", sto_last_ms),
                    (f"FileSystem First (cnt={fs_cnt})", fs_first_ms),
                    (f"FileSystem Last  (cnt={fs_cnt})", fs_last_ms),
                    ("BdsConnectDone (pre-LegacyROMs)", bds_conn_ms),
                    ("BdsBeforeTse (pre-AMITSE)", bds_tse_ms),
                    ("BBSManager Protocol", bbs_ms),
                    ("AmtWrapper Protocol", amt_ms),
                    ("ReadyToBoot (OS handoff)", rtb_ms),
                ]
                timeline = [(lbl, ms) for lbl, ms in milestones if ms > 0]
                timeline.sort(key=lambda x: x[1])
                print("Timeline (from Reset = 0 ms):")
                prev_ms = 0
                for lbl, ms in timeline:
                    delta = ms - prev_ms
                    mark = "  <--- SPIKE!" if delta >= 1000 and lbl != "PEI -> DXE Start" else ""
                    print(f"  {ms / 1000.0:7.3f} s ({ms:6d} ms) | +{delta:6d} ms | {lbl}{mark}")
                    prev_ms = ms

                print("\nKey Tail Segments:")
                if sto_last_ms and bds_conn_ms:
                    print(f"  BlockIoLast -> BdsConnectDone (USB/PCI/PBA)        : {bds_conn_ms - sto_last_ms:+d} ms")
                if bds_conn_ms and bds_tse_ms:
                    print(f"  BdsConnectDone -> BdsBeforeTse (LegacyROMs + BBS)  : {bds_tse_ms - bds_conn_ms:+d} ms")
                if bds_tse_ms and rtb_ms:
                    print(f"  BdsBeforeTse -> ReadyToBoot (AMITSE + AMT + OS)    : {rtb_ms - bds_tse_ms:+d} ms")
                if sto_last_ms and rtb_ms:
                    print(f"  Total BlockIoLast -> ReadyToBoot                   : {rtb_ms - sto_last_ms:+d} ms")

                if usb_logged > 0:
                    un = min(usb_logged, len(usb_entries))
                    print(f"\n=== Per-Device UsbIo Log (logged={un}/{usbio_cnt}) ===")
                    uprev = pei_ms
                    for i in range(un):
                        tms = usb_entries[i]
                        print(f"  UsbIo #{i+1:2d}: {tms / 1000.0:7.3f} s ({tms:6d} ms)  |  +{tms - uprev:6d} ms")
                        uprev = tms

    if SLOW_LOG_PATH.exists():
        sraw = SLOW_LOG_PATH.read_bytes()
        if len(sraw) >= 4 + SLOW_HDR_SIZE:
            smagic, sver, scnt, tot_slow, hooked_drv, start_calls, conn_calls, _stsc, _sres = struct.unpack_from(
                SLOW_HDR_FMT, sraw, 4
            )
            if smagic == 0x53363554:
                guid_names = load_guid_names(args.guid_map)
                kind_names = {1: "DB:Start", 2: "DB:Supp", 3: "Connect"}
                print(
                    f"\n=== Slow Call Profiler (T5600SlowLog v{sver}, logged={scnt}/{tot_slow}, "
                    f"hooked={hooked_drv}, StartCalls={start_calls}, ConnectCalls={conn_calls}) ==="
                )
                n = min(scnt, SLOW_MAX)
                for i in range(n):
                    off = 4 + SLOW_HDR_SIZE + i * SLOW_ENTRY_SIZE
                    if off + SLOW_ENTRY_SIZE > len(sraw):
                        break
                    (
                        start_ms, dur_ms, kind, depth,
                        pbus, pdev, pfunc, pcls, psub, ppif,
                        pvid, pdid, st_low, gbytes,
                    ) = struct.unpack_from(SLOW_ENTRY_FMT, sraw, off)
                    gstr = str(uuid.UUID(bytes_le=gbytes)).upper()
                    kstr = kind_names.get(kind, f"K{kind}")
                    if kind == 3:
                        who = "gBS->ConnectController"
                    elif gstr == "00000000-0000-0000-0000-000000000000":
                        who = "(no ImageGuid)"
                    else:
                        who = f"{guid_names.get(gstr, gstr)} [{gstr[:8]}]"
                    if pbus != 0xFF or pvid != 0xFFFF:
                        pci_s = f"{pbus:02x}:{pdev:02x}.{pfunc} {pvid:04x}:{pdid:04x} cls={pcls:02x}{psub:02x}{ppif:02x}"
                    else:
                        pci_s = "-"
                    indent = "  " * min(depth, 4)
                    print(
                        f"  [{i+1:2d}] @{start_ms / 1000.0:7.3f}s | +{dur_ms:5d} ms | "
                        f"{kstr:8s} d={depth} | {indent}{who:34s} | PCI: {pci_s:32s} | st=0x{st_low:x}"
                    )

    return 0


if __name__ == "__main__":
    sys.exit(main())
