"""Pre-render fact checks: skip a slot (don't fail the whole set) when copy is missing.

Source: commerce-backup/backend/app/listing/rules.py
"""

from amazon_listing_kit.studio.enums import SlotKind

NO_SOURCE = "NO_SOURCE"
MISSING_SELLING_POINTS = "MISSING_SELLING_POINTS"
MISSING_DIMENSIONS = "MISSING_DIMENSIONS"
MISSING_IN_BOX = "MISSING_IN_BOX"
MISSING_COMPARISON = "MISSING_COMPARISON"
MISSING_SCENE = "MISSING_SCENE"


def slot_missing(kind: str, config: dict, facts: dict, source_count: int) -> list[str]:
    if source_count < 1:
        return [NO_SOURCE]
    if kind == SlotKind.INFOGRAPHIC:
        points = config.get("points") or facts.get("sellingPoints") or []
        if len([item for item in points if isinstance(item, dict) and item.get("title")]) < 2:
            return [MISSING_SELLING_POINTS]
    elif kind == SlotKind.DIMENSION:
        dims = {**(facts.get("dimensions") or {}), **(config.get("dimensions") or {})}
        if not dims.get("width") or not dims.get("height"):
            return [MISSING_DIMENSIONS]
    elif kind == SlotKind.COMPARISON:
        rows = (config.get("comparison") or {}).get("rows") or (facts.get("comparison") or {}).get("rows") or []
        if len([row for row in rows if isinstance(row, dict) and row.get("feature")]) < 2:
            return [MISSING_COMPARISON]
    elif kind == SlotKind.IN_BOX:
        items = config.get("items") or facts.get("inBox") or []
        labelled = [item for item in items if isinstance(item, dict) and item.get("label")]
        if len(labelled) < 2:
            return [MISSING_IN_BOX]
    elif kind == SlotKind.LIFESTYLE:
        return [MISSING_SCENE]
    return []
