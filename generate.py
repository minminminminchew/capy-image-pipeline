#!/usr/bin/env python3
"""
Batch image generation via AI Gateway (OpenRouter-compatible).

Usage:
    python3 generate.py scenes.json          # generate from JSON scene file
    python3 generate.py --demo               # generate 3 demo images

Required env vars:
    AI_GATEWAY_BASE_URL   e.g. https://ai-gateway.happycapy.ai
    AI_GATEWAY_API_KEY

Optional env vars:
    AI_GATEWAY_MODEL      default: byteplus/seedream-4-5
    GEN_OUT_DIR           where to save PNGs  (default: ./raw)
    GEN_CONCURRENCY       parallel workers    (default: 3)

Scene JSON format (array of objects):
    [
      {"name": "my-scene-1", "prompt": "a capybara on a mountain..."},
      {"name": "my-scene-2", "prompt": "..."}
    ]
"""

import argparse
import base64
import json
import os
import threading
import time
import urllib.request
import urllib.error
from pathlib import Path


DEFAULT_MODEL = "byteplus/seedream-4-5"

DEMO_SCENES = [
    {
        "name": "demo-tropical-river",
        "prompt": (
            "capybara resting on mossy riverbank rocks, four legs on ground, "
            "tropical river with crystal clear teal water, lush ferns and giant tropical leaves, "
            "colorful wildflowers in coral and orange, misty waterfall in background, "
            "flat color illustration, thin precise line art, adult indie illustration style, "
            "Korean contemporary graphic art, vivid tropical colors teal green coral red, "
            "flat color fields no gradients, wide 16:9 landscape, no text no watermark"
        ),
    },
    {
        "name": "demo-aurora-night",
        "prompt": (
            "vast arctic tundra under northern lights, deep blue violet sky, "
            "neon green aurora borealis ribbons, frozen lake reflecting lights, "
            "silhouetted pine forest, flat color illustration, thin precise line art, "
            "Korean indie illustration style, deep cobalt electric green, "
            "flat color fields no gradients, wide 16:9 landscape, no text no watermark"
        ),
    },
    {
        "name": "demo-desert-oasis",
        "prompt": (
            "vibrant desert oasis at dusk, lantern-lit stone buildings, "
            "colorful market stalls and palm trees, crescent moon and stars above, "
            "flat color illustration, thin precise line art, adult indie illustration style, "
            "Korean contemporary graphic art, deep indigo warm gold saffron crimson, "
            "flat color fields no gradients, wide 16:9 landscape, no text no watermark"
        ),
    },
]


def _get_api_config() -> tuple[str, str, str]:
    """Read API config at call time (not module load) so key rotation is handled."""
    base_url = os.environ.get("AI_GATEWAY_BASE_URL", "").rstrip("/")
    if not base_url:
        raise RuntimeError("AI_GATEWAY_BASE_URL env var is required")
    api_key = os.environ.get("AI_GATEWAY_API_KEY", "")
    if not api_key:
        raise RuntimeError("AI_GATEWAY_API_KEY env var is required")
    model = os.environ.get("AI_GATEWAY_MODEL", DEFAULT_MODEL)
    return base_url, api_key, model


def generate_one(name: str, prompt: str, out_dir: Path) -> tuple[bool, str]:
    """Generate a single image. Returns (success, path_or_error)."""
    out_path = out_dir / f"{name}.png"
    if out_path.exists():
        return True, str(out_path)

    try:
        base_url, api_key, model = _get_api_config()
        url = f"{base_url}/api/v1/images/generations"
        payload = json.dumps({
            "model": model,
            "prompt": prompt,
            "response_format": "b64_json",
            "n": 1,
        }).encode()
        req = urllib.request.Request(
            url,
            data=payload,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
        )
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.loads(resp.read())
        img_bytes = base64.b64decode(data["data"][0]["b64_json"])
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(img_bytes)
        return True, str(out_path)
    except Exception as e:
        return False, str(e)


def generate_batch(scenes: list[dict], out_dir: Path, concurrency: int = 3) -> dict:
    """Generate multiple images with limited concurrency. Returns summary dict."""
    results = []
    lock = threading.Lock()
    sem = threading.Semaphore(concurrency)

    def worker(scene):
        name = scene["name"]
        prompt = scene["prompt"]
        with sem:
            ok, info = generate_one(name, prompt, out_dir)
            time.sleep(0.5)
        with lock:
            results.append({"name": name, "ok": ok, "info": info})
            status = "OK" if ok else "FAIL"
            print(f"  [{status}] {name}" + ("" if ok else f": {info[:100]}"))

    threads = [threading.Thread(target=worker, args=(s,)) for s in scenes]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    ok_count = sum(1 for r in results if r["ok"])
    fail = [r for r in results if not r["ok"]]
    print(f"\nDone: {ok_count} OK, {len(fail)} failed")
    for r in fail:
        print(f"  FAIL: {r['name']} — {r['info']}")
    return {"ok": ok_count, "failed": len(fail), "results": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("scenes_file", nargs="?", help="JSON file with scene definitions")
    parser.add_argument("--demo", action="store_true", help="Run 3 demo scenes")
    parser.add_argument("--out", default=os.environ.get("GEN_OUT_DIR", "raw"),
                        help="Output directory for PNG files (default: raw)")
    parser.add_argument("--concurrency", type=int,
                        default=int(os.environ.get("GEN_CONCURRENCY", "3")),
                        help="Max parallel requests (default: 3)")
    args = parser.parse_args()

    if args.demo:
        scenes = DEMO_SCENES
    elif args.scenes_file:
        with open(args.scenes_file, encoding="utf-8") as f:
            scenes = json.load(f)
    else:
        parser.print_help()
        return

    out_dir = Path(args.out)
    print(f"Generating {len(scenes)} image(s) → {out_dir}/")
    generate_batch(scenes, out_dir, args.concurrency)


if __name__ == "__main__":
    main()
