#!/usr/bin/env python3
"""Inspect, apply, or restore safe POST speedup Setup NVRAM tweaks on Dell Precision T5600."""

import fcntl
import os
import pathlib
import struct
import subprocess
import sys

SETUP_GUID = "ec87d643-eba4-4bb5-a1e5-3f3e36b20da9"
EFIVARS = pathlib.Path("/sys/firmware/efi/efivars")
SETUP_PATH = EFIVARS / f"Setup-{SETUP_GUID}"
EXPECTED_ATTR = 0x00000007
EXPECTED_DATA_LEN = 2671
EXPECTED_TOTAL_LEN = 4 + EXPECTED_DATA_LEN

FS_IOC_GETFLAGS = 0x80086601
FS_IOC_SETFLAGS = 0x40086602
FS_IMMUTABLE_FL = 0x00000010

# Hardware-agnostic Setup offsets (verified against stock A19 SetupPrep IFR):
# (offset_in_Setup_payload, label, target_val, value_names)
TWEAKS = [
    (0x09A, "OROM UI and BANNER",          0x00, {0: "Disabled", 1: "Enabled"}),
    (0x920, "Allow OROMs Keyboard Access", 0x00, {0: "Disable", 1: "Enable", 2: "One Time"}),
    (0xA08, "PCI Bus Configuration",       0x00, {0: "64 Buses", 1: "128 Buses", 2: "256 Buses"}),
    (0xA25, "Serial Message Debug Level",  0x01, {1: "Minimum", 2: "Maximum", 4: "Trace", 10: "Memory Training"}),
]


def read_setup_raw() -> tuple[int, bytearray]:
    if not SETUP_PATH.exists():
        raise FileNotFoundError(f"EFI variable not found: {SETUP_PATH}")
    raw = SETUP_PATH.read_bytes()
    if len(raw) != EXPECTED_TOTAL_LEN:
        raise RuntimeError(f"Unexpected size for {SETUP_PATH}: {len(raw)} B (expected {EXPECTED_TOTAL_LEN} B)")
    attr = struct.unpack_from("<I", raw, 0)[0]
    if attr != EXPECTED_ATTR:
        raise RuntimeError(f"Unexpected Setup attributes: 0x{attr:08x}")
    return attr, bytearray(raw[4:])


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
            raise RuntimeError(f"Failed to clear immutable flag on {path}: {res.stderr.strip()}")


def write_setup_raw(full_raw: bytes) -> None:
    if len(full_raw) != EXPECTED_TOTAL_LEN:
        raise ValueError(f"Invalid Setup efivar size: {len(full_raw)}")
    if os.geteuid() != 0:
        raise PermissionError("Root privileges (sudo) required to modify Setup NVRAM.")
    clear_immutable(SETUP_PATH)
    fd = os.open(SETUP_PATH, os.O_WRONLY, 0o644)
    try:
        written = os.write(fd, full_raw)
    finally:
        os.close(fd)
    if written != len(full_raw):
        raise RuntimeError(f"Short write to Setup: {written}/{len(full_raw)}")
    rb = SETUP_PATH.read_bytes()
    if rb != full_raw:
        raise RuntimeError("Readback mismatch after writing Setup!")


def cmd_status() -> int:
    attr, data = read_setup_raw()
    print(f"=== Live Setup ({len(data)} B, attr=0x{attr:x}) ===")
    for off, label, target, names in TWEAKS:
        v = data[off]
        cur_s = names.get(v, f"0x{v:02x}")
        targ_s = names.get(target, f"0x{target:02x}")
        mark = "OK" if v == target else f"can -> {targ_s} (0x{target:02x})"
        print(f"  0x{off:03x} {label:32s}: 0x{v:02x} ({cur_s:10s})  [{mark}]")
    print(
        "\nNote: Dell T5600 Setup tokens for OROM Keyboard Access, Serial Port, and USB Boot Support\n"
        "      may be overwritten by SMBIOS DA tokens if changed only in Linux. Set those in F2 Setup UI."
    )
    return 0


def cmd_apply() -> int:
    attr, data = read_setup_raw()

    backup_path = pathlib.Path.cwd() / "Setup-backup-before-speedup.efivar"
    raw_orig = struct.pack("<I", attr) + bytes(data)
    if not backup_path.exists():
        backup_path.write_bytes(raw_orig)
        print(f"Saved Setup NVRAM backup: {backup_path} ({len(raw_orig)} B)")
    else:
        print(f"Using existing Setup backup: {backup_path}")

    new_data = bytearray(data)
    changed = []
    for off, label, target, _names in TWEAKS:
        old = new_data[off]
        if old != target:
            new_data[off] = target
            changed.append((off, label, old, target))

    if not changed:
        print("All 4 safe Setup speedup tweaks are already applied.")
        return 0

    new_raw = struct.pack("<I", attr) + bytes(new_data)
    write_setup_raw(new_raw)
    print(f"Applied {len(changed)} changes:")
    for off, label, old, new in changed:
        print(f"  0x{off:03x} {label}: 0x{old:02x} -> 0x{new:02x}")
    return cmd_status()


def cmd_restore(path_str: str) -> int:
    src = pathlib.Path(path_str)
    if not src.exists():
        raise FileNotFoundError(f"Backup file not found: {src}")
    raw = src.read_bytes()
    write_setup_raw(raw)
    print(f"Restored Setup NVRAM from {src} ({len(raw)} B)")
    return cmd_status()


def main() -> int:
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print(
            "Usage:\n"
            "  python3 apply_setup_speedups.py status\n"
            "  sudo python3 apply_setup_speedups.py apply\n"
            "  sudo python3 apply_setup_speedups.py restore <Setup-backup.efivar>"
        )
        return 1
    cmd = sys.argv[1]
    if cmd == "status":
        return cmd_status()
    if cmd == "apply":
        return cmd_apply()
    if cmd == "restore" and len(sys.argv) == 3:
        return cmd_restore(sys.argv[2])
    print("Invalid arguments.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
