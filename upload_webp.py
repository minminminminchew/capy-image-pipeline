#!/usr/bin/env python3
"""
Convert images to WebP, upload to AWS S3, and log to capy-uploads.csv.
Returns storage.res-capy.com/... URLs.

Usage:
    python3 upload_webp.py image1.png [image2.jpg ...]

Required env vars:
    AWS_ACCESS_KEY_ID
    AWS_SECRET_ACCESS_KEY
    S3_BUCKET        (default: happycapy-storage)
    S3_PREFIX        (default: blog/)
"""

import csv
import os
import sys
import boto3
from datetime import datetime, timezone
from pathlib import Path
from PIL import Image

# ── Config ────────────────────────────────────────────────────────────────────
BUCKET       = os.environ.get("S3_BUCKET", "happycapy-storage")
S3_PREFIX    = os.environ.get("S3_PREFIX", "blog/")
CDN_DOMAIN   = "storage.res-capy.com"
REGION       = os.environ.get("AWS_REGION", "us-east-1")
WEBP_QUALITY = 90

# CSV lives next to this script
CSV_PATH = Path(__file__).parent / "capy-uploads.csv"
CSV_HEADERS = ["filename", "url", "upload_date", "size_kb", "status"]
# ─────────────────────────────────────────────────────────────────────────────


def to_webp(src: Path, tmp_dir: Path) -> Path:
    dst = tmp_dir / (src.stem + ".webp")
    img = Image.open(src)
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
    else:
        img = img.convert("RGB")
    img.save(dst, "WEBP", quality=WEBP_QUALITY, method=6)
    print(f"  Converted: {src.name} → {dst.name}  ({dst.stat().st_size // 1024} KB)")
    return dst


def upload_to_s3(client, local_path: Path, s3_key: str) -> str:
    client.upload_file(
        str(local_path),
        BUCKET,
        s3_key,
        ExtraArgs={"ContentType": "image/webp"},
    )
    return f"https://{CDN_DOMAIN}/{s3_key}"


def log_to_csv(filename: str, url: str, size_kb: int):
    """Append upload record to CSV. Creates file with headers if missing."""
    is_new = not CSV_PATH.exists()
    with open(CSV_PATH, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_HEADERS)
        if is_new:
            writer.writeheader()
        writer.writerow({
            "filename":    filename,
            "url":         url,
            "upload_date": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"),
            "size_kb":     size_kb,
            "status":      "未使用",
        })


def main(paths: list[str]):
    access_key = os.environ.get("AWS_ACCESS_KEY_ID")
    secret_key  = os.environ.get("AWS_SECRET_ACCESS_KEY")
    if not access_key or not secret_key:
        print("ERROR: Set AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY env vars first.")
        sys.exit(1)

    s3 = boto3.client(
        "s3",
        region_name=REGION,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
    )

    tmp_dir = Path("/tmp/webp_upload")
    tmp_dir.mkdir(parents=True, exist_ok=True)

    results = []
    for raw in paths:
        src = Path(raw).resolve()
        if not src.exists():
            print(f"  SKIP (not found): {raw}")
            continue

        try:
            webp_path = to_webp(src, tmp_dir)
            s3_key    = S3_PREFIX + webp_path.name
            url       = upload_to_s3(s3, webp_path, s3_key)
            size_kb   = webp_path.stat().st_size // 1024
            log_to_csv(webp_path.name, url, size_kb)
            results.append(url)
            print(f"  Uploaded → {url}")
        except Exception as e:
            print(f"  ERROR ({src.name}): {e}")

    print("\n── Final URLs ──────────────────────────────────────────")
    for url in results:
        print(url)
    print(f"\nLogged to: {CSV_PATH}")

    return results


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python3 upload_webp.py <image1> [image2 ...]")
        sys.exit(1)
    main(sys.argv[1:])
