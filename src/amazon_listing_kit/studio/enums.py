from enum import StrEnum


class SlotCode(StrEnum):
    """Amazon-style slot codes: 1 main image + 8 secondary. Export names are ``{prefix}.{code}.jpg``."""

    MAIN = "MAIN"
    PT01 = "PT01"
    PT02 = "PT02"
    PT03 = "PT03"
    PT04 = "PT04"
    PT05 = "PT05"
    PT06 = "PT06"
    PT07 = "PT07"
    PT08 = "PT08"


class SlotKind(StrEnum):
    """What a slot contains. LIFESTYLE needs a generative model and is not exposed by this kit."""

    MAIN_WHITE = "MAIN_WHITE"
    INFOGRAPHIC = "INFOGRAPHIC"
    LIFESTYLE = "LIFESTYLE"
    DIMENSION = "DIMENSION"
    DETAIL = "DETAIL"
    ANGLE = "ANGLE"
    IN_BOX = "IN_BOX"
    COMPARISON = "COMPARISON"


class SourceRole(StrEnum):
    FRONT = "FRONT"
    ANGLE = "ANGLE"
    DETAIL = "DETAIL"
    ACCESSORY = "ACCESSORY"
    PACKAGE = "PACKAGE"


class SourceWarning(StrEnum):
    LOW_RESOLUTION = "LOW_RESOLUTION"
    BLURRY = "BLURRY"
    PRODUCT_CUT_OFF = "PRODUCT_CUT_OFF"
    PRODUCT_TOO_SMALL = "PRODUCT_TOO_SMALL"
    COMPLEX_EDGES = "COMPLEX_EDGES"
    NO_PRODUCT_FOUND = "NO_PRODUCT_FOUND"


#: Default Amazon 9-slot plan (lifestyle slots are skipped — they need a generative model).
DEFAULT_SLOT_PLAN: tuple[tuple[SlotCode, SlotKind], ...] = (
    (SlotCode.MAIN, SlotKind.MAIN_WHITE),
    (SlotCode.PT01, SlotKind.INFOGRAPHIC),
    (SlotCode.PT02, SlotKind.LIFESTYLE),
    (SlotCode.PT03, SlotKind.DIMENSION),
    (SlotCode.PT04, SlotKind.DETAIL),
    (SlotCode.PT05, SlotKind.ANGLE),
    (SlotCode.PT06, SlotKind.LIFESTYLE),
    (SlotCode.PT07, SlotKind.IN_BOX),
    (SlotCode.PT08, SlotKind.COMPARISON),
)

COMPOSITE_KINDS = frozenset(
    {
        SlotKind.MAIN_WHITE,
        SlotKind.INFOGRAPHIC,
        SlotKind.DIMENSION,
        SlotKind.DETAIL,
        SlotKind.ANGLE,
        SlotKind.IN_BOX,
        SlotKind.COMPARISON,
    }
)
