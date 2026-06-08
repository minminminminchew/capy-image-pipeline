# capy-image-pipeline

Batch image generation + local gallery + AWS S3 upload pipeline.  
Generates flat-color Korean indie illustrations via Happycapy AI Gateway, stages them as WebP, and uploads to S3/CDN.

## Quick start

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Set env vars (copy .env.example → .env and fill in)
export AI_GATEWAY_BASE_URL=https://ai-gateway.happycapy.ai
export AI_GATEWAY_API_KEY=your_key
export AWS_ACCESS_KEY_ID=your_key
export AWS_SECRET_ACCESS_KEY=your_secret

# 3. Generate images (demo mode)
python3 generate.py --demo

# 4. Stage as WebP + log to CSV
python3 stage_webp.py raw/*.png

# 5. Start gallery (browse + upload to S3)
python3 server.py
# Open http://localhost:8899
```

## Scripts

| Script | What it does |
|---|---|
| `generate.py` | Batch image generation via AI Gateway. Reads a JSON scene list, runs up to N requests in parallel, saves PNGs to `raw/` |
| `stage_webp.py` | Converts PNG → WebP (quality 90), copies to `staged/`, appends a row to `capy-uploads.csv` with status `待上传` |
| `server.py` | Local web server on port 8899. Serves the gallery UI, handles hide/show, uploads selected images to S3 |
| `upload_webp.py` | CLI shortcut: convert + upload directly to S3 in one step, skips the gallery |

## generate.py — scene file format

Create a JSON array of `{name, prompt}` objects:

```json
[
  {
    "name": "scene-01-bamboo",
    "prompt": "bamboo forest in rain, flat color illustration, Korean indie style, no text"
  },
  {
    "name": "scene-02-volcano",
    "prompt": "volcano at night with lava rivers, flat color illustration, Korean indie style, no text"
  }
]
```

Then run:

```bash
python3 generate.py my-scenes.json --out raw --concurrency 3
```

## Prompt style guide

All prompts that produced good results share this base style suffix:

```
flat color illustration, thin precise line art, hatching texture on surfaces,
adult indie illustration style, Korean contemporary graphic art,
rich saturated color palette, vivid deep jewel tones,
flat color fields no gradients, wide 16:9 landscape composition,
no text no watermark
```

**Color palettes by mood:**

| Scene type | Colors |
|---|---|
| Tropical | deep green + coral red + teal |
| Night / aurora | deep blue + neon green + indigo |
| Desert / dusk | burnt orange + deep purple + gold |
| Underwater | teal + sapphire + coral crimson |
| Spring / floral | chartreuse + hot pink + violet + deep blue |
| Mushroom / bioluminescent | indigo + electric blue + teal |

**Capybara rules (when included):**
- Always on all fours (`four legs on ground`) — never standing/humanized
- Tools go in mouth or on head; accessories rest on body naturally
- Never "holding with hands" or "standing on hind legs"

## Environment variables

| Variable | Required | Default | Description |
|---|---|---|---|
| `AI_GATEWAY_BASE_URL` | Yes | — | AI Gateway base URL |
| `AI_GATEWAY_API_KEY` | Yes | — | API key |
| `AI_GATEWAY_MODEL` | No | `byteplus/seedream-4-5` | Model to use |
| `AWS_ACCESS_KEY_ID` | For upload | — | AWS key |
| `AWS_SECRET_ACCESS_KEY` | For upload | — | AWS secret |
| `AWS_REGION` | No | `us-east-1` | S3 region |
| `S3_BUCKET` | No | `happycapy-storage` | Target bucket |
| `S3_PREFIX` | No | `blog/` | Key prefix in bucket |
| `GEN_OUT_DIR` | No | `raw` | PNG output directory |
| `GEN_CONCURRENCY` | No | `3` | Parallel generation workers |

## File layout

```
capy-image-pipeline/
├── generate.py          # batch generation
├── stage_webp.py        # PNG → WebP staging
├── server.py            # gallery web server
├── upload_webp.py       # direct CLI upload
├── capy-gallery.html    # gallery frontend
├── requirements.txt
├── .env.example
└── .gitignore

# created at runtime (gitignored):
├── raw/                 # generated PNGs
├── staged/              # converted WebP files
├── capy-uploads.csv     # upload log
└── capy-hidden.json     # hidden/deleted image list
```

## Workflow diagram

```
Agent writes scenes.json
        ↓
generate.py  →  raw/*.png
        ↓
stage_webp.py  →  staged/*.webp  +  capy-uploads.csv
        ↓
server.py (localhost:8899)
  - browse gallery
  - hide/delete images
  - select + upload to S3
        ↓
S3: happycapy-storage/blog/*.webp
CDN: storage.res-capy.com/blog/*.webp
```
