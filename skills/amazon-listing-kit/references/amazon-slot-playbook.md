# Amazon listing-slot playbook

Load this when writing `facts`, choosing a slot plan, or reviewing typography slides. It describes the default 9-slot Amazon plan used by `render_listing_set` (`DEFAULT_SLOT_PLAN` in the kit). Other marketplaces reuse the same kinds on a different canvas and file-name pattern.

The kit sets type programmatically (Inter, or Noto Sans SC for `zh` / `ja`). Long strings are fitted and then **ellipsized**. Write for the box, not for a PDP bullet list.

## Tone and honesty

- One claim per line, preferably with a number, a material, or a testable care instruction.
- Prefer “12 oz / 355 ml”, “18/8 stainless”, “machine wash cold” over “premium quality” or “best in class”.
- Comparison rows must be fair. If you cannot honestly mark `others` as false, drop the row or mark it true for both.
- In-box items are what arrives, not what the product is compatible with.
- Do not add lifestyle fiction (room, model, season, unbundled accessories) — PT02 and PT06 are skipped for this reason.

## Copy budgets (keep typography large)

These match the layout defaults. If you exceed them, the renderer shrinks type and then cuts with an ellipsis.

| Field | Budget | Notes |
|---|---|---|
| `headline` (PT01, and optional override titles) | **1–2 lines, ~40 characters** | Benefit, not the raw product title. No ALL CAPS. |
| Selling-point `title` | **≤ 2 lines, 4–8 words** | A claim the shopper can read at gallery size. |
| Selling-point `detail` | **≤ 3 lines, one fact** | Number, material, or test. Do not repeat the title. |
| Selling points | **2–5** (gate: ≥ 2; layout max 5) | Rank by purchase anxiety, not by how proud the copy is. |
| Dimension values | width **and** height required; length/weight optional | Always include `unit` (`in` or `cm`) and `weightUnit` (`lb`, `oz`, `kg`, `g`) when weight is shown. |
| In-box `label` | **≤ 2 lines**, short noun | “Ceramic mug”, not a sentence. `quantity` > 1 renders as `2 × Label`. Max 8 items; gate is ≥ 2. |
| Comparison `feature` | **≤ 2 lines**, a single attribute | 2–6 rows. Values are booleans (`ours` / `others`), not prose. |
| Detail `caption` (optional) | **≤ 2 lines** | Only if the close-up needs a name (“Brushed lid, no fingerprints”). |

Optional `icon` names on selling points (`sparkles`, `coffee`, `droplet`, `shield-check`, `package`, …) fall back to a Unicode glyph unless a Lucide font is installed. Skip icons that do not add meaning.

## Slot-by-slot

### MAIN — white-background hero (`{prefix}.MAIN.jpg`)

**Job.** Answer “what am I buying?” in a search tile and the gallery’s first frame.

**Layout.** Product on RGB 255, 255, 255, ~88% fill, small contact shadow, margin on every edge. No type, no badges, no props.

**Source.** A front-facing cutout or a photo the fixer can separate. If the offer includes a colour or size variant, MAIN should show the variant in the title.

**QA.** Re-run `check_main_image`. Eye-check for text, logos, mannequins, and extra objects. This is the image Amazon suppresses first.

### PT01 — hero infographic

**Job.** Answer “why this one?” in the first swipe. This is the typography hero.

**Layout.** Auto-chooses a side-by-side or top stack from the product’s aspect ratio. Headline + 2–5 points with optional icons.

**Facts.** `headline` (or `title`) and `sellingPoints[]`.

**Copy pattern.** Headline = outcome (“Stays cold through a long shift”). Points = proof (“24 oz / 710 ml”, “Double-wall stainless”, “Dishwasher-safe lid”). Put the strongest, most specific point first. If you only have one real point, **do not invent a second** — the slot will be skipped until the seller adds one.

### PT02 — lifestyle (skipped)

**Job.** “How does it look in use?”

This kit does not generate scenes. If the seller has a real in-use photo that already respects Amazon’s secondary-image rules (accurate colour, no badge spam, no false accessories), they can upload it themselves as PT02. Do not composite a fake kitchen or model, and do not place lifestyle content on MAIN.

### PT03 — dimensions and scale

**Job.** Answer “will it fit?” — returns, “too small”, “too heavy”.

**Layout.** Product with dimension callouts; a depth/weight bar when those values exist.

**Facts.** `dimensions.width` and `dimensions.height` are mandatory. Add `length` (depth), `weight`, `unit`, `weightUnit`. Use the seller’s unit system; do not silently convert from a guess. If only a single overall length is known, ask for the other axis rather than fabricating it.

**Copy.** Default title is “Product Dimensions”. Keep numbers readable (one decimal is enough for inches).

### PT04 — detail / craft

**Job.** Answer “what is the finish, stitch, texture, or mechanism?”

**Layout.** An auto crop of the highest-energy region on the cutout, with an optional inset of the full product. Needs a sharp, reasonably large source; otherwise the renderer raises `DETAIL_TOO_SMALL` and the slot is skipped.

**When to insist on a new photo.** Jewelry clasps, weave, embroidery, print registration, weld seams, wood grain, lid threads. A 1200 px pack shot will not zoom cleanly.

**Copy.** Usually no type. A short caption is allowed if it names the detail, not a slogan.

### PT05 — other angle

**Job.** Answer “what does the back / side / underside look like?”

**Layout.** Same white-background treatment as MAIN, different pose if you have one. If the seller only supplied a front cutout, the kit reuses it — tell them a second photo (back, 45°, or packaged) will make this slot actually useful, or skip it.

### PT06 — lifestyle (skipped)

Same rule as PT02. A second real lifestyle frame (in use, scale in hand, or context) is valuable, but it must be a photograph the seller already has — not a generated scene.

### PT07 — what’s in the box

**Job.** Answer “what arrives?” and defuse “missing parts” returns.

**Layout.** Grid of items with labels. The kit can reuse one cutout plus labels when only one photo exists; it is honest about typography, but a unique photo per accessory is better. Default title: “What's in the Box”.

**Facts.** ≥ 2 labelled items. Include the main product plus every accessory, spare, cable, or document that ships. Do not list “satisfaction” or marketing inserts as if they were goods. Quantities default to 1.

### PT08 — comparison

**Job.** Answer “why not the cheaper one?” without punching down.

**Layout.** Feature column + Ours + Ordinary (labels overridable via `facts.labels`). Check / cross marks, 2–6 rows. Default title: “Why Choose Us”.

**Facts.** `comparison.rows[]` with `feature`, `ours`, `others` (booleans).

**Copy rules.**

- Compare attributes, not insults (“Hand-glazed finish”, not “Cheap look”).
- Only mark `others: false` when the seller can stand behind it for the advertised alternative class, not a named competitor they have not checked.
- Mix in at least one row that is true for both (e.g. “Dishwasher safe”) so the chart does not read as cartoonish.
- Do not invent certifications (FDA, CE, OEKO-TEX, “military grade”) the seller did not document.

## Suggested `facts` (filled, still compact)

```json
{
  "title": "Sunrise Mug",
  "headline": "A morning mug that smiles back",
  "language": "en-US",
  "sellingPoints": [
    {"title": "Hand-glazed ceramic", "detail": "Unique glaze on every mug", "icon": "sparkles"},
    {"title": "12 oz capacity", "detail": "Comfortable everyday pour", "icon": "coffee"},
    {"title": "Dishwasher safe", "detail": "Everyday cleanup, no fuss", "icon": "droplet"}
  ],
  "dimensions": {
    "width": 4.7, "height": 3.3, "length": 3.5,
    "weight": 0.7, "unit": "in", "weightUnit": "lb"
  },
  "inBox": [
    {"label": "Ceramic mug", "quantity": 1},
    {"label": "Gift box", "quantity": 1}
  ],
  "comparison": {
    "rows": [
      {"feature": "Hand-glazed finish", "ours": true, "others": false},
      {"feature": "Dishwasher safe", "ours": true, "others": true},
      {"feature": "Gift-ready box", "ours": true, "others": false}
    ]
  }
}
```

## Platform file names

- Amazon: `{prefix}.MAIN.jpg`, `{prefix}.PT01.jpg`, … `{prefix}.PT08.jpg` (`prefix` is usually the ASIN).
- Shopify, Etsy, eBay: `{prefix}-01.jpg`, `{prefix}-02.jpg`, … on that platform’s canvas (2048², 2000×2500, 1600²).

If you remap kinds with the `slots` argument, keep MAIN as the typography-free hero and do not promote an infographic or comparison to the main image on Amazon.
