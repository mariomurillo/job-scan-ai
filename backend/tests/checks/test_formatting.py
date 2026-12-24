import check_helpers as h

from app.checks.formatting import font_size, fonts, header_footer, normalize_font, page_count
from app.schemas.document import FontUsage


def lay(*fs, **kw):
    return h.LayoutInfo(fonts=[FontUsage(name=n, size=s, char_share=c) for n, s, c in fs], **kw)


def d(layout, **kw):
    return h.doc("x", layout=layout, source="pdf", **kw)


def test_normalize():
    assert normalize_font("TimesNewRomanPSMT") == "times new roman"
    assert normalize_font("ABCDEF+Arial-BoldMT") == "arial"
    assert normalize_font("ComicSansMS") == "comic sans ms"


def test_fonts():
    assert fonts(d(lay(("ArialMT", 11, 1.0))), h.job()).status == "pass"
    assert fonts(d(lay(("ArialMT", 11, 0.7), ("ComicSansMS", 11, 0.3))), h.job()).status == "warn"


def test_size():
    assert font_size(d(lay(("Arial", 11, 1.0))), h.job()).status == "pass"
    assert font_size(d(lay(("Arial", 9.5, 1.0))), h.job()).status == "warn"
    assert font_size(d(lay(("Arial", 8, 1.0))), h.job()).status == "fail"


def test_header_pages():
    assert header_footer(d(lay(contact_in_header_footer=True)), h.job()).status == "fail"
    assert header_footer(d(lay(has_text_boxes=True)), h.job()).status == "warn"
    assert page_count(d(lay(), page_count=3), h.job()).status == "warn"
    assert page_count(d(lay(), page_count=4), h.job()).status == "fail"
