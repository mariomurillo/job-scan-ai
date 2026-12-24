"""Plan 17f verifier: density never goes below the hard floors; normal export is stable."""

import pytest
from export_helpers import verified

from app.rewrite.export import export_draft
from app.rewrite.export.metrics import MIN_BODY_PT, MIN_MARGIN_MM, LayoutSpec, get_spec


@pytest.mark.parametrize("fmt", ["docx", "pdf"])
@pytest.mark.parametrize("density", ["normal", "compact"])
def test_specs_respect_the_floors(fmt: str, density: str) -> None:
    s = get_spec(fmt, density)  # type: ignore[arg-type]
    assert s.body_pt >= MIN_BODY_PT and s.margin_mm >= MIN_MARGIN_MM


@pytest.mark.parametrize("pt,mm", [(9.9, 20), (11, 12.6), (6, 5), (0, 0), (-1, 15)])
def test_a_spec_below_the_floor_cannot_be_built(pt: float, mm: float) -> None:
    with pytest.raises(ValueError):
        LayoutSpec(density="compact", margin_mm=mm, body_pt=pt)


@pytest.mark.parametrize("fmt", ["docx", "pdf", "txt", "md"])
def test_normal_density_is_the_default_and_byte_stable(fmt: str) -> None:
    draft, model = verified()
    a = export_draft(draft, model, fmt, "x").data  # type: ignore[arg-type]
    b = export_draft(draft, model, fmt, "x", "A4", "normal").data  # type: ignore[arg-type]
    assert a == b
    assert a == export_draft(draft, model, fmt, "x").data  # type: ignore[arg-type]


def test_unknown_density_string_falls_back_to_normal() -> None:
    draft, model = verified()
    for fmt in ("docx", "pdf"):
        a = export_draft(draft, model, fmt, "x", "A4", "ultra").data  # type: ignore[arg-type]
        assert a == export_draft(draft, model, fmt, "x", "A4", "normal").data  # type: ignore[arg-type]
