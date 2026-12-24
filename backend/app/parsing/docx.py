import io
import math
import re
import zipfile
from collections import defaultdict
from typing import Any

import docx as python_docx
from docx.oxml.ns import qn

from app.errors import ParseError
from app.parsing.clean import count_words
from app.parsing.models import RawDoc
from app.schemas import FontUsage, LayoutInfo

_PAGES_RE = re.compile(r"<(?:\w+:)?Pages>\s*(\d+)\s*</(?:\w+:)?Pages>")


def _unique_cells(row: Any) -> list[Any]:
    seen: set[int] = set()
    cells: list[Any] = []
    for cell in row.cells:
        if id(cell._tc) not in seen:  # merged cells repeat
            seen.add(id(cell._tc))
            cells.append(cell)
    return cells


def _cell_lines(cell: Any) -> list[str]:
    return [p.text.strip() for p in cell.paragraphs if p.text.strip()]


def _is_layout_table(table: Any) -> bool:
    """A table used for page layout: side-by-side cells that each hold several paragraphs."""
    if len(table.rows) > 3:
        return False
    for row in table.rows:
        cells = _unique_cells(row)
        rich = [c for c in cells if len(_cell_lines(c)) >= 4]
        if len(cells) >= 2 and rich:
            return True
    return False


def _layout_table_text(table: Any) -> str:
    """Read a layout table column by column (not row by row) so sections stay intact."""
    grid = [_unique_cells(r) for r in table.rows]
    width = max(len(r) for r in grid)
    blocks: list[str] = []
    for col in range(width):
        lines: list[str] = []
        for r in grid:
            if col < len(r):
                lines.extend(_cell_lines(r[col]))
        if lines:
            blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def _table_text(table: Any) -> str:
    if _is_layout_table(table):
        return _layout_table_text(table)
    rows: list[str] = []
    for row in table.rows:
        cells: list[str] = []
        seen: set[int] = set()
        for cell in row.cells:
            if id(cell._tc) in seen:  # merged cells repeat
                continue
            seen.add(id(cell._tc))
            cells.append(" ".join(p.text.strip() for p in cell.paragraphs if p.text.strip()))
        line = " | ".join(c for c in cells if c)
        if line:
            rows.append(line)
    return "\n".join(rows)


def _style_attr(style: Any, attr: str) -> Any:
    while style is not None:
        value = getattr(style.font, attr)
        if value is not None:
            return value
        style = style.base_style
    return None


def _run_font(
    paragraph: Any, run: Any, default_font: str | None, default_size: float
) -> tuple[str, float]:
    name = run.font.name or _style_attr(run.style, "name") or _style_attr(paragraph.style, "name")
    name = name or default_font or "default"
    size = run.font.size or _style_attr(run.style, "size") or _style_attr(paragraph.style, "size")
    pt = float(size.pt) if size is not None else default_size
    return str(name), round(pt * 2) / 2


def _all_paragraphs(document: Any) -> list[Any]:
    paras = list(document.paragraphs)
    for table in document.tables:
        for row in table.rows:
            for cell in row.cells:
                paras.extend(cell.paragraphs)
    return paras


def _textbox_text(document: Any) -> list[str]:
    lines: list[str] = []
    for box in document.element.body.iter(qn("w:txbxContent")):
        for p in box.iter(qn("w:p")):
            t = "".join(x.text or "" for x in p.iter(qn("w:t"))).strip()
            if t and t not in lines:  # mc:Fallback duplicates content
                lines.append(t)
    return lines


def extract_docx(data: bytes) -> RawDoc:
    try:
        document = python_docx.Document(io.BytesIO(data))
        body_parts: list[str] = []
        para_by_el = {p._p: p for p in document.paragraphs}
        table_by_el = {t._tbl: t for t in document.tables}
        for child in document.element.body.iterchildren():
            if child.tag == qn("w:p"):
                body_parts.append(para_by_el[child].text if child in para_by_el else "")
            elif child.tag == qn("w:tbl") and child in table_by_el:
                body_parts.append(_table_text(table_by_el[child]))
        text = "\n".join(body_parts)

        warnings: list[str] = []
        boxes = _textbox_text(document)
        has_boxes = (
            bool(boxes) or next(document.element.body.iter(qn("w:txbxContent")), None) is not None
        )
        if boxes:
            text += "\n" + "\n".join(boxes)
        if has_boxes:
            warnings.append("text_in_text_boxes")

        hf_parts: list[str] = []
        for section in document.sections:
            for part in (section.header, section.footer):
                for p in part.paragraphs:
                    if p.text.strip():
                        hf_parts.append(p.text.strip())
                for t in part.tables:
                    tt = _table_text(t)
                    if tt:
                        hf_parts.append(tt)
        hf_text = "\n".join(dict.fromkeys(hf_parts))

        body = document.element.body
        images = len(document.inline_shapes) + len(list(body.iter(qn("wp:anchor"))))
        columns = 1
        for cols in body.iter(qn("w:cols")):
            num = cols.get(qn("w:num"))
            if num and num.isdigit():
                columns = max(columns, int(num))
        columns = min(columns, 2) if columns > 1 else 1
        if any(_is_layout_table(t) for t in document.tables):
            columns = 2

        normal = None
        try:
            normal = document.styles["Normal"]
        except KeyError:
            pass
        default_font = _style_attr(normal, "name") if normal is not None else None
        ds = _style_attr(normal, "size") if normal is not None else None
        default_size = float(ds.pt) if ds is not None else 11.0
        chars: dict[tuple[str, float], int] = defaultdict(int)
        for p in _all_paragraphs(document):
            for run in p.runs:
                if run.text.strip():
                    chars[_run_font(p, run, default_font, default_size)] += len(run.text)

        pages: int | None = None
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            if "docProps/app.xml" in zf.namelist():
                m = _PAGES_RE.search(zf.read("docProps/app.xml").decode("utf-8", "ignore"))
                if m and int(m.group(1)) > 0:
                    pages = int(m.group(1))
        if pages is None:
            pages = max(1, math.ceil(count_words(text) / 500))
    except ParseError:
        raise
    except Exception:  # noqa: BLE001
        raise ParseError("corrupt_file", "The DOCX file could not be read.") from None

    total = sum(chars.values()) or 1
    fonts = [
        FontUsage(name=n, size=s, char_share=round(c / total, 4))
        for (n, s), c in sorted(chars.items(), key=lambda kv: -kv[1])[:8]
    ]
    layout = LayoutInfo(
        fonts=fonts,
        table_count=len(document.tables),
        image_count=images,
        column_count=columns,
        has_header_footer_text=bool(hf_text),
        contact_in_header_footer=False,
        has_text_boxes=has_boxes,
        extractable_ratio=1.0,
    )
    return RawDoc(
        text=text, page_count=pages, layout=layout, header_footer_text=hf_text, warnings=warnings
    )
