from pydantic import BaseModel, Field

from app.schemas.common import SectionKind, SourceType


class Section(BaseModel):
    kind: SectionKind
    heading: str | None = None
    start: int
    end: int


class ContactInfo(BaseModel):
    emails: list[str] = Field(default_factory=list)
    phones: list[str] = Field(default_factory=list)
    urls: list[str] = Field(default_factory=list)
    linkedin_url: str | None = None
    has_address: bool = False
    address_text: str | None = None


class FontUsage(BaseModel):
    name: str
    size: float
    char_share: float


class LayoutInfo(BaseModel):
    fonts: list[FontUsage] = Field(default_factory=list)
    table_count: int = 0
    image_count: int = 0
    column_count: int = 1
    has_header_footer_text: bool = False
    contact_in_header_footer: bool = False
    has_text_boxes: bool = False
    extractable_ratio: float = 1.0


class ParsedDocument(BaseModel):
    source_type: SourceType
    filename: str | None = None
    text: str
    page_count: int | None = None
    word_count: int
    sections: list[Section] = Field(default_factory=list)
    contact: ContactInfo = Field(default_factory=ContactInfo)
    layout: LayoutInfo | None = None
    warnings: list[str] = Field(default_factory=list)
