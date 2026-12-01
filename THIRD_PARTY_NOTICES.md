# Third-party notices

This package redistributes or downloads the following third-party works.
It does not include application secrets, billing, authentication, or
marketplace-scraping code.

## Inter (bundled)

`src/amazon_listing_kit/fonts/Inter.ttf` is the official Inter Variable font
from [rsms/inter](https://github.com/rsms/inter) v4.1.

SIL Open Font License 1.1. Copyright 2020 The Inter Project Authors
(https://github.com/rsms/inter). The full license is in
`src/amazon_listing_kit/fonts/OFL-Inter.txt`.

## Noto Sans SC (downloaded on first CJK use, not bundled)

When a listing image contains Chinese or Japanese text, the kit downloads
Noto Sans SC (variable, subset) from the official
[notofonts/noto-cjk](https://github.com/notofonts/noto-cjk) repository into
the user cache (`~/.cache/amazon-listing-kit/fonts/`).

SIL Open Font License 1.1. Copyright 2014–2021 Adobe
(http://www.adobe.com/), with Reserved Font Name 'Source'.

## Lucide icons (optional)

The kit ships `fonts/icons.json` (code points for a Lucide icon font) and
falls back to Unicode glyphs if `lucide.ttf` is not present. You may drop an
official Lucide font file into `amazon_listing_kit/fonts/lucide.ttf`.

ISC License. Copyright (c) for portions of Lucide are held by Cole Bemis
2013–2022 as part of Feather (MIT). All other copyright (c) for Lucide are
held by Lucide Contributors 2022.

## Cutout models (downloaded on first use, not bundled)

`inspect_and_cutout` downloads one or both of these commercially usable
ONNX models from the [rembg v0.0.0 release](https://github.com/danielgatis/rembg/releases/tag/v0.0.0)
into `~/.cache/amazon-listing-kit/models/`:

- ISNet general-use (`isnet-general-use.onnx`) — Apache License 2.0
  (DIS / IS-Net).
- BiRefNet general lite (`BiRefNet-general-bb_swin_v1_tiny-epoch_232.onnx`) —
  MIT License.

BRIA RMBG is not used.

## Algorithm sources

The main-image checks are a Python port of Eluvana’s browser tool
(`commerce-front/apps/web-site/src/scripts/main-image-check.ts`).
The near-white background refiner, listing layouts, typography, inspection
and local cutout follow the corresponding modules in
`commerce-backup/backend/app/assets/white_background.py` and
`commerce-backup/backend/app/listing/`. Those application modules were
written by the same author and are extracted here under the MIT license
of this repository. Marketplace size figures in the Skill follow the
public Seller Central / Shopify / Etsy / eBay guidance summarized in
`commerce-front/apps/web-site/src/content/use-cases.ts`.
