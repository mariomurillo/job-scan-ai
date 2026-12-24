"""Estimator vs the real reportlab PDF page count (plan 17c). Skips without reportlab."""

import pytest
from page_helpers import corpus_texts, layout_of, pdf_pages, sized_resume

from app.parsing import parse_resume
from app.rewrite.export.metrics import SPECS, estimate_pages

pytest.importorskip("reportlab")
from app.rewrite.export.pdf import to_pdf  # noqa: E402

LONG = [sized_resume(40 + n, e, b, long_lines=True) for n, (e, b) in enumerate([(9, 10), (12, 12)])]
SHORT = [sized_resume(50, 1, 1), sized_resume(51, 1, 2)]
TEXTS = [*corpus_texts(), *LONG, *SHORT]
CASES = [(t, s, d) for t in TEXTS for s in ("A4", "LETTER") for d in ("normal", "compact")]


def _measure() -> list[tuple[int, int, int]]:
    out = []
    for text, size, density in CASES:
        blocks = layout_of(text)
        real = pdf_pages(to_pdf(blocks, size, density))
        est = estimate_pages(blocks, SPECS[("pdf", density)], size).pages
        out.append((real, est, len(text.split())))
    return out


def test_estimate_is_conservative_close_and_mostly_exact() -> None:
    res = _measure()
    assert {r for r, _, _ in res} >= {1, 2, 3}
    assert all(est >= real for real, est, _ in res), "estimate below the real page count"
    assert all(est - real <= 1 for real, est, _ in res)
    exact = sum(est == real for real, est, _ in res) / len(res)
    assert exact >= 0.90, f"exact on only {exact:.0%}"
    assert min(w for _, _, w in res) <= 200 and max(w for _, _, w in res) >= 1500


def test_compact_density_really_changes_the_pdf() -> None:
    blocks = layout_of(sized_resume(1, 6, 7))
    assert len(to_pdf(blocks, "A4", "compact")) != len(to_pdf(blocks, "A4", "normal"))
    assert pdf_pages(to_pdf(blocks, "A4", "compact")) <= pdf_pages(to_pdf(blocks, "A4", "normal"))


def _scan_vs_estimate(text: str) -> tuple[int | None, int]:
    from export_helpers import export_bytes

    scan = parse_resume(export_bytes("docx", "A4", text), "x.docx", None).page_count
    return scan, estimate_pages(layout_of(text), SPECS[("docx", "normal")]).pages


def test_child_scan_page_count_not_above_estimate_docx() -> None:
    for text in TEXTS:
        scan, est = _scan_vs_estimate(text)
        assert scan is not None and scan <= est, (scan, est)


@pytest.mark.xfail(
    reason="Known gap (plan 17c decision, parser untouched): the scan reads docProps/app.xml "
    "Pages, which the python-docx template fixes at 1, so a re-scan of the generated DOCX "
    "always reports 1 page and never reflects the layout estimate.",
    strict=True,
)
def test_child_scan_page_count_matches_estimate_docx() -> None:
    for text in TEXTS:
        scan, est = _scan_vs_estimate(text)
        assert scan == est, (scan, est)
