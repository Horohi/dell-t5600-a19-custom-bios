#!/usr/bin/env python3
"""Build and statically verify Dell Precision T5600 A19 Custom 2.6 firmware images from a stock dump."""

import argparse
import hashlib
import lzma
import os
import pathlib
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import uuid

REPO_DIR = pathlib.Path(__file__).resolve().parent.parent

GUID_CSMCORE = "A062CF1F-8473-4AA3-8793-600BC4FFE9A8"
GUID_COREDXE = "5AE3F37E-4EAE-41AE-8240-35465B5E81EB"
GUID_PCIBUS = "3C1DE39F-D207-408A-AACC-731CFB7F1DD7"
GUID_SETUPPREP = "899407D7-99FE-43D8-9A21-79EC328CAC21"
GUID_QPI = "5C08C7C8-24C2-4400-9627-CF2869421E06"
GUID_CSMVIDEO = "29CF55F8-B675-4F5D-8F2F-B87A3ECFD063"
GUID_GSET = "2FB92EFA-2EE0-4BAE-9EB6-7444125E1EF7"
GUID_RUNTIME = "CBC59C4A-383A-41EB-A8EE-4498AEA567E4"
GUID_POSTTIMER = "54543536-2026-4139-A190-543536303001"
GUID_AMITSE = "B1DA0ADF-4F77-4070-A88E-BFFE1C60529A"
GUID_OEMBADGING = "E3932A34-5729-4F24-9FB1-D7409B456A15"
GUID_PROGRESSBAR = "76BE1ABF-1E1E-321D-B7F0-9E0984FDDABC"
GUID_LOGO_DELL = "EB3001D5-F827-4938-95E2-5C8F644B966F"
GUID_LOGO_F12 = "F8C4B76D-4D4B-4CF9-BCDF-384644F385C6"
GUID_LOGO_SUBTITLE = "7225BDBD-F72C-4955-9F5D-E86C143D8026"

TITLE_SLOT_24 = b"Settings A19 Custom 2.3\x00"

LAYOUT_TEXT = (REPO_DIR / "flashrom-t5600.layout").read_text(encoding="utf-8")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def align_up(val: int, align: int) -> int:
    return (val + align - 1) & ~(align - 1)


def pad4_sections(sections: list[bytes]) -> bytes:
    """Concatenate EFI sections with 4-byte zero padding between (but not after last) sections."""
    out = bytearray()
    for idx, sec in enumerate(sections):
        out.extend(sec)
        if idx + 1 < len(sections):
            rem = len(out) & 3
            if rem:
                out.extend(b"\x00" * (4 - rem))
    return bytes(out)


def make_section(stype: int, payload: bytes) -> bytes:
    total = 4 + len(payload)
    assert total < 0x1000000, f"Section exceeds 16 MiB FFSv2 limit: 0x{total:x}"
    hdr = bytes((total & 0xFF, (total >> 8) & 0xFF, (total >> 16) & 0xFF, stype))
    return hdr + payload


def make_encap_ctype0(inner_sections: list[bytes]) -> bytes:
    inner = pad4_sections(inner_sections)
    total = 9 + len(inner)
    hdr = (
        bytes((total & 0xFF, (total >> 8) & 0xFF, (total >> 16) & 0xFF, 0x01))
        + struct.pack("<IB", len(inner), 0x00)
    )
    return hdr + inner


def make_encap_lzma(uncomp_payload: bytes, lzma_payload: bytes) -> bytes:
    total = 9 + len(lzma_payload)
    hdr = (
        bytes((total & 0xFF, (total >> 8) & 0xFF, (total >> 16) & 0xFF, 0x01))
        + struct.pack("<IB", len(uncomp_payload), 0x02)
    )
    return hdr + lzma_payload


def make_ffs_file(guid_str: str, ftype: int, attr: int, state: int, body: bytes) -> bytes:
    fsize = 24 + len(body)
    assert fsize < 0x1000000
    gbytes = uuid.UUID(guid_str).bytes_le
    hdr = bytearray(24)
    hdr[0:16] = gbytes
    hdr[18] = ftype
    hdr[19] = attr
    hdr[20] = fsize & 0xFF
    hdr[21] = (fsize >> 8) & 0xFF
    hdr[22] = (fsize >> 16) & 0xFF
    hdr[23] = state
    hdr[16] = (-sum(hdr[0:16]) - sum(hdr[18:23])) & 0xFF
    hdr[17] = ((-sum(body)) & 0xFF) if (attr & 0x40) else 0xAA
    return bytes(hdr) + body


def parse_fv_files(fv_data: bytes, base: int = 0) -> tuple[bool, list[dict]]:
    sig = fv_data[base + 40 : base + 44]
    if sig != b"_FVH":
        raise AssertionError(f"Invalid FV signature {sig!r} at 0x{base:x}")
    fv_len = struct.unpack_from("<Q", fv_data, base + 32)[0]
    hdr_len = struct.unpack_from("<H", fv_data, base + 48)[0]
    words = struct.unpack_from(f"<{hdr_len // 2}H", fv_data, base)
    fv_ck_ok = (sum(words) & 0xFFFF) == 0

    pos = (base + hdr_len + 7) & ~7
    end = base + fv_len
    files = []
    while pos + 24 <= end:
        hdr = fv_data[pos : pos + 24]
        if hdr == b"\xff" * 24 or hdr == b"\x00" * 24:
            break
        guid = str(uuid.UUID(bytes_le=hdr[0:16])).upper()
        hsum, dsum, ftype, attr, state = hdr[16], hdr[17], hdr[18], hdr[19], hdr[23]
        fsize = hdr[20] | (hdr[21] << 8) | (hdr[22] << 16)
        assert fsize >= 24 and pos + fsize <= end
        calc_hsum = (-sum(hdr[0:16]) - sum(hdr[18:23])) & 0xFF
        body = fv_data[pos + 24 : pos + fsize]
        dsum_ok = (dsum == ((-sum(body)) & 0xFF)) if (attr & 0x40) else (dsum in (0xAA, 0x5A))
        files.append(
            {
                "off": pos,
                "guid": guid,
                "type": ftype,
                "attr": attr,
                "state": state,
                "size": fsize,
                "raw": fv_data[pos : pos + fsize],
                "hsum_ok": hsum == calc_hsum,
                "dsum_ok": dsum_ok,
            }
        )
        pos = align_up(pos + fsize, 8)
    return fv_ck_ok, files


def parse_ffs_sections(body: bytes) -> list[tuple[int, bytes]]:
    secs = []
    pos = 0
    while pos + 4 <= len(body):
        ssz = body[pos] | (body[pos + 1] << 8) | (body[pos + 2] << 16)
        st = body[pos + 3]
        assert ssz >= 4 and pos + ssz <= len(body)
        secs.append((st, body[pos : pos + ssz]))
        pos = align_up(pos + ssz, 4)
    return secs


def load_elf_symbols(elf_path: pathlib.Path) -> dict[str, int]:
    out = subprocess.check_output(["nm", "-n", str(elf_path)], text=True)
    syms = {}
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 3:
            syms[parts[2]] = int(parts[0], 16)
    return syms


def patch_gset_ffs(
    stock_ffs: bytes,
    board_bios: bytes,
    uefiextract: str,
    build_dir: pathlib.Path,
    title_slot: bytes = TITLE_SLOT_24,
) -> tuple[bytes, dict[str, int]]:
    """Patch GSet PE32+ with .cust section, 7 hooks, and build title; repack uncompressed."""
    assert len(title_slot) == 24
    hdr = stock_ffs[:24]
    ftype, attr, state = hdr[18], hdr[19], hdr[23]
    assert ftype == 0x07 and attr == 0x40
    top_secs = parse_ffs_sections(stock_ffs[24:])
    assert [st for st, _ in top_secs] == [0x13, 0x01, 0x18]
    depex_sec, encap_sec, freeform_sec = top_secs[0][1], top_secs[1][1], top_secs[2][1]
    assert encap_sec[8] == 0x01

    with tempfile.TemporaryDirectory() as td:
        tmp_bios = pathlib.Path(td) / "stock.bin"
        tmp_bios.write_bytes(board_bios)
        subprocess.run([uefiextract, str(tmp_bios), "all"], check=True, capture_output=True)
        dump_dir = tmp_bios.with_suffix(".bin.dump")
        gset_pe = None
        gset_ui_sec = None
        for info in dump_dir.rglob("info.txt"):
            if f"File GUID: {GUID_GSET}" in info.read_text(errors="ignore"):
                for sub in info.parent.rglob("info.txt"):
                    stxt = sub.read_text(errors="ignore")
                    if "Subtype: PE32 image" in stxt:
                        gset_pe = (sub.parent / "body.bin").read_bytes()
                    elif "Subtype: UI" in stxt:
                        gset_ui_sec = (sub.parent / "header.bin").read_bytes() + (sub.parent / "body.bin").read_bytes()
                break
        assert gset_pe is not None and gset_ui_sec is not None, "Failed to unpack GSet via UEFIExtract"

    assert len(gset_pe) == 0x71940
    pe_off = struct.unpack_from("<I", gset_pe, 0x3C)[0]
    img_base = struct.unpack_from("<Q", gset_pe, pe_off + 24 + 24)[0]
    nsec = struct.unpack_from("<H", gset_pe, pe_off + 6)[0]
    opt_sz = struct.unpack_from("<H", gset_pe, pe_off + 20)[0]
    cksum = struct.unpack_from("<I", gset_pe, pe_off + 24 + 64)[0]
    rel_rva, rel_sz = struct.unpack_from("<II", gset_pe, pe_off + 24 + 112 + 5 * 8)
    assert img_base == 0x180000000 and nsec == 7 and cksum == 0
    assert rel_rva == 0x705C0 and rel_sz == 0x1380

    cust_blob = (build_dir / "gset_hooks.bin").read_bytes()
    assert len(cust_blob) > 0 and (len(cust_blob) & 0x1F) == 0
    syms = load_elf_symbols(build_dir / "gset_hooks.elf")

    pe = bytearray(gset_pe) + cust_blob
    sec6_off = pe_off + 24 + opt_sz + 6 * 40
    assert pe[sec6_off : sec6_off + 6] == b".reloc"
    new_sec6_sz = 0x1380 + len(cust_blob)
    struct.pack_into("<I", pe, sec6_off + 8, new_sec6_sz)
    struct.pack_into("<I", pe, sec6_off + 16, new_sec6_sz)
    struct.pack_into("<I", pe, sec6_off + 36, 0xE0000060)
    struct.pack_into("<I", pe, pe_off + 24 + 56, 0x71940 + len(cust_blob))

    hooks = [
        ("Hook_BuildTitle",     0x2EF37, bytes.fromhex("e80c00ffff"), 0xE8, syms["Hook_BuildTitle"]),
        ("Hook_ReadKey",        0x18CC6, bytes.fromhex("e8e182feff"), 0xE8, syms["Hook_ReadKey"]),
        ("Tramp_HorizLine",     0x1CFDC, bytes.fromhex("48897c2408"), 0xE9, syms["Tramp_HorizLine"]),
        ("Tramp_VertLine",      0x1D038, bytes.fromhex("48897c2408"), 0xE9, syms["Tramp_VertLine"]),
        ("Tramp_DrawTextView",  0x1D734, bytes.fromhex("4c894c2420"), 0xE9, syms["Tramp_DrawTextView"]),
        ("Tramp_LineView",      0x1CA18, bytes.fromhex("48895c2410"), 0xE9, syms["Tramp_LineView"]),
        ("Tramp_DrawRleBitmap", 0x1DD08, bytes.fromhex("4c89442418"), 0xE9, syms["Tramp_DrawRleBitmap"]),
    ]
    for name, off, exp_bytes, opcode, target_va in hooks:
        actual = bytes(pe[off : off + 5])
        assert actual == exp_bytes, f"{name} @0x{off:x}: expected {exp_bytes.hex()}, got {actual.hex()}"
        rel32 = target_va - (img_base + off + 5)
        pe[off : off + 5] = struct.pack("<Bi", opcode, rel32)

    assert bytes(pe[0x65398 : 0x65398 + 24]) == b"Settings" + b"\x00" * 16
    pe[0x65398 : 0x65398 + 24] = title_slot
    assert bytes(pe[0x68230 : 0x68230 + 248 * 3]) == gset_pe[0x68230 : 0x68230 + 248 * 3]

    pe_sec = make_section(0x10, bytes(pe))
    encap_mod = make_encap_ctype0([pe_sec, gset_ui_sec])
    new_body = pad4_sections([depex_sec, encap_mod, freeform_sec])
    return make_ffs_file(GUID_GSET, ftype, attr, state, new_body), syms


def patch_csmvideo_ffs(stock_ffs: bytes, build_dir: pathlib.Path) -> tuple[bytes, dict[str, int]]:
    """Extend CsmVideo PE32+ with .cust ArmOnce hook at 0x178d and repack FFS."""
    hdr = stock_ffs[:24]
    ftype, attr, state = hdr[18], hdr[19], hdr[23]
    assert ftype == 0x07 and attr == 0x40 and state == 0xF8
    top_secs = parse_ffs_sections(stock_ffs[24:])
    assert [st for st, _ in top_secs] == [0x01]
    encap_sec = top_secs[0][1]
    assert encap_sec[8] == 0x00
    inner_secs = parse_ffs_sections(encap_sec[9:])
    assert [st for st, _ in inner_secs] == [0x10, 0x15]

    stock_pe = inner_secs[0][1][4:]
    ui_sec = inner_secs[1][1]
    assert len(stock_pe) == 0x45A0 and len(ui_sec) == 0x16

    pe_off = struct.unpack_from("<I", stock_pe, 0x3C)[0]
    img_base = struct.unpack_from("<Q", stock_pe, pe_off + 24 + 24)[0]
    nsec = struct.unpack_from("<H", stock_pe, pe_off + 6)[0]
    opt_sz = struct.unpack_from("<H", stock_pe, pe_off + 20)[0]
    cksum = struct.unpack_from("<I", stock_pe, pe_off + 24 + 64)[0]
    rel_rva, rel_sz = struct.unpack_from("<II", stock_pe, pe_off + 24 + 112 + 5 * 8)
    assert img_base == 0x180000000 and nsec == 5 and cksum == 0
    assert rel_rva == 0x4580 and rel_sz == 0x20

    cust_blob = (build_dir / "csmvideo_hooks.bin").read_bytes()
    assert len(cust_blob) > 0 and (len(cust_blob) & 0x1F) == 0
    syms = load_elf_symbols(build_dir / "csmvideo_hooks.elf")

    pe = bytearray(stock_pe) + cust_blob
    sec4_off = pe_off + 24 + opt_sz + 4 * 40
    assert pe[sec4_off : sec4_off + 6] == b".reloc"
    new_sec4_sz = 0x20 + len(cust_blob)
    struct.pack_into("<I", pe, sec4_off + 8, new_sec4_sz)
    struct.pack_into("<I", pe, sec4_off + 16, new_sec4_sz)
    struct.pack_into("<I", pe, sec4_off + 36, 0xE0000060)
    struct.pack_into("<I", pe, pe_off + 24 + 56, 0x45A0 + len(cust_blob))

    off = 0x178D
    assert bytes(pe[off : off + 5]) == bytes.fromhex("443af7743d")
    rel32 = syms["Tramp_CsmVideoFilter"] - (img_base + off + 5)
    pe[off : off + 5] = struct.pack("<Bi", 0xE9, rel32)

    pe_sec = make_section(0x10, bytes(pe))
    encap_mod = make_encap_ctype0([pe_sec, ui_sec])
    return make_ffs_file(GUID_CSMVIDEO, ftype, attr, state, encap_mod), syms


def patch_amitse_ffs(stock_ffs: bytes, build_dir: pathlib.Path) -> tuple[bytes, dict[str, int]]:
    """Extend AMITSE PE32+ with .cust 1920x1080-with-800x600-fallback hook at 0x0b8be."""
    hdr = stock_ffs[:24]
    ftype, attr, state = hdr[18], hdr[19], hdr[23]
    assert ftype == 0x07 and attr == 0x40 and state == 0xF8
    top_secs = parse_ffs_sections(stock_ffs[24:])
    assert [st for st, _ in top_secs] == [0x01]
    encap_sec = top_secs[0][1]
    assert encap_sec[8] == 0x00
    inner_secs = parse_ffs_sections(encap_sec[9:])
    assert [st for st, _ in inner_secs] == [0x10, 0x18, 0x18, 0x15]

    stock_pe = inner_secs[0][1][4:]
    assert len(stock_pe) == 0x2E0C0
    pe_off = struct.unpack_from("<I", stock_pe, 0x3C)[0]
    img_base = struct.unpack_from("<Q", stock_pe, pe_off + 24 + 24)[0]
    nsec = struct.unpack_from("<H", stock_pe, pe_off + 6)[0]
    opt_sz = struct.unpack_from("<H", stock_pe, pe_off + 20)[0]
    cksum = struct.unpack_from("<I", stock_pe, pe_off + 24 + 64)[0]
    rel_rva, rel_sz = struct.unpack_from("<II", stock_pe, pe_off + 24 + 112 + 5 * 8)
    assert img_base == 0x180000000 and nsec == 5 and cksum == 0
    assert rel_rva == 0x2DDA0 and rel_sz == 0x320

    cust_blob = (build_dir / "amitse_hooks.bin").read_bytes()
    assert len(cust_blob) > 0 and (len(cust_blob) & 0x1F) == 0
    syms = load_elf_symbols(build_dir / "amitse_hooks.elf")

    pe = bytearray(stock_pe) + cust_blob
    sec4_off = pe_off + 24 + opt_sz + 4 * 40
    assert pe[sec4_off : sec4_off + 6] == b".reloc"
    new_sec4_sz = 0x320 + len(cust_blob)
    struct.pack_into("<I", pe, sec4_off + 8, new_sec4_sz)
    struct.pack_into("<I", pe, sec4_off + 16, new_sec4_sz)
    struct.pack_into("<I", pe, sec4_off + 36, 0xE0000060)
    struct.pack_into("<I", pe, pe_off + 24 + 56, 0x2E0C0 + len(cust_blob))

    off = 0x0B8BE
    assert bytes(pe[off : off + 5]) == bytes.fromhex("488bdf3938"), f"Unexpected AMITSE bytes: {pe[off:off+5].hex()}"
    rel32 = syms["Tramp_AmitsePickMode"] - (img_base + off + 5)
    pe[off : off + 5] = struct.pack("<Bi", 0xE9, rel32)

    rev_off = 0x07808
    assert bytes(pe[rev_off : rev_off + 5]) == bytes.fromhex("e857460000"), (
        f"Unexpected AMITSE BIOS Rev call bytes: {pe[rev_off:rev_off+5].hex()}"
    )
    pe[rev_off : rev_off + 5] = b"\x90" * 5

    pb_call_off = 0x078DA
    assert bytes(pe[pb_call_off : pb_call_off + 5]) == bytes.fromhex("e81d360000"), (
        f"Unexpected AMITSE DrawDellProgressBar call bytes: {pe[pb_call_off:pb_call_off+5].hex()}"
    )
    pe[pb_call_off : pb_call_off + 5] = b"\x90" * 5

    pb_fn_off = 0x0AEFC
    assert bytes(pe[pb_fn_off : pb_fn_off + 7]) == bytes.fromhex("488bc448895808"), (
        f"Unexpected AMITSE DrawDellProgressBar prologue bytes: {pe[pb_fn_off:pb_fn_off+7].hex()}"
    )
    pe[pb_fn_off : pb_fn_off + 7] = bytes.fromhex("33c0c390909090")

    pe_sec = make_section(0x10, bytes(pe))
    encap_mod = make_encap_ctype0([pe_sec, inner_secs[1][1], inner_secs[2][1], inner_secs[3][1]])
    return make_ffs_file(GUID_AMITSE, ftype, attr, state, encap_mod), syms


def patch_progressbar_ffs(stock_ffs: bytes) -> bytes:
    """Return EFI_SUCCESS early at ProgressBar EntryPoint (+0x2e4) to remove bar and stalls."""
    hdr = stock_ffs[:24]
    ftype, attr, state = hdr[18], hdr[19], hdr[23]
    assert ftype == 0x07 and attr == 0x40 and state == 0xF8
    top_secs = parse_ffs_sections(stock_ffs[24:])
    assert [st for st, _ in top_secs] == [0x13, 0x01]
    depex_sec, encap_sec = top_secs[0][1], top_secs[1][1]
    assert encap_sec[8] == 0x00
    inner_secs = parse_ffs_sections(encap_sec[9:])
    assert [st for st, _ in inner_secs] == [0x10, 0x15]

    stock_pe = inner_secs[0][1][4:]
    ui_sec = inner_secs[1][1]
    assert len(stock_pe) == 0xB60
    pe_off = struct.unpack_from("<I", stock_pe, 0x3C)[0]
    ep = struct.unpack_from("<I", stock_pe, pe_off + 24 + 16)[0]
    assert ep == 0x2E4, f"Unexpected ProgressBar EntryPoint: 0x{ep:x}"

    pe = bytearray(stock_pe)
    assert bytes(pe[ep : ep + 5]) == bytes.fromhex("48895c2408"), (
        f"Unexpected ProgressBar EP bytes: {pe[ep:ep+5].hex()}"
    )
    pe[ep : ep + 5] = bytes.fromhex("33c0c39090")

    pe_sec = make_section(0x10, bytes(pe))
    encap_mod = make_encap_ctype0([pe_sec, ui_sec])
    new_body = pad4_sections([depex_sec, encap_mod])
    return make_ffs_file(GUID_PROGRESSBAR, ftype, attr, state, new_body)


def patch_csmcore_ffs(stock_ffs: bytes, build_dir: pathlib.Path) -> tuple[bytes, dict[str, int]]:
    """Extend CSMCORE PE32+ with .cust ArmOnce SCU skip hook at 0x00385 and repack FFS."""
    hdr = stock_ffs[:24]
    ftype, attr, state = hdr[18], hdr[19], hdr[23]
    assert ftype == 0x07 and attr == 0x40 and state == 0xF8
    top_secs = parse_ffs_sections(stock_ffs[24:])
    assert [st for st, _ in top_secs] == [0x13, 0x01]
    depex_sec, encap_sec = top_secs[0][1], top_secs[1][1]
    assert encap_sec[8] == 0x00
    inner_secs = parse_ffs_sections(encap_sec[9:])
    assert [st for st, _ in inner_secs] == [0x10, 0x15]

    stock_pe = inner_secs[0][1][4:]
    ui_sec = inner_secs[1][1]
    assert len(stock_pe) == 0xE880

    pe_off = struct.unpack_from("<I", stock_pe, 0x3C)[0]
    img_base = struct.unpack_from("<Q", stock_pe, pe_off + 24 + 24)[0]
    nsec = struct.unpack_from("<H", stock_pe, pe_off + 6)[0]
    opt_sz = struct.unpack_from("<H", stock_pe, pe_off + 20)[0]
    cksum = struct.unpack_from("<I", stock_pe, pe_off + 24 + 64)[0]
    rel_rva, rel_sz = struct.unpack_from("<II", stock_pe, pe_off + 24 + 112 + 5 * 8)
    assert img_base == 0x180000000 and nsec == 5 and cksum == 0
    assert (rel_rva, rel_sz) == (0xE820, 0x50)

    cust_blob = (build_dir / "csmcore_hooks.bin").read_bytes()
    assert len(cust_blob) > 0 and (len(cust_blob) & 0x1F) == 0
    syms = load_elf_symbols(build_dir / "csmcore_hooks.elf")

    pe = bytearray(stock_pe) + cust_blob
    sec4_off = pe_off + 24 + opt_sz + 4 * 40
    assert pe[sec4_off : sec4_off + 6] == b".reloc"
    assert struct.unpack_from("<IIII", pe, sec4_off + 8) == (0x50, 0xE820, 0x60, 0xE820)
    new_sec4_sz = 0x60 + len(cust_blob)
    struct.pack_into("<I", pe, sec4_off + 8, new_sec4_sz)
    struct.pack_into("<I", pe, sec4_off + 16, new_sec4_sz)
    struct.pack_into("<I", pe, sec4_off + 36, 0xE0000060)
    struct.pack_into("<I", pe, pe_off + 24 + 56, 0xE880 + len(cust_blob))

    off = 0x00385
    assert bytes(pe[off : off + 5]) == bytes.fromhex("807c244001"), (
        f"Unexpected CSMCORE SCU bytes: {pe[off:off+5].hex()}"
    )
    rel32 = syms["Tramp_CsmCoreSkipScu"] - (img_base + off + 5)
    pe[off : off + 5] = struct.pack("<Bi", 0xE9, rel32)

    pe_sec = make_section(0x10, bytes(pe))
    encap_mod = make_encap_ctype0([pe_sec, ui_sec])
    new_body = pad4_sections([depex_sec, encap_mod])
    return make_ffs_file(GUID_CSMCORE, ftype, attr, state, new_body), syms


def patch_coredxe_ffs(stock_ffs: bytes, build_dir: pathlib.Path) -> tuple[bytes, dict[str, int]]:
    """Extend CORE_DXE PE32+ with .cust ArmOnce PS/2 mouse skip hook and repack FFS."""
    hdr = stock_ffs[:24]
    ftype, attr, state = hdr[18], hdr[19], hdr[23]
    assert ftype == 0x07 and attr == 0x40 and state == 0xF8
    top_secs = parse_ffs_sections(stock_ffs[24:])
    assert [st for st, _ in top_secs] == [0x13, 0x01]
    depex_sec, encap_sec = top_secs[0][1], top_secs[1][1]
    assert encap_sec[8] == 0x00
    inner_secs = parse_ffs_sections(encap_sec[9:])
    assert [st for st, _ in inner_secs] == [0x10, 0x18, 0x15]

    stock_pe = inner_secs[0][1][4:]
    guid_sec = inner_secs[1][1]
    ui_sec = inner_secs[2][1]
    assert len(stock_pe) == 0xA9340

    pe_off = struct.unpack_from("<I", stock_pe, 0x3C)[0]
    img_base = struct.unpack_from("<Q", stock_pe, pe_off + 24 + 24)[0]
    nsec = struct.unpack_from("<H", stock_pe, pe_off + 6)[0]
    opt_sz = struct.unpack_from("<H", stock_pe, pe_off + 20)[0]
    cksum = struct.unpack_from("<I", stock_pe, pe_off + 24 + 64)[0]
    rel_rva, rel_sz = struct.unpack_from("<II", stock_pe, pe_off + 24 + 112 + 5 * 8)
    assert img_base == 0x180000000 and nsec == 5 and cksum == 0
    assert (rel_rva, rel_sz) == (0xA9180, 0x1C0)

    cust_blob = (build_dir / "coredxe_hooks.bin").read_bytes()
    assert len(cust_blob) > 0 and (len(cust_blob) & 0x1F) == 0
    syms = load_elf_symbols(build_dir / "coredxe_hooks.elf")

    pe = bytearray(stock_pe) + cust_blob
    sec4_off = pe_off + 24 + opt_sz + 4 * 40
    assert pe[sec4_off : sec4_off + 6] == b".reloc"
    assert struct.unpack_from("<IIII", pe, sec4_off + 8) == (0x1C0, 0xA9180, 0x1C0, 0xA9180)
    new_sec4_sz = 0x1C0 + len(cust_blob)
    struct.pack_into("<I", pe, sec4_off + 8, new_sec4_sz)
    struct.pack_into("<I", pe, sec4_off + 16, new_sec4_sz)
    struct.pack_into("<I", pe, sec4_off + 36, 0xE0000060)
    struct.pack_into("<I", pe, pe_off + 24 + 56, 0xA9340 + len(cust_blob))

    off1 = 0x08828
    assert bytes(pe[off1 : off1 + 7]) == bytes.fromhex("488b0529e80100"), (
        f"Unexpected CORE_DXE Site1 bytes: {pe[off1:off1+7].hex()}"
    )
    rel1 = syms["Tramp_CoreDxeCheckPs2Mouse"] - (img_base + off1 + 5)
    pe[off1 : off1 + 7] = struct.pack("<BiBB", 0xE9, rel1, 0x90, 0x90)

    off2 = 0x16CDE
    assert bytes(pe[off2 : off2 + 5]) == bytes.fromhex("e85d240000"), (
        f"Unexpected CORE_DXE Site2 bytes: {pe[off2:off2+5].hex()}"
    )
    rel2 = syms["Tramp_CoreDxeSkipPs2Mouse"] - (img_base + off2 + 5)
    pe[off2 : off2 + 5] = struct.pack("<Bi", 0xE8, rel2)

    pe_sec = make_section(0x10, bytes(pe))
    encap_mod = make_encap_ctype0([pe_sec, guid_sec, ui_sec])
    new_body = pad4_sections([depex_sec, encap_mod])
    return make_ffs_file(GUID_COREDXE, ftype, attr, state, new_body), syms


def patch_oembadging_ffs(stock_ffs: bytes) -> bytes:
    """Disable secondary Precision T5600 subtitle BMP and update 1920x1080 coord slots."""
    hdr = stock_ffs[:24]
    ftype, attr, state = hdr[18], hdr[19], hdr[23]
    assert ftype == 0x07 and attr == 0x40 and state == 0xF8
    top_secs = parse_ffs_sections(stock_ffs[24:])
    assert [st for st, _ in top_secs] == [0x01]
    encap_sec = top_secs[0][1]
    assert encap_sec[8] == 0x00
    inner_secs = parse_ffs_sections(encap_sec[9:])
    assert [st for st, _ in inner_secs] == [0x10, 0x15]

    stock_pe = inner_secs[0][1][4:]
    ui_sec = inner_secs[1][1]
    assert len(stock_pe) == 0xD80

    pe = bytearray(stock_pe)
    assert str(uuid.UUID(bytes_le=bytes(pe[0x0A1D : 0x0A1D + 16]))).upper() == GUID_LOGO_SUBTITLE
    assert pe[0x0A45] == 0x01
    pe[0x0A45] = 0x00

    updates = [
        (0, (640, 480, 1, 400, 392), (1920, 1080, 1, 1200, 882)),
        (3, (640, 480, 2, 600, 440), (1920, 1080, 2, 1800, 990)),
        (6, (640, 480, 3, 280, 232), (1920, 1080, 3, 840, 522)),
    ]
    for idx, exp_tuple, new_tuple in updates:
        row_off = 0x0AE0 + idx * 20
        cur = struct.unpack_from("<IIIII", pe, row_off)
        assert cur == exp_tuple, f"OemBadging row[{idx}]: expected {exp_tuple}, got {cur}"
        struct.pack_into("<IIIII", pe, row_off, *new_tuple)

    pe_sec = make_section(0x10, bytes(pe))
    encap_mod = make_encap_ctype0([pe_sec, ui_sec])
    return make_ffs_file(GUID_OEMBADGING, ftype, attr, state, encap_mod)


def patch_bmp_ffs(stock_ffs: bytes, guid_str: str, new_bmp_bytes: bytes) -> bytes:
    """Replace 0x19 raw BMP payload inside an uncompressed Freeform BMP FFS file."""
    hdr = stock_ffs[:24]
    ftype, attr, state = hdr[18], hdr[19], hdr[23]
    assert ftype == 0x02 and attr == 0x40 and state == 0xF8
    top_secs = parse_ffs_sections(stock_ffs[24:])
    assert [st for st, _ in top_secs] == [0x01]
    encap_sec = top_secs[0][1]
    assert encap_sec[8] == 0x00
    inner_secs = parse_ffs_sections(encap_sec[9:])
    assert [st for st, _ in inner_secs] == [0x19]
    assert inner_secs[0][1][4:6] == b"BM"
    assert new_bmp_bytes[:2] == b"BM"

    raw_sec = make_section(0x19, new_bmp_bytes)
    encap_mod = make_encap_ctype0([raw_sec])
    return make_ffs_file(guid_str, ftype, attr, state, encap_mod)


def build_post_timer_ffs(build_dir: pathlib.Path) -> bytes:
    """Wrap T5600PostTimerDxe.efi into an uncompressed DXE driver FFS file."""
    pe_bytes = (build_dir / "T5600PostTimerDxe.efi").read_bytes()
    depex_sec = make_section(0x13, b"\x06\x08")
    pe_sec = make_section(0x10, pe_bytes)
    ui_sec = make_section(0x15, "T5600PostTimerDxe\x00".encode("utf-16le"))
    encap = make_encap_ctype0([pe_sec, ui_sec])
    body = pad4_sections([depex_sec, encap])
    return make_ffs_file(GUID_POSTTIMER, 0x07, 0x40, 0xF8, body)


def collect_ffs_leaf_sections(dump_dir: pathlib.Path) -> tuple[dict[str, dict[str, bytes]], int]:
    """Collect leaf sections per FFS file and assert every Free space is 0xFF."""
    modules: dict[str, dict[str, bytes]] = {}
    free_spaces = 0
    for info_file in sorted(dump_dir.rglob("info.txt")):
        txt = info_file.read_text(errors="ignore")
        if txt.startswith("Type: Free space") or "\nType: Free space" in txt:
            body_file = info_file.parent / "body.bin"
            if body_file.exists():
                bdata = body_file.read_bytes()
                assert all(b == 0xFF for b in bdata), f"Non-0xFF in Free space: {info_file.parent}"
                free_spaces += 1
            continue
        if "Type: File" not in txt or "File GUID:" not in txt:
            continue
        guid = next(
            (ln.split(":", 1)[1].strip().upper() for ln in txt.splitlines() if ln.startswith("File GUID:")),
            "",
        )
        if not guid:
            continue

        fdir = info_file.parent
        leaves: dict[str, bytes] = {}
        sec_idx = 0
        stack = sorted([c for c in fdir.iterdir() if c.is_dir()])
        while stack:
            sdir = stack.pop(0)
            s_info = sdir / "info.txt"
            if not s_info.exists():
                continue
            stxt = s_info.read_text(errors="ignore")
            stype = next((ln.strip() for ln in stxt.splitlines() if ln.startswith("Type:")), "")
            if stype in ("Type: Volume", "Type: File", "Type: Free space"):
                continue
            child_dirs = sorted([c for c in sdir.iterdir() if c.is_dir() and (c / "info.txt").exists()])
            if child_dirs:
                stack = child_dirs + stack
                continue
            body_file = sdir / "body.bin"
            if not body_file.exists():
                continue
            ssub = next((ln.strip() for ln in stxt.splitlines() if ln.startswith("Subtype:")), "")
            leaves[f"{sec_idx:02d}:{stype}|{ssub}"] = body_file.read_bytes()
            sec_idx += 1

        if leaves:
            mod_key = guid if guid not in modules else f"{guid}#{fdir.parent.name}"
            modules[mod_key] = leaves
    return modules, free_spaces


def verify_unpacked_gset(
    s_gs: bytes,
    c_gs: bytes,
    title_slot: bytes,
    syms: dict[str, int],
    tdp: pathlib.Path,
    build_dir: pathlib.Path,
) -> None:
    """Verify unpacked GSet PE32+ hooks, returns, strings, palette untouched, and zero SSE."""
    cust_blob = (build_dir / "gset_hooks.bin").read_bytes()
    assert len(s_gs) == 0x71940 and len(c_gs) == 0x71940 + len(cust_blob)
    assert c_gs[0x65398 : 0x65398 + 24] == title_slot
    assert b"T5600 A19 Custom 2.3" in c_gs
    assert s_gs[0x68230 : 0x68230 + 248 * 3] == c_gs[0x68230 : 0x68230 + 248 * 3]

    gs_p = tdp / "gset.efi"
    gs_p.write_bytes(c_gs)
    expected_hooks = [
        (0x2EF37, "call", syms["Hook_BuildTitle"]),
        (0x18CC6, "call", syms["Hook_ReadKey"]),
        (0x1CFDC, "jmp", syms["Tramp_HorizLine"]),
        (0x1D038, "jmp", syms["Tramp_VertLine"]),
        (0x1D734, "jmp", syms["Tramp_DrawTextView"]),
        (0x1CA18, "jmp", syms["Tramp_LineView"]),
        (0x1DD08, "jmp", syms["Tramp_DrawRleBitmap"]),
    ]
    for off, insn, targ in expected_hooks:
        va = 0x180000000 + off
        out = subprocess.check_output(
            ["objdump", "-d", f"--start-address=0x{va:x}", f"--stop-address=0x{va+6:x}", str(gs_p)],
            text=True,
        )
        assert f"{va:x}:" in out and insn in out and f"{targ:x}" in out, f"Hook check failed at 0x{off:x}:\n{out}"

    cust_dis = subprocess.check_output(
        ["objdump", "-d", "--start-address=0x180071940", f"--stop-address=0x{0x180000000+len(c_gs):x}", str(gs_p)],
        text=True,
    )
    assert not re.search(r"xmm|ymm|\bmm[0-7]\b|fld|fstp|memset|memcpy|__chkstk", cust_dis)
    for ret_va in (0x18001CFE1, 0x18001D03D, 0x18001D739, 0x18001CA1D, 0x18001DD0D):
        assert f"{ret_va:x}" in cust_dis, f"Missing trampoline return to 0x{ret_va:x}"


def static_verify(
    board_bios: bytes,
    stock_full12: bytes | None,
    custom_bios: bytes,
    custom_full12: bytes | None,
    build_dir: pathlib.Path,
    out_dir: pathlib.Path,
    uefiextract: str,
    gset_syms: dict[str, int],
    csm_syms: dict[str, int],
    amitse_syms: dict[str, int],
    csmcore_syms: dict[str, int],
    coredxe_syms: dict[str, int],
    logo_center_bmp: bytes,
    logo_badge_bmp: bytes,
) -> list[str]:
    """Run all static verifications and return audit log lines."""
    log: list[str] = []

    assert len(custom_bios) == 6_291_456
    assert custom_bios[0x000000:0x060000] == board_bios[0x000000:0x060000]
    assert custom_bios[0x4A0000:0x600000] == board_bios[0x4A0000:0x600000]
    if stock_full12 is not None and custom_full12 is not None:
        assert len(custom_full12) == 12_582_912
        assert custom_full12[0x000000:0x600000] == stock_full12[0x000000:0x600000]
        assert custom_full12[0x600000:] == custom_bios
        log.append("PASS: 0 bytes changed outside Vol2_Main (0x000000..0x65ffff & 0xaa0000..0xbfffff identical).")
    else:
        log.append("PASS: 0 bytes changed outside Vol2_Main inside 6 MiB BIOS region (nvram/vol1/vol3/vol4 identical).")

    vol2_fv_ok, vol2_outer = parse_fv_files(custom_bios, 0x060000)
    assert vol2_fv_ok and len(vol2_outer) == 1 and vol2_outer[0]["hsum_ok"] and vol2_outer[0]["dsum_ok"]
    outer_fsize = vol2_outer[0]["size"]
    body = custom_bios[0x060060 : 0x060048 + outer_fsize]
    ssize = body[0] | (body[1] << 8) | (body[2] << 16)
    dec = lzma.decompress(body[9:ssize], format=lzma.FORMAT_ALONE)
    s2_size = dec[0] | (dec[1] << 8) | (dec[2] << 16)
    assert dec[3] == 0x17
    nfv = dec[4:s2_size]
    nfv_ok, nfiles = parse_fv_files(nfv, 0)
    bad = [f for f in nfiles if not (f["hsum_ok"] and f["dsum_ok"])]
    assert nfv_ok and not bad and len(nfiles) == 361
    vol3_ok, _ = parse_fv_files(custom_bios, 0x4A0000)
    vol4_ok, vol4_files = parse_fv_files(custom_bios, 0x4C0000)
    assert vol3_ok and vol4_ok and all(f["hsum_ok"] and f["dsum_ok"] for f in vol4_files)
    log.append(f"PASS: FV/FFS checksums valid (outer Vol2 + {len(nfiles)} nested FFS + Vol3_FIT + {len(vol4_files)} Vol4_PEI FFS, bad_ck=0).")

    with tempfile.TemporaryDirectory() as td:
        tdp = pathlib.Path(td)
        sb = tdp / "stock.bin"
        cb = tdp / "custom.bin"
        sb.write_bytes(board_bios)
        cb.write_bytes(custom_bios)
        subprocess.run([uefiextract, str(sb), "all"], check=True, capture_output=True)
        subprocess.run([uefiextract, str(cb), "all"], check=True, capture_output=True)

        s_mods, _ = collect_ffs_leaf_sections(sb.with_suffix(".bin.dump"))
        c_mods, free_cnt = collect_ffs_leaf_sections(cb.with_suffix(".bin.dump"))
        added = sorted(set(c_mods) - set(s_mods))
        removed = sorted(set(s_mods) - set(c_mods))
        changed = sorted(g for g in (set(s_mods) & set(c_mods)) if s_mods[g] != c_mods[g])
        expected_changed = {
            GUID_AMITSE,
            GUID_COREDXE,
            GUID_CSMCORE,
            GUID_CSMVIDEO,
            GUID_GSET,
            GUID_OEMBADGING,
            GUID_PROGRESSBAR,
            GUID_LOGO_DELL,
            GUID_LOGO_F12,
        }
        assert added == [GUID_POSTTIMER], f"Unexpected added: {added}"
        assert removed == [], f"Unexpected removed: {removed}"
        assert set(changed) == expected_changed, f"Unexpected changed: {changed}"
        for g_untouched, lbl in [
            (GUID_PCIBUS, "PciBus"),
            (GUID_SETUPPREP, "SetupPrep"),
            (GUID_QPI, "QpiandMrcInit"),
        ]:
            assert s_mods[g_untouched] == c_mods[g_untouched], f"{lbl} changed!"
        log.append(
            f"PASS: UEFIExtract diff across {len(c_mods)} modules & {free_cnt} 0xFF Free spaces: "
            f"added=[PostTimer], removed=[], changed={len(changed)} (AMITSE/CORE_DXE/CSMCORE/CsmVideo/GSet/OemBadging/ProgressBar/LogoDELL/LogoF12), PciBus/SetupPrep/QpiandMrcInit=0 diffs."
        )

        # Verify unpacked ProgressBar
        c_pb = [v for k, v in c_mods[GUID_PROGRESSBAR].items() if "PE32" in k][0]
        assert len(c_pb) == 0xB60 and c_pb[0x2E4:0x2E9] == bytes.fromhex("33c0c39090")
        pb_p = tdp / "progressbar.efi"
        pb_p.write_bytes(c_pb)
        pb_dis = subprocess.check_output(
            ["objdump", "-d", "--start-address=0x1800002e4", "--stop-address=0x1800002ea", str(pb_p)],
            text=True,
        )
        assert "xor" in pb_dis and "ret" in pb_dis, pb_dis
        log.append("PASS: Unpacked ProgressBar verified (+0x2e4 = xor %eax,%eax; ret; bar + 200msx10 stalls disabled).")

        # Verify unpacked CORE_DXE ArmOnce PS/2 mouse skip hook
        c_cd = [v for k, v in c_mods[GUID_COREDXE].items() if "PE32" in k][0]
        cd_blob = (build_dir / "coredxe_hooks.bin").read_bytes()
        assert len(c_cd) == 0xA9340 + len(cd_blob)
        assert "T5600SkipPs2Mouse".encode("utf-16le") in c_cd
        cd_pe_off = struct.unpack_from("<I", c_cd, 0x3C)[0]
        cd_rel = struct.unpack_from("<II", c_cd, cd_pe_off + 24 + 112 + 5 * 8)
        cd_simg = struct.unpack_from("<I", c_cd, cd_pe_off + 24 + 56)[0]
        assert cd_rel == (0xA9180, 0x1C0) and cd_simg == len(c_cd)
        cd_p = tdp / "coredxe.efi"
        cd_p.write_bytes(c_cd)
        cd_hook1_dis = subprocess.check_output(
            ["objdump", "-d", "--start-address=0x180008828", "--stop-address=0x18000882f", str(cd_p)],
            text=True,
        )
        assert f"{coredxe_syms['Tramp_CoreDxeCheckPs2Mouse']:x}" in cd_hook1_dis and "jmp" in cd_hook1_dis and "nop" in cd_hook1_dis, cd_hook1_dis
        cd_hook2_dis = subprocess.check_output(
            ["objdump", "-d", "--start-address=0x180016cde", "--stop-address=0x180016ce3", str(cd_p)],
            text=True,
        )
        assert f"{coredxe_syms['Tramp_CoreDxeSkipPs2Mouse']:x}" in cd_hook2_dis and "call" in cd_hook2_dis, cd_hook2_dis
        cd_cust_dis = subprocess.check_output(
            ["objdump", "-d", "--start-address=0x1800a9340", f"--stop-address=0x{0x180000000+len(c_cd):x}", str(cd_p)],
            text=True,
        )
        assert not re.search(r"xmm|ymm|\bmm[0-7]\b|fld|fstp|memset|memcpy|__chkstk", cd_cust_dis)
        for addr_s in ("180026fa8", "180027058", "18000882f", "180019140"):
            assert addr_s in cd_cust_dis, f"Missing {addr_s} in CORE_DXE custom disasm"
        log.append(
            f"PASS: Unpacked CORE_DXE ArmOnce PS/2 skip hook verified (+0x8828 -> 0x{coredxe_syms['Tramp_CoreDxeCheckPs2Mouse']:x}, "
            f"+0x16cde -> 0x{coredxe_syms['Tramp_CoreDxeSkipPs2Mouse']:x}, T5600SkipPs2Mouse, .reloc intact, zero SSE)."
        )

        # Verify unpacked CSMCORE ArmOnce SCU skip hook
        c_cc = [v for k, v in c_mods[GUID_CSMCORE].items() if "PE32" in k][0]
        cc_blob = (build_dir / "csmcore_hooks.bin").read_bytes()
        assert len(c_cc) == 0xE880 + len(cc_blob)
        assert "T5600SkipScu".encode("utf-16le") in c_cc
        cc_pe_off = struct.unpack_from("<I", c_cc, 0x3C)[0]
        cc_rel = struct.unpack_from("<II", c_cc, cc_pe_off + 24 + 112 + 5 * 8)
        cc_simg = struct.unpack_from("<I", c_cc, cc_pe_off + 24 + 56)[0]
        assert cc_rel == (0xE820, 0x50) and cc_simg == len(c_cc)
        cc_p = tdp / "csmcore.efi"
        cc_p.write_bytes(c_cc)
        cc_hook_dis = subprocess.check_output(
            ["objdump", "-d", "--start-address=0x180000385", "--stop-address=0x18000038b", str(cc_p)],
            text=True,
        )
        assert f"{csmcore_syms['Tramp_CsmCoreSkipScu']:x}" in cc_hook_dis and "jmp" in cc_hook_dis, cc_hook_dis
        cc_cust_dis = subprocess.check_output(
            ["objdump", "-d", "--start-address=0x18000e880", f"--stop-address=0x{0x180000000+len(c_cc):x}", str(cc_p)],
            text=True,
        )
        assert not re.search(r"xmm|ymm|\bmm[0-7]\b|fld|fstp|memset|memcpy|__chkstk", cc_cust_dis)
        assert "18000ce80" in cc_cust_dis and "18000038c" in cc_cust_dis and "18000038a" in cc_cust_dis
        log.append(
            f"PASS: Unpacked CSMCORE ArmOnce SCU hook verified (+0x385 -> 0x{csmcore_syms['Tramp_CsmCoreSkipScu']:x}, "
            "sym_gRT=0x18000ce80, T5600SkipScu, both returns, .reloc intact, zero SSE)."
        )

        # Verify unpacked AMITSE
        s_ts = [v for k, v in s_mods[GUID_AMITSE].items() if "PE32" in k][0]
        c_ts = [v for k, v in c_mods[GUID_AMITSE].items() if "PE32" in k][0]
        ts_blob = (build_dir / "amitse_hooks.bin").read_bytes()
        assert len(s_ts) == 0x2E0C0 and len(c_ts) == 0x2E0C0 + len(ts_blob)
        assert c_ts[0x07808:0x0780D] == b"\x90" * 5
        assert c_ts[0x078DA:0x078DF] == b"\x90" * 5
        assert c_ts[0x0AEFC:0x0AF03] == bytes.fromhex("33c0c390909090")
        ts_pe_off = struct.unpack_from("<I", c_ts, 0x3C)[0]
        ts_rel = struct.unpack_from("<II", c_ts, ts_pe_off + 24 + 112 + 5 * 8)
        ts_simg = struct.unpack_from("<I", c_ts, ts_pe_off + 24 + 56)[0]
        assert ts_rel == (0x2DDA0, 0x320) and ts_simg == len(c_ts)
        ts_p = tdp / "amitse.efi"
        ts_p.write_bytes(c_ts)
        ts_hook_dis = subprocess.check_output(
            ["objdump", "-d", "--start-address=0x18000b8be", "--stop-address=0x18000b8c4", str(ts_p)],
            text=True,
        )
        assert f"{amitse_syms['Tramp_AmitsePickMode']:x}" in ts_hook_dis and "jmp" in ts_hook_dis, ts_hook_dis
        ts_pb_dis = subprocess.check_output(
            ["objdump", "-d", "--start-address=0x18000aefc", "--stop-address=0x18000af03", str(ts_p)],
            text=True,
        )
        assert "xor" in ts_pb_dis and "ret" in ts_pb_dis, ts_pb_dis
        ts_cust_dis = subprocess.check_output(
            ["objdump", "-d", "--start-address=0x18002e0c0", f"--stop-address=0x{0x180000000+len(c_ts):x}", str(ts_p)],
            text=True,
        )
        assert not re.search(r"xmm|ymm|\bmm[0-7]\b|fld|fstp|memset|memcpy|__chkstk", ts_cust_dis)
        assert "18002ac10" in ts_cust_dis and "18000b92c" in ts_cust_dis and "18000b8c3" in ts_cust_dis
        log.append(
            f"PASS: Unpacked AMITSE verified (+0xb8be -> 0x{amitse_syms['Tramp_AmitsePickMode']:x}, "
            "+0x7808=NOPx5 BIOS Rev off, +0x78da=NOPx5/+0xaefc=ret DrawDellProgressBar off, sym_gBS=0x18002ac10, .reloc intact, zero SSE)."
        )

        # Verify unpacked CsmVideo ArmOnce
        c_cv = [v for k, v in c_mods[GUID_CSMVIDEO].items() if "PE32" in k][0]
        cv_blob = (build_dir / "csmvideo_hooks.bin").read_bytes()
        assert len(c_cv) == 0x45A0 + len(cv_blob)
        cv_p = tdp / "cv.efi"
        cv_p.write_bytes(c_cv)
        cv_hook_dis = subprocess.check_output(
            ["objdump", "-d", "--start-address=0x18000178d", "--stop-address=0x180001793", str(cv_p)],
            text=True,
        )
        assert f"{csm_syms['Tramp_CsmVideoFilter']:x}" in cv_hook_dis and "jmp" in cv_hook_dis
        cv_cust_dis = subprocess.check_output(
            ["objdump", "-d", "--start-address=0x1800045a0", f"--stop-address=0x{0x180000000+len(c_cv):x}", str(cv_p)],
            text=True,
        )
        assert not re.search(r"xmm|ymm|\bmm[0-7]\b|fld|fstp|memset|memcpy|__chkstk", cv_cust_dis)
        assert "1800043a0" in cv_cust_dis and "1800017cf" in cv_cust_dis and "180001792" in cv_cust_dis
        log.append("PASS: Unpacked CsmVideo ArmOnce verified (+0x178d, sym_gRT=0x1800043a0, both returns, zero SSE).")

        # Verify unpacked OemBadgingSupport & Logo BMPs
        c_ob = [v for k, v in c_mods[GUID_OEMBADGING].items() if "PE32" in k][0]
        assert c_ob[0x0A45] == 0x00
        assert struct.unpack_from("<IIIII", c_ob, 0x0AE0 + 0 * 20) == (1920, 1080, 1, 1200, 882)
        assert struct.unpack_from("<IIIII", c_ob, 0x0AE0 + 1 * 20) == (800, 600, 1, 500, 490)
        assert struct.unpack_from("<IIIII", c_ob, 0x0AE0 + 3 * 20) == (1920, 1080, 2, 1800, 990)
        assert struct.unpack_from("<IIIII", c_ob, 0x0AE0 + 6 * 20) == (1920, 1080, 3, 840, 522)
        c_dell_bmp = list(c_mods[GUID_LOGO_DELL].values())[0]
        c_f12_bmp = list(c_mods[GUID_LOGO_F12].values())[0]
        assert c_dell_bmp == logo_center_bmp and c_f12_bmp == logo_badge_bmp
        w1, h1, bpp1 = struct.unpack_from("<ii2xH", c_dell_bmp, 18)
        w2, h2, bpp2 = struct.unpack_from("<ii2xH", c_f12_bmp, 18)
        assert (w1, h1, bpp1) == (760, 380, 24) and (w2, h2, bpp2) == (172, 52, 24)
        log.append(f"PASS: OemBadgingSupport & splash BMPs verified (EB3001D5={w1}x{h1}x{bpp1}bpp, F8C4B76D={w2}x{h2}x{bpp2}bpp, subtitle=disabled).")

        # Verify unpacked GSet
        s_gs = [v for k, v in s_mods[GUID_GSET].items() if "PE32" in k][0]
        c_gs = [v for k, v in c_mods[GUID_GSET].items() if "PE32" in k][0]
        verify_unpacked_gset(s_gs, c_gs, TITLE_SLOT_24, gset_syms, tdp, build_dir)
        log.append("PASS: Unpacked GSet verified (7 hooks, 5 returns, 'Settings A19 Custom 2.3' / 'T5600 A19 Custom 2.3', stock 0x68230, zero SSE).")

        # Verify unpacked T5600PostTimerDxe
        c_pt = [v for k, v in c_mods[GUID_POSTTIMER].items() if "PE32" in k][0]
        for vname in ("T5600BlockIoLog", "T5600TailLog", "T5600SlowLog", "T5600ProfMode"):
            assert vname.encode("utf-16le") in c_pt, f"Missing {vname} in T5600PostTimerDxe"
        pt_p = tdp / "posttimer.efi"
        pt_p.write_bytes(c_pt)
        pt_hdr = subprocess.check_output(["objdump", "-p", str(pt_p)], text=True)
        assert "PE32+" in pt_hdr and "EFI boot service driver" in pt_hdr
        assert "00000000 00000000 Import Directory" in pt_hdr
        pt_pe_off = struct.unpack_from("<I", c_pt, 0x3C)[0]
        pt_ep_rva = struct.unpack_from("<I", c_pt, pt_pe_off + 40)[0]
        pt_imgbase = struct.unpack_from("<Q", c_pt, pt_pe_off + 24 + 24)[0]
        pt_ep_va = pt_imgbase + pt_ep_rva
        pt_dis = subprocess.check_output(["objdump", "-d", str(pt_p)], text=True)
        assert not re.search(r"xmm|ymm|\bmm[0-7]\b|fld|fstp|memset|memcpy|__chkstk", pt_dis)
        efimain_lines: list[str] = []
        in_ep = False
        ep_tag = f"{pt_ep_va:x}:"
        for ln in pt_dis.splitlines():
            if ep_tag in ln:
                in_ep = True
            if in_ep:
                efimain_lines.append(ln)
                if re.search(r"\tret[q]?\b", ln):
                    break
        efimain_dis = "\n".join(efimain_lines)
        assert len(efimain_lines) > 10 and not re.search(r"\t(?:in|inl|rdmsr)\b", efimain_dis), efimain_dis
        log.append(
            f"PASS: Unpacked T5600PostTimerDxe verified (len={len(c_pt)} B, PE32+ BS driver, "
            f"EfiMain@0x{pt_ep_va:x} free of in/rdmsr, BlockIoLog+TailLog+SlowLog present, zero imports/SSE)."
        )

    res = subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=str(out_dir), capture_output=True, text=True)
    assert res.returncode == 0, res.stdout + res.stderr
    log.append("PASS: sha256sum -c SHA256SUMS 100% OK.")
    return log


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Patch a stock Dell Precision T5600 A19 SPI dump to build verified Custom 2.6 images."
    )
    src_grp = ap.add_mutually_exclusive_group(required=True)
    src_grp.add_argument("--full-dump", type=pathlib.Path, help="Path to 12 MiB stock SPI flash dump.")
    src_grp.add_argument("--bios-region", type=pathlib.Path, help="Path to 6 MiB stock A19 BIOS region.")
    ap.add_argument("--build-dir", type=pathlib.Path, default=REPO_DIR / "build", help="Directory with compiled hooks/BMPs.")
    ap.add_argument("--out-dir", type=pathlib.Path, default=REPO_DIR / "out", help="Output directory for patched images.")
    ap.add_argument(
        "--uefiextract",
        type=str,
        default=shutil.which("uefiextract") or "",
        help="Path to UEFIExtract binary (defaults to 'uefiextract' on PATH).",
    )
    args = ap.parse_args()

    if not args.uefiextract or not pathlib.Path(args.uefiextract).exists():
        print(
            "Error: UEFIExtract binary not found (needed to unpack Tiano-compressed GSet and verify output).\n"
            "Install UEFITool/UEFIExtract on PATH or pass --uefiextract /path/to/uefiextract.",
            file=sys.stderr,
        )
        return 1

    stock_full12: bytes | None = None
    if args.full_dump is not None:
        stock_full12 = args.full_dump.read_bytes()
        if len(stock_full12) != 12_582_912:
            print(f"Error: {args.full_dump} is {len(stock_full12)} B (expected 12,582,912 B).", file=sys.stderr)
            return 1
        board_bios = stock_full12[0x600000:0xC00000]
    else:
        assert args.bios_region is not None
        board_bios = args.bios_region.read_bytes()
        if len(board_bios) != 6_291_456:
            print(f"Error: {args.bios_region} is {len(board_bios)} B (expected 6,291,456 B).", file=sys.stderr)
            return 1

    required_artifacts = [
        "gset_hooks.bin", "gset_hooks.elf",
        "csmvideo_hooks.bin", "csmvideo_hooks.elf",
        "amitse_hooks.bin", "amitse_hooks.elf",
        "csmcore_hooks.bin", "csmcore_hooks.elf",
        "coredxe_hooks.bin", "coredxe_hooks.elf",
        "T5600PostTimerDxe.efi",
        "logo_e_center.bmp", "logo_e_badge.bmp",
    ]
    missing = [f for f in required_artifacts if not (args.build_dir / f).is_file()]
    if missing:
        print(f"Error: missing compiled artifacts in {args.build_dir}: {missing}\nRun 'make' first.", file=sys.stderr)
        return 1

    logo_center_bmp = (args.build_dir / "logo_e_center.bmp").read_bytes()
    logo_badge_bmp = (args.build_dir / "logo_e_badge.bmp").read_bytes()

    _, outer_files = parse_fv_files(board_bios, 0x060000)
    outer_fsize = outer_files[0]["size"]
    body = board_bios[0x060060 : 0x060048 + outer_fsize]
    ssize = body[0] | (body[1] << 8) | (body[2] << 16)
    dec = lzma.decompress(body[9:ssize], format=lzma.FORMAT_ALONE)
    s2_size = dec[0] | (dec[1] << 8) | (dec[2] << 16)
    outer_tail_ui = dec[s2_size:]
    nfv = dec[4:s2_size]
    nfv_hdr_len = struct.unpack_from("<H", nfv, 48)[0]
    nfv_len = struct.unpack_from("<Q", nfv, 32)[0]
    nfv_hdr = nfv[: align_up(nfv_hdr_len, 8)]

    _, nfiles = parse_fv_files(nfv, 0)
    assert len(nfiles) == 360 and nfiles[5]["guid"] == GUID_RUNTIME, (
        "Input does not match stock Dell Precision T5600 A19 Vol2_Main structure."
    )

    raw_by_guid = {f["guid"]: f["raw"] for f in nfiles}
    new_gset_ffs, gset_syms = patch_gset_ffs(
        raw_by_guid[GUID_GSET], board_bios, args.uefiextract, args.build_dir, TITLE_SLOT_24
    )
    new_csmv_ffs, csm_syms = patch_csmvideo_ffs(raw_by_guid[GUID_CSMVIDEO], args.build_dir)
    new_amitse_ffs, amitse_syms = patch_amitse_ffs(raw_by_guid[GUID_AMITSE], args.build_dir)
    new_csmcore_ffs, csmcore_syms = patch_csmcore_ffs(raw_by_guid[GUID_CSMCORE], args.build_dir)
    new_coredxe_ffs, coredxe_syms = patch_coredxe_ffs(raw_by_guid[GUID_COREDXE], args.build_dir)
    new_pb_ffs = patch_progressbar_ffs(raw_by_guid[GUID_PROGRESSBAR])
    new_oembadg_ffs = patch_oembadging_ffs(raw_by_guid[GUID_OEMBADGING])
    new_dell_logo_ffs = patch_bmp_ffs(raw_by_guid[GUID_LOGO_DELL], GUID_LOGO_DELL, logo_center_bmp)
    new_f12_logo_ffs = patch_bmp_ffs(raw_by_guid[GUID_LOGO_F12], GUID_LOGO_F12, logo_badge_bmp)
    post_timer_ffs = build_post_timer_ffs(args.build_dir)

    replacements = {
        GUID_GSET: new_gset_ffs,
        GUID_CSMVIDEO: new_csmv_ffs,
        GUID_AMITSE: new_amitse_ffs,
        GUID_CSMCORE: new_csmcore_ffs,
        GUID_COREDXE: new_coredxe_ffs,
        GUID_PROGRESSBAR: new_pb_ffs,
        GUID_OEMBADGING: new_oembadg_ffs,
        GUID_LOGO_DELL: new_dell_logo_ffs,
        GUID_LOGO_F12: new_f12_logo_ffs,
    }

    rebuilt_nfv = bytearray(nfv_hdr)
    for idx, f in enumerate(nfiles):
        chunk = replacements.get(f["guid"], f["raw"])
        rebuilt_nfv.extend(chunk)
        rem = len(rebuilt_nfv) & 7
        if rem:
            rebuilt_nfv.extend(b"\xff" * (8 - rem))
        if idx == 5:
            rebuilt_nfv.extend(post_timer_ffs)
            rem2 = len(rebuilt_nfv) & 7
            if rem2:
                rebuilt_nfv.extend(b"\xff" * (8 - rem2))

    assert len(rebuilt_nfv) < nfv_len, f"Nested FV overflow: 0x{len(rebuilt_nfv):x} >= 0x{nfv_len:x}"
    rebuilt_nfv.extend(b"\xff" * (nfv_len - len(rebuilt_nfv)))

    fv_sec_hdr = struct.pack("<I", 4 + len(rebuilt_nfv))[:3] + b"\x17"
    new_dec = fv_sec_hdr + bytes(rebuilt_nfv) + outer_tail_ui
    assert len(new_dec) == len(dec)

    comp_raw = lzma.compress(
        new_dec,
        format=lzma.FORMAT_ALONE,
        filters=[{"id": lzma.FILTER_LZMA1, "lc": 3, "lp": 0, "pb": 2, "dict_size": 8 * 1024 * 1024}],
    )
    assert comp_raw[5:13] == b"\xff" * 8
    comp = comp_raw[:5] + struct.pack("<Q", len(new_dec)) + comp_raw[13:]
    outer_sec = make_encap_lzma(new_dec, comp)
    outer_ffs = make_ffs_file(
        outer_files[0]["guid"], outer_files[0]["type"], outer_files[0]["attr"], outer_files[0]["state"], outer_sec
    )
    vol2_hdr = board_bios[0x060000:0x060048]
    vol2_len = 0x440000
    assert len(vol2_hdr) + len(outer_ffs) <= vol2_len, f"Vol2_Main overflow: {len(outer_ffs)}"
    vol2_main = vol2_hdr + outer_ffs + b"\xff" * (vol2_len - len(vol2_hdr) - len(outer_ffs))
    print(f"Compressed Vol2_Main FFS: 0x{len(outer_ffs):x} B (free in Vol2_Main: 0x{vol2_len - 0x48 - len(outer_ffs):x} B)")

    custom_bios = board_bios[0x000000:0x060000] + vol2_main + board_bios[0x4A0000:0x600000]
    custom_full12: bytes | None = None
    outputs: list[tuple[str, bytes]] = [
        ("T5600-A19-Custom-2.6-vol2_main.bin", vol2_main),
        ("T5600-A19-Custom-2.6-BIOS-6MiB.bin", custom_bios),
        ("flashrom-t5600.layout", LAYOUT_TEXT.encode("utf-8")),
    ]
    if stock_full12 is not None:
        custom_full12 = stock_full12[0x000000:0x600000] + custom_bios
        outputs.extend([
            ("T5600-A19-Custom-2.6-full-12MiB.bin", custom_full12),
            ("T5600-A19-Custom-2.6-SPI-low-8MiB.bin", custom_full12[0x000000:0x800000]),
            ("T5600-A19-Custom-2.6-SPI-high-4MiB.bin", custom_full12[0x800000:0xC00000]),
        ])

    args.out_dir.mkdir(parents=True, exist_ok=True)
    sums = []
    for fname, content in outputs:
        p = args.out_dir / fname
        p.write_bytes(content)
        h = sha256_hex(content)
        sums.append(f"{h}  {fname}\n")
        print(f"Wrote {p} ({len(content)} B) SHA-256={h}")
    (args.out_dir / "SHA256SUMS").write_text("".join(sums), encoding="utf-8")

    log = static_verify(
        board_bios, stock_full12, custom_bios, custom_full12, args.build_dir, args.out_dir, args.uefiextract,
        gset_syms, csm_syms, amitse_syms, csmcore_syms, coredxe_syms, logo_center_bmp, logo_badge_bmp,
    )
    (args.out_dir / "verify_report_2_6.txt").write_text("\n".join(log) + "\n", encoding="utf-8")
    for line in log:
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
