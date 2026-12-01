"""Layout parameters for each listing image kind, plus on-image labels.

Source: commerce-backup/backend/app/listing/layout.py
The camelCase alias helper is inlined so this module has no configuration-package dependency.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from amazon_listing_kit.studio.enums import SlotKind


def to_camel(name: str) -> str:
    parts = name.split("_")
    return parts[0] + "".join(part.title() for part in parts[1:])


class Layout(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel, populate_by_name=True, serialize_by_alias=True, extra="ignore", frozen=True
    )


class MainLayout(Layout):
    fill: float = Field(0.88, ge=0.6, le=0.95, title="Product fill")
    tight_fill: float = Field(0.93, ge=0.6, le=0.98, title="Tight candidate fill")
    shadow: bool = Field(True, title="Contact shadow")
    shadow_strength: float = Field(0.18, ge=0.05, le=0.4, title="Shadow strength")


class AngleLayout(Layout):
    fill: float = Field(0.88, ge=0.6, le=0.95, title="Product fill")


class DetailLayout(Layout):
    inset: bool = Field(True, title="Inset of the full product")
    max_upscale: float = Field(2.0, ge=1.0, le=3.0, title="Maximum upscale")


class InfographicLayout(Layout):
    variant: Literal["AUTO", "SIDE", "TOP"] = Field("AUTO", title="Layout")
    wide_ratio: float = Field(1.35, ge=1.0, le=2.5, title="Wide-product threshold")
    margin: float = Field(0.07, ge=0.03, le=0.12, title="Margin")
    headline_max_lines: int = Field(2, ge=1, le=3, title="Headline max lines")
    headline_size_max: float = Field(0.058, ge=0.03, le=0.08, title="Headline max size")
    headline_size_min: float = Field(0.036, ge=0.02, le=0.06, title="Headline min size")
    max_points: int = Field(5, ge=2, le=6, title="Max selling points")
    show_icons: bool = Field(True, title="Show icons")


class DimensionLayout(Layout):
    default_unit: Literal["in", "cm"] = Field("in", title="Default length unit")
    default_weight_unit: Literal["lb", "oz", "kg", "g"] = Field("lb", title="Default weight unit")
    show_specs: bool = Field(True, title="Show depth and weight bar")


class InBoxLayout(Layout):
    margin: float = Field(0.07, ge=0.03, le=0.12, title="Margin")
    max_items: int = Field(8, ge=2, le=8, title="Max items")


class ComparisonLayout(Layout):
    margin: float = Field(0.07, ge=0.03, le=0.12, title="Margin")
    max_rows: int = Field(6, ge=2, le=6, title="Max comparison rows")
    feature_width: float = Field(0.44, ge=0.3, le=0.6, title="Feature column width")


class LifestyleLayout(Layout):
    product_scale: float = Field(0.52, ge=0.3, le=0.7, title="Product scale")
    placement: Literal["center", "left", "right"] = Field("center", title="Placement")
    baseline: float = Field(0.84, ge=0.6, le=0.92, title="Baseline")


LAYOUTS: dict[str, type[Layout]] = {
    SlotKind.MAIN_WHITE.value: MainLayout,
    SlotKind.ANGLE.value: AngleLayout,
    SlotKind.DETAIL.value: DetailLayout,
    SlotKind.INFOGRAPHIC.value: InfographicLayout,
    SlotKind.DIMENSION.value: DimensionLayout,
    SlotKind.IN_BOX.value: InBoxLayout,
    SlotKind.COMPARISON.value: ComparisonLayout,
    SlotKind.LIFESTYLE.value: LifestyleLayout,
}


def resolve_layout(kind: str, overrides: dict | None = None) -> Layout:
    model = LAYOUTS[kind]
    try:
        return model.model_validate(overrides or {})
    except ValidationError:
        return model()


class Labels(Layout):
    dimension_title: str = Field("Product Dimensions", max_length=40, title="Dimension title")
    depth: str = Field("Depth", max_length=20, title="Depth")
    weight: str = Field("Weight", max_length=20, title="Weight")
    in_box_title: str = Field("What's in the Box", max_length=40, title="In-box title")
    comparison_title: str = Field("Why Choose Us", max_length=40, title="Comparison title")
    ours: str = Field("Ours", max_length=24, title="Ours column")
    others: str = Field("Ordinary", max_length=24, title="Others column")


def resolve_labels(overrides: dict | None = None) -> Labels:
    try:
        return Labels.model_validate(overrides or {})
    except ValidationError:
        return Labels()
