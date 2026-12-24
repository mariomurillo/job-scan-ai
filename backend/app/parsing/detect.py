import io
import zipfile

from app.errors import ParseError


def sniff_type(data: bytes) -> str | None:
    """Return "pdf", "docx" or None based on magic bytes."""
    if data[:5] == b"%PDF-":
        return "pdf"
    if data[:4] == b"PK\x03\x04":
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                if "word/document.xml" in zf.namelist():
                    return "docx"
        except (zipfile.BadZipFile, OSError, ValueError):
            raise ParseError("corrupt_file", "The file could not be read.") from None
    return None
