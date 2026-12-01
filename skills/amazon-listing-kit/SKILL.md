---
name: amazon-listing-kit
description: Check and repair marketplace-compliant product photos and render a full listing image set (no generative-model API key). Use when a seller needs an Amazon, Shopify, Etsy, or eBay main-image compliance check; recovery from a suppressed or rejected Amazon main image (RGB 255, 85% fill, 2000×2000, no text or badges); a product cutout; or a programmatic 9-slot listing set (infographic, dimensions, detail, angle, in-box, comparison).
license: MIT
---

# Amazon Listing Kit

Pair this skill with the `amazon-listing-kit` MCP server. Call tools as `amazon-listing-kit:<tool_name>`.

Base tools (`check_main_image`, `fix_main_image`) need only Pillow. `inspect_and_cutout` and `render_listing_set` need the `[studio]` extra. If a studio tool raises `ImportError`, stop and tell the user to install `amazon-listing-kit[studio]` — do not improvise a substitute renderer.

Before writing typography copy or choosing a slot plan, read [references/amazon-slot-playbook.md](references/amazon-slot-playbook.md).

## Intake & fact extraction

Do this **before** `render_listing_set`. The renderer never invents copy: typography slots with missing facts are skipped (`rules.py` gates below), not filled with guesses.

1. Collect a brief — a seller message, a spec sheet, a PDP URL, or a packing list. If a fact is not written down, ask. Do not scrape Amazon or invent numbers.
2. Extract a structured `facts` object. Every selling point should carry a **concrete number, material, or testable claim**. Dimensions must include units. In-box items must be things the buyer actually receives.
3. Flag missing high-impact facts and tell the seller which slots will be skipped until they arrive. Then render what you can.

```json
{
  "title": "Sunrise Mug",
  "headline": "A morning mug that smiles back",
  "language": "en-US",
  "sellingPoints": [
    {"title": "Hand-glazed ceramic", "detail": "Unique glaze on every mug", "icon": "sparkles"},
    {"title": "12 oz capacity", "detail": "Comfortable everyday pour", "icon": "coffee"}
  ],
  "dimensions": {"width": 4.7, "height": 3.3, "length": 3.5, "weight": 0.7, "unit": "in", "weightUnit": "lb"},
  "inBox": [
    {"label": "Ceramic mug", "quantity": 1},
    {"label": "Gift box", "quantity": 1}
  ],
  "comparison": {
    "rows": [
      {"feature": "Hand-glazed finish", "ours": true, "others": false},
      {"feature": "Dishwasher safe", "ours": true, "others": true}
    ]
  }
}
```

Set `language` to `zh-CN` or `ja-JP` when typography is Chinese or Japanese (Noto Sans SC is fetched on first use).

### Missing-data gates (`rules.py`)

Slots are skipped, not failed, when copy is thin. Ask for the missing input before promising a full set.

| Gate | Slot | Required before render |
|---|---|---|
| `MISSING_SELLING_POINTS` | PT01 infographic | ≥ 2 `sellingPoints` with a `title` |
| `MISSING_DIMENSIONS` | PT03 dimensions | `dimensions.width` **and** `dimensions.height` (units too) |
| `MISSING_IN_BOX` | PT07 in-box | ≥ 2 `inBox` items with a `label` |
| `MISSING_COMPARISON` | PT08 comparison | ≥ 2 `comparison.rows` with a `feature` |
| `MISSING_SCENE` | PT02, PT06 lifestyle | Always skipped — this kit has no generative model |
| `NO_SOURCE` | all | A usable photo or RGBA cutout |

Do not invent selling points, measurements, box contents, or competitor claims the seller did not provide. If a claim is marketing fluff with no number or material, drop it or ask for proof.

## Marketplace compliance matrix

Pixel tools enforce Amazon's measurable main-image rules and then note that other platforms are more relaxed. Still compose to the platform you are shipping to (`platform` on `check_main_image` / `render_listing_set`).

| | Amazon MAIN | Shopify | Etsy | eBay |
|---|---|---|---|---|
| Recommended canvas | **2000×2000** | **2048×2048**, consistent framing across the catalogue | **2000 px on the shortest side**; this kit uses 2000×2500 | **1600×1600** (longest side) |
| Hard floor | **1000 px** longest side (zoom) | — | — | **500 px** longest side |
| Background | Pure white **RGB 255, 255, 255** | Any, keep it consistent | Context is welcome; white not required | Plain light preferred, not required |
| Product fill | ≥ **85%** of the frame (fixer targets 0.88) | Keep fill consistent | Compose for the **4:5** search crop — keep the product inside the vertical centre | Not mandated |
| Format / size cap | JPEG, PNG, TIFF, GIF / **10 MB** | JPEG, PNG, WebP, HEIC, GIF / 20 MB | JPEG, PNG, GIF / 20 MB | JPEG, PNG, TIFF, BMP, GIF / **12 MB** |
| File names | `{ASIN}.MAIN.jpg`, `{ASIN}.PT01.jpg` … `PT08` | `{prefix}-{index}.jpg` | `{prefix}-{index}.jpg` | `{prefix}-{index}.jpg` |

Amazon **MAIN** is the suppression magnet: no text, logos, badges, watermarks, inset graphics, lifestyle scenes, or props that are not part of the offer. No mannequin unless the category explicitly allows one. Secondary slots (PT01–PT08) may use typography and comparison charts. eBay: no borders, watermarks, or promotional overlays; used items must show the actual item.

## 5-stage workflow

### 1. Diagnose — `check_main_image`

```
amazon-listing-kit:check_main_image  image_path  platform="amazon"
```

Read `status` (`fail` / `warn` / `pass`) and each of the six checks: `size`, `square`, `format`, `background`, `fill`, `edges`.

Treat these as **measurable** failures the tools can often repair: off-white or grey backdrop, fill under 85%, not square, under 1000 px, over 10 MB, product cropped at the edge.

Treat these as **manual policy risks** the pixels cannot see. Inspect the photo yourself and tell the seller — a “pass” report does not clear them:

- Text, badges, logos, watermarks, or inset charts on MAIN (a frequent suppression cause)
- Props, accessories, or a second product that is not in the offer
- Mannequin / model (unless the category allows it)
- Soft focus, colour cast, or a white product lost on a white table

If the seller said the listing was **suppressed or the main image rejected**, start here. Fix measurable failures first, then clear policy risks by eye before they re-upload.

### 2. Source audit & cutout — `inspect_and_cutout` `[studio]`

Use this when the backdrop is busy, the product is white-on-white, or you are about to render a full set and need a clean RGBA cutout.

```
amazon-listing-kit:inspect_and_cutout  image_path  output_path  model="isnet"
```

- `isnet` — default, faster, general merchandise (~180 MB, Apache-2.0, cached on first use).
- `birefnet` — finer edges: jewelry, lace, glass, hair, mesh, frayed fabric (~220 MB, MIT).
- `fused` — both, when a single engine leaves holes.

Read `warnings` **before** rendering. Do not spend a listing set on a bad source:

| Warning | What to do |
|---|---|
| `LOW_RESOLUTION` | Ask for a larger original. Do not upscale a soft phone photo to 2000 px and call it done. |
| `BLURRY` | Request a sharper frame. Detail (PT04) will fail or look soft (`DETAIL_TOO_SMALL`). |
| `PRODUCT_CUT_OFF` | Re-shoot with margin. The fixer cannot invent missing parts. |
| `PRODUCT_TOO_SMALL` | Tighter photo, or rely on the fixer / renderer to reframe a clean cutout. |
| `NO_PRODUCT_FOUND` / `COMPLEX_EDGES` | Switch engine, or have the seller supply a manual PNG cutout. |

The first run downloads the ONNX model into `~/.cache/amazon-listing-kit/models/`. Already have a transparent PNG? Skip this tool and pass that file to `render_listing_set`.

### 3. Main-image auto-repair — `fix_main_image`

For a product on a **light or off-white** desk, the fixer is enough (no studio extra). For a busy scene, cut out first (stage 2), then fix or render MAIN from the cutout.

```
amazon-listing-kit:fix_main_image  image_path  output_path  size=2000  target_fill=0.88
```

It writes a square RGB-255 JPEG (default 2000×2000) and returns a fresh report. **Always** call `check_main_image` on the written file before handing it over — do not deliver on the fixer report alone if you have any doubt, and never deliver a MAIN that still `fail`s `background` or `fill`.

A leftover `warn` on background usually means JPEG near-white (254) rather than 255; mention it, but `fail` must be fixed. Then look at the file: if text or props are still in the frame, the fixer cannot legally save the MAIN — the seller must provide a cleaner photo.

### 4. Full 9-slot listing set — `render_listing_set` `[studio]`

```
amazon-listing-kit:render_listing_set
  cutout_path  output_dir  product_name
  prefix="B0EXAMPLE"  platform="amazon"  facts=...
```

Default Amazon architecture (buyer objection → slot). Lifestyle is skipped; missing facts skip their slot. Names: `{prefix}.{code}.jpg`.

| Slot | Kind | Buyer objection it answers | This kit |
|---|---|---|---|
| `MAIN` | White background hero | “What exactly am I buying?” | Rendered |
| `PT01` | Infographic | “Why this one?” — 2–5 concrete benefits | Rendered if ≥ 2 points |
| `PT02` | Lifestyle | “How does it look in use?” | **Skipped** (needs a generative model) |
| `PT03` | Dimensions | “Will it fit?” | Rendered if width + height exist |
| `PT04` | Detail / craft | “What is the finish / stitch / texture?” | Rendered (needs a sharp source) |
| `PT05` | Angle | “What does the other side look like?” | Rendered (same cutout if no extra angle) |
| `PT06` | Lifestyle | “Where would I use it?” | **Skipped** |
| `PT07` | In the box | “What arrives?” | Rendered if ≥ 2 labelled items |
| `PT08` | Comparison | “Why not the cheaper one?” | Rendered if ≥ 2 honest rows |

Copy must stay short or typography ellipsizes and the slide looks cheap. Hard limits: headline ≤ 2 lines (~40 characters); each selling-point title ≤ 2 lines, detail ≤ 3; at most 5 points, 8 in-box items, 6 comparison rows. Full examples and tone rules are in the [slot playbook](references/amazon-slot-playbook.md).

Pass `slots` only when you need to override the default plan (kind names like `MAIN_WHITE`, `INFOGRAPHIC`, or codes like `MAIN`, `PT01`). Set `platform` to `shopify`, `etsy`, or `ebay` to change canvas and file names.

### 5. Pre-upload QA gate

Do not tell the seller to upload until this list is clear:

- [ ] `check_main_image` on `{prefix}.MAIN.jpg` is `pass` (or `warn` only on near-white JPEG), never `fail`
- [ ] MAIN has no text, badges, logos, props, or mannequin (eye check)
- [ ] Product is sharp, true to colour, and not cut off
- [ ] Filenames match the platform (`B0EXAMPLE.MAIN.jpg` … `PT08.jpg` on Amazon)
- [ ] Every typography slide uses only seller-provided facts; skipped slots are listed, not silently dropped
- [ ] Dimensions use the seller's units; in-box matches the packing list
- [ ] Etsy: product sits in the 4:5 safe zone. eBay: no watermark or border. Shopify: framing matches the rest of the catalogue
- [ ] Files are under the platform size cap
- [ ] PT02 / PT06 are either omitted or supplied by the seller as real photos — this kit will not invent a lifestyle scene

## Troubleshooting

| Problem | What to do |
|---|---|
| `ImportError` / “install `amazon-listing-kit[studio]`” | Checker and fixer still work. For cutout and listing-set tools, install the extra (see the README). Do not fake typography slides in a generic image editor unless the seller asks. |
| Cutout leaves a halo or chewed edge | Retry with `birefnet` (or `fused`). Soft halos on a white MAIN are often JPEG fringe — re-check after `fix_main_image`. If the edge is still wrong, ask for a manual PNG cutout and pass it to `render_listing_set`. |
| Text overflows or is ellipsized | Shorten the copy (playbook limits). Do not cram a paragraph onto PT01. |
| White product on a white table | The fixer flood-fill may swallow the product. Cut out with `birefnet`, then render / fix from the RGBA file. |
| `DETAIL_TOO_SMALL` | The source is too small to zoom. Ask for a close-up; skip PT04 rather than delivering a soft crop. |
| Busy kitchen / outdoor backdrop | Skip `fix_main_image` as the first move; cut out first. |
| First cutout is slow | The ONNX model is downloading (~180–220 MB) into the user cache. Subsequent runs are local. |

Keep lifestyle, A+ modules, and model-generated scenes out of MAIN. Never invent materials, sizes, or box contents.
