import io
import re
from collections import defaultdict
from statistics import median
from typing import Any

import pdfplumber

from app.errors import ParseError
from app.parsing.models import RawDoc
from app.schemas import FontUsage, LayoutInfo

MAX_PAGES = 10
_SUBSET = re.compile(r"^[A-Z]{6}\+")
_Word = dict[str, Any]


_DATE_TOKEN = re.compile(
    r"^(?:\d{1,4}|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
    r"|present|current|now|to|[-/()\u2013\u2014,.]+)$",
    re.I,
)
MIN_GUTTER_PT = 6.0
MIN_SIDE_ROWS = 6
MIN_BAND = 0.25


def _detect_columns_ex(
    words: list[_Word], width: float, height: float
) -> tuple[float | None, bool]:
    """(gutter x, uncertain) for a 2-column page, incl. a narrow sidebar. None if 1 column."""
    if len(words) < 10 or width <= 0:
        return None, False
    step = 1.0
    n_cells = int(width / step) + 1
    cover = [0] * n_cells
    for w in words:
        a = max(0, min(n_cells - 1, int(w["x0"] / step)))
        b = max(0, min(n_cells - 1, int(w["x1"] / step)))
        for i in range(a, b + 1):
            cover[i] += 1
    n = len(words)
    tolerance = max(1, int(0.02 * n))  # a few words crossing the gutter (headings, rules)
    lo, hi = int(0.15 * width / step), int(0.85 * width / step)
    # Only gaps with text on both sides count (not the page margins).
    lo = max(lo, int(min(w["x0"] for w in words) / step) + 1)
    hi = min(hi, int(max(w["x1"] for w in words) / step))
    best: tuple[int, int] | None = None
    i = lo
    while i < hi:
        if cover[i] <= tolerance:
            j = i
            while j < hi and cover[j] <= tolerance:
                j += 1
            if (j - i + 1) * step >= MIN_GUTTER_PT and (best is None or j - i > best[1] - best[0]):
                best = (i, j)
            i = j
        else:
            i += 1
    if best is None:
        return None, False
    gutter = (best[0] + best[1]) / 2 * step
    left = [w for w in words if w["x1"] <= gutter]
    right = [w for w in words if w["x0"] >= gutter]
    small = min(left, right, key=len)
    if len(small) < 0.04 * n or len(small) < 8:
        return None, False
    rows = {round(w["top"] / 3) for w in small}
    if len(rows) < 4:
        return None, False
    tops = [w["top"] for w in small]
    if height > 0 and (max(tops) - min(tops)) < MIN_BAND * height:
        return None, False
    lines = _group_lines(small)
    dates = sum(1 for ln in lines if all(_DATE_TOKEN.match(w["text"]) for w in ln))
    if len(lines) and dates >= 0.7 * len(lines):
        return None, False  # right-aligned dates, not a column
    big_side = left if small is right else right
    big_rows = {round(w["top"] / 3) for w in big_side}
    uncertain = min(len(rows), len(big_rows)) < MIN_SIDE_ROWS
    crossing = sum(1 for w in words if w["x0"] < gutter < w["x1"])
    if crossing > 0.05 * n:
        uncertain = True
    return gutter, uncertain


def _detect_columns(words: list[_Word], width: float, height: float) -> float | None:
    return _detect_columns_ex(words, width, height)[0]


def _group_lines(words: list[_Word]) -> list[list[_Word]]:
    lines: list[list[_Word]] = []
    for w in sorted(words, key=lambda w: (w["top"], w["x0"])):
        for line in lines:
            if abs(line[0]["top"] - w["top"]) <= 3:
                line.append(w)
                break
        else:
            lines.append([w])
    for line in lines:
        line.sort(key=lambda w: w["x0"])
    lines.sort(key=lambda ln: ln[0]["top"])
    return lines


def _render(
    lines: list[list[_Word]], line_h: float, big: set[str] | None = None, body_size: float = 0.0
) -> list[str]:
    out: list[str] = []
    prev_bottom: float | None = None
    for line in lines:
        top = min(w["top"] for w in line)
        if prev_bottom is not None and line_h > 0 and top - prev_bottom > 0.6 * line_h:
            # vertical gap between lines exceeds 1.6x line height (gap + height)
            out.append("")
        out.append(" ".join(w["text"] for w in line))
        if big is not None and body_size > 0 and len(line) <= 5:
            if min(float(w.get("size", 0)) for w in line) >= 1.15 * body_size:
                big.add(out[-1])
        prev_bottom = max(w["bottom"] for w in line)
    return out


def _is_sidebar(left: list[_Word], right: list[_Word], width: float) -> bool:
    """A narrow right-hand column (skills, languages...) that does not continue on next pages."""
    if not left or not right:
        return False
    lw = max(w["x1"] for w in left) - min(w["x0"] for w in left)
    rw = max(w["x1"] for w in right) - min(w["x0"] for w in right)
    return bool(rw <= 0.6 * lw and rw <= 0.4 * width)


def _page_parts(
    words: list[_Word],
    gutter: float | None,
    width: float,
    big: set[str] | None = None,
) -> tuple[list[str], list[str]]:
    """(inline lines, deferred sidebar lines) in reading order, column by column."""
    if not words:
        return [], []
    heights = [w["bottom"] - w["top"] for w in words]
    line_h = float(median(heights)) if heights else 10.0
    body_size = float(median([float(w.get("size", 0)) for w in words]))

    def render(lines: list[list[_Word]]) -> list[str]:
        return _render(lines, line_h, big, body_size)

    if gutter is None:
        return render(_group_lines(words)), []
    spanning: list[_Word] = []
    left: list[_Word] = []
    right: list[_Word] = []
    # Group into lines first so that a line crossing the gutter is detected as a header line.
    for line in _group_lines(words):
        crosses = any(w["x0"] < gutter < w["x1"] for w in line)
        if crosses:
            spanning.extend(line)
            continue
        for w in line:
            (left if w["x1"] <= gutter else right).append(w)
    out: list[str] = []
    # Header lines (spanning) that are above the columns come first; others fold in order.
    col_top = min([w["top"] for w in left + right] or [float("inf")])
    head = [w for w in spanning if w["top"] < col_top]
    tail = [w for w in spanning if w["top"] >= col_top]
    deferred: list[str] = []
    side = _is_sidebar(left, right, width)
    for block in (head, left, right, tail):
        if not block:
            continue
        if side and block is right:
            deferred = render(_group_lines(block))
            continue
        if out:
            out.append("")
        out.extend(render(_group_lines(block)))
    return out, deferred


def extract_pdf(data: bytes) -> RawDoc:
    try:
        pdf = pdfplumber.open(io.BytesIO(data))
    except Exception as exc:  # noqa: BLE001
        name = type(exc).__name__
        if "Password" in name or "password" in str(exc).lower() or "encrypt" in str(exc).lower():
            raise ParseError("encrypted_pdf", "This PDF is password protected.") from None
        raise ParseError("corrupt_file", "The PDF could not be read.") from None
    warnings: list[str] = []
    try:
        pages = list(pdf.pages)
        total_pages = len(pages)
        if total_pages == 0:
            raise ParseError("corrupt_file", "The PDF has no pages.")
        if total_pages > MAX_PAGES:
            pages = pages[:MAX_PAGES]
            warnings.append("truncated_pages")
        texts: list[str] = []
        body_texts: list[str] = []
        side_texts: list[str] = []
        side_body: list[str] = []
        hf: list[str] = []
        big_lines: set[str] = set()
        font_chars: dict[tuple[str, float], int] = defaultdict(int)
        tables = images = 0
        columns = 1
        pages_with_text = 0
        for page in pages:
            width, height = float(page.width), float(page.height)
            words: list[_Word] = page.extract_words(
                extra_attrs=["fontname", "size"], use_text_flow=False
            )
            body: list[_Word] = []
            for w in words:
                if w["top"] < 0.06 * height or w["bottom"] > 0.94 * height:
                    hf.append(w["text"])
                else:
                    body.append(w)
                name = _SUBSET.sub("", str(w.get("fontname", "unknown")))
                size = round(float(w.get("size", 0)) * 2) / 2
                font_chars[(name, size)] += len(w["text"])
            # Header/footer words are also real content; keep them in order in the text.
            gutter, doubtful = _detect_columns_ex(words, width, height)
            if gutter is not None:
                columns = 2
                if "multi_column_layout" not in warnings:
                    warnings.append("multi_column_layout")
                if doubtful and "column_order_uncertain" not in warnings:
                    warnings.append("column_order_uncertain")
            lines, side = _page_parts(words, gutter, width, big_lines)
            ptxt = "\n".join(lines)
            if len(ptxt.strip()) >= 20 or side:
                pages_with_text += 1
            texts.append(ptxt)
            blines, bside = _page_parts(body, gutter, width)
            body_texts.append("\n".join(blines))
            if side:
                side_texts.append("\n".join(side))
            if bside:
                side_body.append("\n".join(bside))
            tables += len(page.find_tables())
            images += len(page.images)
    except ParseError:
        raise
    except Exception:  # noqa: BLE001
        raise ParseError("corrupt_file", "The PDF could not be read.") from None
    finally:
        pdf.close()

    # Sidebars are appended after the main flow so they never split a column that continues
    # on the next page.
    text = "\n\n".join(texts + side_texts)
    if len(text.strip()) < 200:
        raise ParseError("scanned_pdf", "This PDF has no extractable text.")
    ratio = pages_with_text / len(pages)
    if ratio < 1:
        warnings.append("low_text_density")
    total = sum(font_chars.values()) or 1
    fonts = [
        FontUsage(name=n, size=s, char_share=round(c / total, 4))
        for (n, s), c in sorted(font_chars.items(), key=lambda kv: -kv[1])[:8]
    ]
    layout = LayoutInfo(
        fonts=fonts,
        table_count=tables,
        image_count=images,
        column_count=columns,
        has_header_footer_text=bool(hf),
        contact_in_header_footer=False,
        has_text_boxes=False,
        extractable_ratio=ratio,
    )
    return RawDoc(
        text=text,
        page_count=total_pages,
        layout=layout,
        header_footer_text=" ".join(hf),
        body_text="\n\n".join(body_texts + side_body),
        big_lines=frozenset(big_lines),
        warnings=warnings,
    )
