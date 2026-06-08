#!/usr/bin/env python3
"""
Convert images to WebP and stage locally (no AWS upload).
Staged files go to outputs/staged/ and are recorded in capy-uploads.csv.

Usage:
    python3 stage_webp.py image1.png [image2.jpg ...]
"""

import csv
import sys
from datetime import datetime, timezone
from pathlib import Path
from PIL import Image

WEBP_QUALITY = 90
BASE_DIR  = Path(__file__).parent
STAGE_DIR = BASE_DIR / "staged"
CSV_PATH  = BASE_DIR / "capy-uploads.csv"
CSV_HEADERS = ["filename", "url", "upload_date", "size_kb", "status"]


def to_webp(src: Path) -> Path:
    STAGE_DIR.mkdir(exist_ok=True)
    dst = STAGE_DIR / (src.stem + ".webp")
    img = Image.open(src)
    img = img.convert("RGBA" if img.mode in ("RGBA", "LA", "P") else "RGB")
    img.save(dst, "WEBP", quality=WEBP_QUALITY, method=6)
    return dst


def already_staged(filename: str) -> bool:
    if not CSV_PATH.exists():
        return False
    with open(CSV_PATH, newline="", encoding="utf-8") as f:
        return any(row.get("filename") == filename for row in csv.DictReader(f))


def append_csv(filename: str, size_kb: int):
    is_new = not CSV_PATH.exists()
    with open(CSV_PATH, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_HEADERS)
        if is_new:
            writer.writeheader()
        writer.writerow({
            "filename":    filename,
            "url":         "",   # filled in after S3 upload
            "upload_date": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"),
            "size_kb":     size_kb,
            "status":      "待上传",
        })


def main(paths: list[str]):
    staged = []
    for raw in paths:
        src = Path(raw).resolve()
        if not src.exists():
            print(f"  SKIP (not found): {raw}")
            continue
        try:
            dst = to_webp(src)
            size_kb = dst.stat().st_size // 1024
            if already_staged(dst.name):
                print(f"  Already staged: {dst.name}")
            else:
                append_csv(dst.name, size_kb)
                print(f"  Staged: {dst.name}  ({size_kb} KB)")
            staged.append(dst.name)
        except Exception as e:
            print(f"  ERROR ({src.name}): {e}")

    print(f"\n{len(staged)} file(s) staged → outputs/staged/")
    print("Open the gallery:  python3 server.py")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python3 stage_webp.py <image1> [image2 ...]")
        sys.exit(1)
    main(sys.argv[1:])
