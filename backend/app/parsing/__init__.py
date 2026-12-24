from app.config import Settings
from app.errors import ParseError
from app.parsing.clean import clean_text, count_words
from app.parsing.contact import extract_contact
from app.parsing.detect import sniff_type
from app.parsing.docx import extract_docx
from app.parsing.models import RawDoc
from app.parsing.pdf import extract_pdf
from app.parsing.sections import split_sections
from app.schemas import ParsedDocument

__all__ = ["parse_resume"]

_EMAIL_HINT = "@"


def parse_resume(data: bytes | None, filename: str | None, text: str | None) -> ParsedDocument:
    settings = Settings()
    if text is not None and data is not None:
        raise ParseError("unsupported_type", "Provide either a file or text, not both.")
    if text is None and data is None:
        raise ParseError("unsupported_type", "No resume provided.")

    raw: RawDoc | None = None
    source_type = "text"
    if data is not None:
        if len(data) > settings.max_upload_bytes:
            raise ParseError("file_too_large", "The file exceeds the maximum upload size.")
        kind = sniff_type(data)
        if kind == "pdf":
            raw = extract_pdf(data)
        elif kind == "docx":
            raw = extract_docx(data)
        else:
            raise ParseError("unsupported_type", "Only PDF and DOCX files are supported.")
        source_type = kind
        body = raw.text
        warnings = list(raw.warnings)
    else:
        assert text is not None
        body = text
        warnings = []

    cleaned = clean_text(body)
    if len(cleaned) < 200:
        raise ParseError("empty_document", "The resume has too little text to analyze.")
    if len(cleaned) > settings.max_text_chars:
        raise ParseError("text_too_long", "The resume text is too long.")

    hf = clean_text(raw.header_footer_text) if raw else ""
    layout = raw.layout if raw else None
    contact_basis = cleaned
    if raw is not None and raw.body_text is not None:
        contact_basis = clean_text(raw.body_text)
    contact, in_hf = extract_contact(contact_basis, hf)
    if layout is not None:
        layout.contact_in_header_footer = in_hf
        if source_type == "docx" and hf and _EMAIL_HINT not in cleaned:
            cleaned = clean_text(hf + "\n" + cleaned)

    sections = split_sections(cleaned, raw.big_lines if raw else frozenset())
    return ParsedDocument(
        source_type=source_type,
        filename=filename if data is not None else None,
        text=cleaned,
        page_count=raw.page_count if raw else 1,
        word_count=count_words(cleaned),
        sections=sections,
        contact=contact,
        layout=layout,
        warnings=warnings,
    )
