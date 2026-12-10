#!/usr/bin/env python3
"""Manage ArmOnce NVRAM feature guards for Dell Precision T5600 A19 Custom 2.6."""

import fcntl
import os
import pathlib
import struct
import subprocess
import sys

GUID = "54543536-2026-4139-a190-543536303020"
EFIVARS = pathlib.Path("/sys/firmware/efi/efivars")
ATTR_NV_BS_RT = 0x00000007

VAR_TIMER = "T5600TimerMode"
VAR_VIDEO = "T5600CsmUnlock"
VAR_SCU = "T5600SkipScu"
VAR_PS2 = "T5600SkipPs2Mouse"
VAR_PROF = "T5600ProfMode"

VARS = {
    "timer": (VAR_TIMER, "T5600PostTimerDxe (POST / ACPI PM Timer + BlockIoLog + TailLog profiler)"),
    "video": (VAR_VIDEO, "CsmVideo (1080p VBE/GOP mode unlock from EDID)"),
    "scu": (VAR_SCU, "CSMCORE (skip Intel C602 SCU Legacy Option ROM; 0=stock, 1=once, 2=confirmed)"),
    "ps2": (VAR_PS2, "CORE_DXE (skip PS/2 mouse DetectMouse probe; 0=stock, 1=once, 2=confirmed)"),
    "prof": (VAR_PROF, "T5600PostTimerDxe SlowCall profiler (1=armed one-shot only / 0=OFF)"),
}

FS_IOC_GETFLAGS = 0x80086601
FS_IOC_SETFLAGS = 0x40086602
FS_IMMUTABLE_FL = 0x00000010

MODE_LABELS = {
    None: "unset -> OFF (0, stock)",
    0: "0 = OFF (stock)",
    1: "1 = ARMED (single boot, auto-resets to 0)",
    2: "2 = CONFIRMED (persistent)",
}


def var_path(name: str) -> pathlib.Path:
    return EFIVARS / f"{name}-{GUID}"


def read_var_byte(name: str) -> tuple[int | None, int | None]:
    p = var_path(name)
    if not p.exists():
        return None, None
    raw = p.read_bytes()
    if len(raw) < 5:
        raise RuntimeError(f"Invalid efivar size for {p}: {len(raw)} bytes")
    attr, val = struct.unpack_from("<IB", raw, 0)
    return attr, val


def clear_immutable(path: pathlib.Path) -> None:
    try:
        fd = os.open(path, os.O_RDONLY)
        try:
            buf = bytearray(8)
            fcntl.ioctl(fd, FS_IOC_GETFLAGS, buf, True)
            flags = struct.unpack("<Q", buf)[0]
            if flags & FS_IMMUTABLE_FL:
                struct.pack_into("<Q", buf, 0, flags & ~FS_IMMUTABLE_FL)
                fcntl.ioctl(fd, FS_IOC_SETFLAGS, buf, False)
        finally:
            os.close(fd)
    except OSError:
        res = subprocess.run(["chattr", "-i", str(path)], capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"chattr -i failed for {path}: {res.stderr.strip()}")


def write_var_byte(name: str, value: int) -> None:
    if value not in (0, 1, 2):
        raise ValueError(f"Invalid mode: {value}")
    if os.geteuid() != 0:
        raise PermissionError("Root privileges required (run with sudo).")
    if not EFIVARS.is_dir():
        raise RuntimeError(f"Directory not found: {EFIVARS}")

    p = var_path(name)
    if p.exists():
        clear_immutable(p)

    payload = struct.pack("<IB", ATTR_NV_BS_RT, value)
    fd = os.open(p, os.O_WRONLY | os.O_CREAT, 0o644)
    try:
        written = os.write(fd, payload)
    finally:
        os.close(fd)

    if written != len(payload):
        raise RuntimeError(f"Short write to {p}: {written}/{len(payload)}")

    rb_raw = p.read_bytes()
    if rb_raw != payload:
        raise RuntimeError(f"Readback verification failed for {p}: {rb_raw.hex()}")


def print_status() -> int:
    if not EFIVARS.is_dir():
        print(f"Error: {EFIVARS} is not mounted.", file=sys.stderr)
        return 1
    print(f"=== T5600 Custom 2.6 ArmOnce NVRAM Status ({EFIVARS}) ===")
    for _, (vname, desc) in VARS.items():
        attr, val = read_var_byte(vname)
        attr_s = f"0x{attr:08x}" if attr is not None else "n/a"
        label = MODE_LABELS.get(val, f"{val} = unknown")
        print(f"  {vname:18s} [{attr_s}]: {label}")
        print(f"    -> {desc}")
    return 0


def usage() -> int:
    print(
        "Usage: python3 arm_flags.py <command>\n\n"
        "Commands:\n"
        "  status          Show current NVRAM flag states\n"
        "  arm-timer       Enable T5600PostTimerDxe for 1 boot (=1)\n"
        "  confirm-timer   Enable T5600PostTimerDxe persistently (=2)\n"
        "  disable-timer   Disable T5600PostTimerDxe (=0)\n"
        "  arm-video       Enable 1080p CsmVideo unlock for 1 boot (=1)\n"
        "  confirm-video   Enable 1080p CsmVideo unlock persistently (=2)\n"
        "  disable-video   Disable 1080p CsmVideo unlock (=0)\n"
        "  arm-scu         Skip C602 SCU Option ROM for 1 boot (=1)\n"
        "  confirm-scu     Skip C602 SCU Option ROM persistently (=2)\n"
        "  disable-scu     Restore stock C602 SCU Option ROM (=0)\n"
        "  arm-ps2         Skip PS/2 mouse DetectMouse probe for 1 boot (=1)\n"
        "  confirm-ps2     Skip PS/2 mouse DetectMouse probe persistently (=2)\n"
        "  disable-ps2     Restore stock PS/2 mouse probe (=0)\n"
        "  arm-prof        Enable SlowCall profiler for 1 boot (=1, auto-resets to 0)\n"
        "  disable-prof    Disable SlowCall profiler (=0)\n"
        "  arm-all         Arm timer + video for 1 boot (=1; SCU & PS/2 are opt-in)\n"
        "  confirm-all     Confirm timer + video persistently (=2; SCU & PS/2 opt-in)\n"
        "  disable-all     Disable timer + video (=0; disable SCU/PS2 individually)\n"
    )
    return 1


COMMANDS: dict[str, list[tuple[str, int]]] = {
    "arm-timer": [(VAR_TIMER, 1)],
    "confirm-timer": [(VAR_TIMER, 2)],
    "disable-timer": [(VAR_TIMER, 0)],
    "arm-video": [(VAR_VIDEO, 1)],
    "confirm-video": [(VAR_VIDEO, 2)],
    "disable-video": [(VAR_VIDEO, 0)],
    "arm-scu": [(VAR_SCU, 1)],
    "confirm-scu": [(VAR_SCU, 2)],
    "disable-scu": [(VAR_SCU, 0)],
    "arm-ps2": [(VAR_PS2, 1)],
    "confirm-ps2": [(VAR_PS2, 2)],
    "disable-ps2": [(VAR_PS2, 0)],
    "arm-prof": [(VAR_PROF, 1)],
    "disable-prof": [(VAR_PROF, 0)],
    "arm-all": [(VAR_TIMER, 1), (VAR_VIDEO, 1)],
    "confirm-all": [(VAR_TIMER, 2), (VAR_VIDEO, 2)],
    "disable-all": [(VAR_TIMER, 0), (VAR_VIDEO, 0)],
}


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] in ("-h", "--help"):
        return usage()
    cmd = sys.argv[1]
    if cmd == "status":
        return print_status()
    if cmd not in COMMANDS:
        print(f"Unknown command: {cmd}\n", file=sys.stderr)
        return usage()

    try:
        for vname, val in COMMANDS[cmd]:
            write_var_byte(vname, val)
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    return print_status()


if __name__ == "__main__":
    sys.exit(main())
