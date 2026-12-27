"""Plan 17f: documented gaps, pinned so a change is noticed (see .agents/docs/resume-generation.md)."""

import io
import zipfile

from export_helpers import export_bytes, reparse
from p17_helpers import long_no_address, prepare

from app.parsing import parse_resume
from app.rewrite.engine import generate_draft


def test_docx_bytes_do_not_depend_on_the_clock() -> None:
    """Root cause of a rare flaky apply-retry test: zip entry timestamps changed the hash."""
    data = export_bytes("docx")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        assert {i.date_time for i in z.infolist()} == {(2000, 1, 1, 0, 0, 0)}


def test_docx_page_count_is_always_one_known_gap() -> None:
    """DOCX carries no real page count (app.xml says Pages=1): a 3-page DOCX re-scans as 1."""
    long_doc = reparse("docx", export_bytes("docx", text=long_no_address(8, 10)))
    assert long_doc.page_count == 1 and long_doc.word_count > 1500


def test_parser_reads_a_five_digit_number_in_a_bullet_as_an_address() -> None:
    """Known parser quirk (not fixed: it would change scan results). Documented, pinned."""
    text = long_no_address().replace(
        "- Built Java services", "- Built Java services for 31676 users and", 1
    )
    assert parse_resume(None, None, text).contact.has_address is True
    doc, model, job = prepare(text)
    res = generate_draft(doc, model, job)
    assert res.ok and res.draft is not None
    assert not any(c.op == "user_contact" for c in res.draft.changes)  # no location asked
