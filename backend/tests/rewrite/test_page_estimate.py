"""Page estimator unit and property tests (plan 17c). Pure: no reportlab needed."""

import hashlib
import io
import re
import zipfile

import pytest
from export_helpers import export_bytes
from hypothesis import given, settings
from hypothesis import strategies as st
from page_helpers import corpus_texts, layout_of, sized_resume
from synth_resumes import synth_resume

from app.rewrite.export.layout import Block
from app.rewrite.export.metrics import (
    PT_PER_MM,
    SPECS,
    LayoutSpec,
    estimate_pages,
    get_spec,
    text_width,
)

NORMAL = SPECS[("pdf", "normal")]
COMPACT = SPECS[("pdf", "compact")]


def test_empty_layout_is_one_page() -> None:
    e = estimate_pages([], NORMAL)
    assert (e.pages, e.lines, e.fill_last) == (1, 0, 0.0)


def test_text_width_known_values_and_fallback() -> None:
    assert text_width("M", False, 10) == pytest.approx(8.33)
    assert text_width("M", True, 10) == pytest.approx(8.33)
    assert text_width("é", False, 10) == text_width("M", False, 10)
    assert text_width("a", True, 10) > text_width("a", False, 10) * 0.99


def test_line_exactly_at_width_stays_on_one_line() -> None:
    spec = LayoutSpec("normal", 20, 10.5, frame_padding_pt=0)
    avail = (210 - 40) * PT_PER_MM
    n = int(avail // text_width("M", False, 10.5))
    assert estimate_pages([Block("para", "M" * n)], spec).lines == 1
    assert estimate_pages([Block("para", "M" * (n + 1))], spec).lines == 2


def test_unbreakable_word_spans_ceil_lines() -> None:
    e = estimate_pages([Block("para", "x" * 300)], SPECS[("docx", "normal")])
    assert e.lines == 4 and e.pages == 1


def test_sixty_bullets_cross_the_page_boundary() -> None:
    spec = SPECS[("docx", "normal")]
    per_page = estimate_pages([Block("bullet", "x")] * 10, spec).fill_last
    assert per_page < 1
    one = estimate_pages([Block("bullet", "x")] * 40, spec).pages
    assert estimate_pages([Block("bullet", "x")] * 60, spec).pages > one >= 1


def test_heading_at_page_end_moves_to_next_page() -> None:
    spec = SPECS[("docx", "normal")]
    for k in range(30, 70):
        base = [Block("para", "x")] * k
        before = estimate_pages(base, spec)
        after = estimate_pages([*base, Block("heading", "EXPERIENCE"), Block("bullet", "y")], spec)
        if after.pages > before.pages:
            assert after.fill_last < 0.2  # heading and first bullet start the new page together
            return
    pytest.fail("no page boundary found")


def test_non_ascii_and_letter_vs_a4() -> None:
    blocks = [Block("para", "Ñandú café " * 40)] * 70
    assert estimate_pages(blocks, NORMAL, "LETTER").pages >= estimate_pages(blocks, NORMAL).pages


def test_compact_fits_more_than_normal_on_a_two_point_one_page_cv() -> None:
    for fmt in ("docx", "pdf"):
        found = False
        for b in range(2, 14):
            blocks = layout_of(sized_resume(1, 6, b))
            n = estimate_pages(blocks, SPECS[(fmt, "normal")])
            c = estimate_pages(blocks, SPECS[(fmt, "compact")])
            assert c.pages <= n.pages
            found = found or c.pages < n.pages
        assert found


def test_hard_floors_and_unknown_density() -> None:
    for spec in SPECS.values():
        assert spec.body_pt >= 10 and spec.margin_mm >= 12.7
    assert SPECS[("docx", "compact")].body_pt == 10.5 and SPECS[("docx", "compact")].margin_mm == 15
    assert SPECS[("docx", "normal")].body_pt == 11 and SPECS[("docx", "normal")].margin_mm == 20
    with pytest.raises(ValueError):
        LayoutSpec("compact", 15, 9.5)
    with pytest.raises(ValueError):
        LayoutSpec("compact", 10, 10.5)
    assert get_spec("docx", "bogus") is SPECS[("docx", "normal")]


_BLOCK = st.builds(
    Block,
    st.sampled_from(["name", "heading", "title", "line", "dates", "bullet", "para"]),
    st.text(alphabet="abcdef ghij.,", min_size=1, max_size=400).filter(str.strip),
)


@settings(max_examples=60, deadline=None)
@given(st.lists(_BLOCK, max_size=40), _BLOCK, st.sampled_from(["A4", "LETTER"]))
def test_monotone_in_blocks_and_density(blocks: list[Block], extra: Block, size: str) -> None:
    for fmt in ("docx", "pdf"):
        n, c = SPECS[(fmt, "normal")], SPECS[(fmt, "compact")]
        assert (
            estimate_pages([*blocks, extra], n, size).pages >= estimate_pages(blocks, n, size).pages
        )
        assert estimate_pages(blocks, c, size).pages <= estimate_pages(blocks, n, size).pages


def test_estimator_needs_no_reportlab(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(__import__("sys").modules, "reportlab", None)
    assert estimate_pages(layout_of(synth_resume(1)), SPECS[("docx", "normal")]).pages >= 1


def _docx_digest(data: bytes) -> str:
    z = zipfile.ZipFile(io.BytesIO(data))
    return hashlib.sha256(b"".join(z.read(n) for n in sorted(z.namelist()))).hexdigest()[:16]


def _pdf_digest(data: bytes) -> str:
    stable = re.sub(rb"/(?:CreationDate|ModDate) \(.*?\)|/ID\s*\[[^\]]*\]", b"", data)
    return hashlib.sha256(stable).hexdigest()[:16]


# Hashes of the exports produced BEFORE plan 17c (inputs: synth_resume(3) / (7)).
GOLDEN = {
    ("s3", "docx", "A4"): "c10d4a995b3f93b2", ("s3", "docx", "LETTER"): "c87001e4c8b5c517",
    ("s7", "docx", "A4"): "9e0d387b8b9b2f0d", ("s7", "docx", "LETTER"): "9a9e90f7d60a743b",
    ("s3", "pdf", "A4"): "2b000e45c6f09eb0", ("s3", "pdf", "LETTER"): "69af20afc75ff156",
    ("s7", "pdf", "A4"): "3c1d53f2823e1954", ("s7", "pdf", "LETTER"): "d1ad23e648ba9e7b",
}  # fmt: skip


@pytest.mark.parametrize(("key", "digest"), sorted(GOLDEN.items()))
def test_normal_density_export_is_byte_identical_to_before(
    key: tuple[str, str, str], digest: str
) -> None:
    name, fmt, size = key
    if fmt == "pdf":
        pytest.importorskip("reportlab")
    data = export_bytes(fmt, size, synth_resume(3 if name == "s3" else 7))
    assert (_docx_digest if fmt == "docx" else _pdf_digest)(data) == digest


def test_corpus_texts_cover_one_two_and_three_pages() -> None:
    pages = {estimate_pages(layout_of(t), NORMAL).pages for t in corpus_texts()}
    assert {1, 2, 3} <= pages
