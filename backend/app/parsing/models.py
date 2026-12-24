from dataclasses import dataclass, field

from app.schemas import LayoutInfo


@dataclass
class RawDoc:
    text: str
    page_count: int
    layout: LayoutInfo
    header_footer_text: str = ""
    warnings: list[str] = field(default_factory=list)
    # Text without header/footer content, used to detect contact data hidden in headers.
    body_text: str | None = None
    # Short lines set clearly larger than the body text (typographic headings), from PDFs.
    big_lines: frozenset[str] = frozenset()
