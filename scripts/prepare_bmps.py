#!/usr/bin/env python3
"""Convert PNG splash assets into 24-bit bottom-up uncompressed BMP files for BIOS insertion."""

import argparse
import pathlib
import struct
from PIL import Image

REPO_DIR = pathlib.Path(__file__).resolve().parent.parent


def write_bmp24_bottomup(im: Image.Image, out_path: pathlib.Path) -> None:
    """Write an uncompressed 24-bit BI_RGB bottom-up Windows BMP."""
    rgb = im.convert("RGB")
    w, h = rgb.size
    row_raw = w * 3
    row_stride = (row_raw + 3) & ~3
    pad = b"\x00" * (row_stride - row_raw)
    img_sz = row_stride * h
    file_sz = 54 + img_sz

    # Windows BITMAPFILEHEADER (14 B) + BITMAPINFOHEADER (40 B)
    hdr = struct.pack(
        "<2sIHHI IiiHHIIiiII",
        b"BM",
        file_sz,
        0,
        0,
        54,
        40,
        w,
        h,       # positive height => bottom-up
        1,       # planes
        24,      # bpp
        0,       # BI_RGB (uncompressed)
        img_sz,
        2835,    # 72 DPI X
        2835,    # 72 DPI Y
        0,
        0,
    )
    assert len(hdr) == 54
    px = rgb.tobytes()
    rows = bytearray()
    for y in range(h - 1, -1, -1):
        start = y * row_raw
        row = px[start : start + row_raw]
        bgr = bytearray(row_raw)
        bgr[0::3] = row[2::3]
        bgr[1::3] = row[1::3]
        bgr[2::3] = row[0::3]
        rows.extend(bgr)
        if pad:
            rows.extend(pad)
    data = hdr + bytes(rows)
    assert len(data) == file_sz
    out_path.write_bytes(data)


def main() -> None:
    ap = argparse.ArgumentParser(description="Build 24-bit uncompressed splash BMPs from PNG assets.")
    ap.add_argument("--assets-dir", type=pathlib.Path, default=REPO_DIR / "assets")
    ap.add_argument("--out-dir", type=pathlib.Path, default=REPO_DIR / "build")
    args = ap.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)

    center_png = args.assets_dir / "logo_e_center.png"
    im_center = Image.open(center_png).convert("RGB")
    if im_center.size != (760, 380):
        im_center = im_center.resize((760, 380), Image.Resampling.LANCZOS)
    center_bmp = args.out_dir / "logo_e_center.bmp"
    write_bmp24_bottomup(im_center, center_bmp)
    assert center_bmp.stat().st_size == 54 + 760 * 3 * 380

    badge_png = args.assets_dir / "logo_e_badge.png"
    im_badge = Image.open(badge_png).convert("RGB")
    if im_badge.size != (172, 52):
        im_badge = im_badge.resize((172, 52), Image.Resampling.LANCZOS)
    badge_bmp = args.out_dir / "logo_e_badge.bmp"
    write_bmp24_bottomup(im_badge, badge_bmp)
    assert badge_bmp.stat().st_size == 54 + 172 * 3 * 52

    print(f"Wrote {center_bmp} ({center_bmp.stat().st_size} B)")
    print(f"Wrote {badge_bmp} ({badge_bmp.stat().st_size} B)")


if __name__ == "__main__":
    main()
