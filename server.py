#!/usr/bin/env python3
"""
Local gallery server for Capy uploads.
Serves the HTML gallery, staged images, and handles S3 uploads.

Usage:
    export AWS_ACCESS_KEY_ID=...
    export AWS_SECRET_ACCESS_KEY=...
    python3 server.py [port]      # default port: 8899
"""

import csv
import json
import mimetypes
import os
import sys
import tempfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlparse

import boto3
from PIL import Image

BASE_DIR    = Path(__file__).parent
STAGE_DIR   = BASE_DIR / "staged"
CSV_PATH    = BASE_DIR / "capy-uploads.csv"
HIDDEN_PATH = BASE_DIR / "capy-hidden.json"
CSV_HEADERS = ["filename", "url", "upload_date", "size_kb", "status"]

BUCKET     = os.environ.get("S3_BUCKET", "happycapy-storage")
S3_PREFIX  = os.environ.get("S3_PREFIX", "blog/")
CDN_DOMAIN = "storage.res-capy.com"
REGION     = os.environ.get("AWS_REGION", "us-east-1")


# ── CSV helpers ───────────────────────────────────────────────────────────────

def read_csv() -> list[dict]:
    if not CSV_PATH.exists():
        return []
    with open(CSV_PATH, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_csv(rows: list[dict]):
    with open(CSV_PATH, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_HEADERS)
        writer.writeheader()
        writer.writerows(rows)


def update_row(filename: str, **kwargs):
    rows = read_csv()
    for row in rows:
        if row["filename"] == filename:
            row.update(kwargs)
    write_csv(rows)


# ── Hidden list helpers ───────────────────────────────────────────────────────

def read_hidden() -> list:
    if not HIDDEN_PATH.exists():
        return []
    try:
        return json.loads(HIDDEN_PATH.read_text(encoding="utf-8"))
    except Exception:
        return []


def write_hidden(items: list):
    HIDDEN_PATH.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


# ── S3 upload ─────────────────────────────────────────────────────────────────

def upload_file(filename: str) -> dict:
    access_key = os.environ.get("AWS_ACCESS_KEY_ID")
    secret_key  = os.environ.get("AWS_SECRET_ACCESS_KEY")
    if not access_key or not secret_key:
        return {"ok": False, "error": "AWS credentials not set. Set AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY."}

    staged_path = STAGE_DIR / filename
    if not staged_path.exists():
        return {"ok": False, "error": f"Staged file not found: {filename}"}

    try:
        s3 = boto3.client("s3", region_name=REGION,
                          aws_access_key_id=access_key,
                          aws_secret_access_key=secret_key)
        s3_key = S3_PREFIX + filename
        s3.upload_file(str(staged_path), BUCKET, s3_key,
                       ExtraArgs={"ContentType": "image/webp"})
        url = f"https://{CDN_DOMAIN}/{s3_key}"
        update_row(filename, url=url, status="未使用")
        return {"ok": True, "url": url, "filename": filename}
    except Exception as e:
        return {"ok": False, "error": str(e), "filename": filename}


# ── Request handler ───────────────────────────────────────────────────────────

class Handler(BaseHTTPRequestHandler):

    def log_message(self, fmt, *args):
        print(f"  {self.address_string()} {fmt % args}")

    def send_json(self, code: int, data):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def send_file(self, path: Path):
        mime, _ = mimetypes.guess_type(str(path))
        mime = mime or "application/octet-stream"
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PATCH, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        path = urlparse(self.path).path

        if path in ("/", "/index.html"):
            self.send_file(BASE_DIR / "capy-gallery.html")

        elif path == "/capy-uploads.csv":
            if CSV_PATH.exists():
                self.send_file(CSV_PATH)
            else:
                self.send_json(200, [])

        elif path.startswith("/staged/"):
            filename = path[len("/staged/"):]
            file_path = STAGE_DIR / filename
            if file_path.exists():
                self.send_file(file_path)
            else:
                self.send_json(404, {"error": "Not found"})

        elif path == "/api/rows":
            self.send_json(200, read_csv())

        elif path == "/api/hidden":
            self.send_json(200, read_hidden())

        else:
            self.send_json(404, {"error": "Not found"})

    def do_POST(self):
        path = urlparse(self.path).path

        if path == "/api/upload":
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length))
            filenames = body.get("filenames", [])
            results = [upload_file(fn) for fn in filenames]
            ok = [r for r in results if r["ok"]]
            self.send_json(200, {"uploaded": ok, "results": results})

        elif path == "/api/hide":
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length))
            filename = body.get("filename")
            hide = body.get("hidden", True)
            if not filename:
                self.send_json(400, {"error": "filename required"})
                return
            current = read_hidden()
            if hide and filename not in current:
                current.append(filename)
            elif not hide and filename in current:
                current.remove(filename)
            write_hidden(current)
            self.send_json(200, {"ok": True, "hidden": current})

        else:
            self.send_json(404, {"error": "Not found"})

    def do_PATCH(self):
        path = urlparse(self.path).path

        if path == "/api/status":
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length))
            filename = body.get("filename")
            status   = body.get("status")
            if filename and status:
                update_row(filename, status=status)
                self.send_json(200, {"ok": True})
            else:
                self.send_json(400, {"error": "filename and status required"})
        else:
            self.send_json(404, {"error": "Not found"})


# ── Main ──────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8899
    server = HTTPServer(("0.0.0.0", port), Handler)
    print(f"Capy Gallery running at http://localhost:{port}")
    print("Stop with Ctrl+C")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
