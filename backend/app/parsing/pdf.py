import io
import re
from collections import defaultdict
from statistics import median
from typing import Any

import pdfplumber
from pdfminer.pdftypes import resolve1
from pdfminer.psparser import PSLiteral

from app.errors import ParseError
from app.parsing.contact import _CITY_ST, _COUNTRY_RE
from app.parsing.models import RawDoc
from app.parsing.sections import _classify
from app.schemas import FontUsage, LayoutInfo

MAX_PAGES = 10
_SUBSET = re.compile(r"^[A-Z]{6}\+")
_Word = dict[str, Any]


_DATE_TOKEN = re.compile(
    r"^(?:\d{1,4}|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
    r"|present|current(?:ly)?|now|ongoing|to|date|[-/()\u2013\u2014,.]+)$",
    re.I,
)
_SIDEBAR_CONTACT_RE = re.compile(
    r"@|https?://|www\.|(?:linkedin|github|gitlab)\.com/|\+?\(?\d[\d\s().-]{7,}\d",
    re.I,
)
_SIDEBAR_BULLET_RE = re.compile(r"^[•◦▪●■–—*·▫○◆►‣⁃-]\s+")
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


def _is_sidebar_contact_line(line: str) -> bool:
    return bool(
        _SIDEBAR_CONTACT_RE.search(line) or _CITY_ST.search(line) or _COUNTRY_RE.search(line)
    )


def _split_leading_sidebar_contact(side_first: str, big_lines: frozenset[str]) -> tuple[str, str]:
    """Split a headless contact block from the top of Page 1's sidebar before the first heading."""
    raw_lines = side_first.split("\n")
    stop = len(raw_lines)
    prev_blank = True
    for i, line in enumerate(raw_lines):
        s = line.strip()
        if not s:
            prev_blank = True
            continue
        if _classify(s, prev_blank=prev_blank, big=big_lines) is not None:
            stop = i
            break
        prev_blank = False
    if stop == 0:
        return "", side_first
    prefix_lines = raw_lines[:stop]
    contact_lines: list[str] = []
    contact_hits = 0
    prev_was_contact = False
    had_blank = False
    for line in prefix_lines:
        s = line.strip()
        if not s:
            had_blank = True
            contact_lines.append("")
            continue
        unmarked = _SIDEBAR_BULLET_RE.sub("", s)
        if _is_sidebar_contact_line(unmarked):
            contact_hits += 1
            prev_was_contact = True
            had_blank = False
            contact_lines.append(unmarked)
        elif (
            prev_was_contact
            and not had_blank
            and not _SIDEBAR_BULLET_RE.match(s)
            and len(s.split()) <= 4
            and len(s) <= 45
        ):
            # Wrapped URL or address continuation directly under the contact line.
            had_blank = False
            contact_lines.append(s)
        else:
            return "", side_first
    if contact_hits == 0:
        return "", side_first
    contact_prefix = "\n".join(contact_lines).strip()
    remaining = "\n".join(raw_lines[stop:]).lstrip("\n")
    return contact_prefix, remaining


def _insert_contact_after_header(page_text: str, contact_prefix: str) -> str:
    """Place hoisted sidebar contact directly under the Page-1 name/title header."""
    lines = page_text.split("\n")
    i = 0
    while i < len(lines) and not lines[i].strip():
        i += 1
    if i >= len(lines):
        return contact_prefix
    insert_after: int | None = None
    first_s = lines[i].strip()
    if (
        _classify(first_s, prev_blank=False, big=frozenset()) is None
        and len(first_s.split()) <= 8
        and not first_s.endswith(".")
    ):
        insert_after = i
        j = i + 1
        while j < len(lines) and not lines[j].strip():
            j += 1
        if j < len(lines):
            next_s = lines[j].strip()
            next_is_prose_cont = (
                j + 1 < len(lines)
                and bool(lines[j + 1].strip())
                and _classify(lines[j + 1].strip(), prev_blank=False, big=frozenset()) is None
            )
            if (
                _classify(next_s, prev_blank=(j > i + 1), big=frozenset()) is None
                and len(next_s.split()) <= 10
                and not next_s.endswith(".")
                and not next_is_prose_cont
            ):
                insert_after = j
    if insert_after is None:
        return f"{contact_prefix}\n\n{page_text.lstrip(chr(10))}"
    head = "\n".join(lines[: insert_after + 1]).rstrip("\n")
    tail = "\n".join(lines[insert_after + 1 :]).lstrip("\n")
    if tail:
        return f"{head}\n{contact_prefix}\n\n{tail}"
    return f"{head}\n{contact_prefix}"


def _winansi_fonts(page: pdfplumber.page.Page) -> set[str]:
    fonts: set[str] = set()
    resources = resolve1(page.page_obj.resources.get("Font", {}))
    if not isinstance(resources, dict):
        return fonts
    for ref in resources.values():
        font = resolve1(ref)
        if not isinstance(font, dict):
            continue
        subtype = font.get("Subtype")
        encoding = font.get("Encoding")
        name = font.get("BaseFont")
        if (
            isinstance(subtype, PSLiteral)
            and subtype.name == "Type1"
            and isinstance(encoding, PSLiteral)
            and encoding.name == "WinAnsiEncoding"
            and isinstance(name, PSLiteral)
            and isinstance(name.name, str)
        ):
            fonts.add(name.name)
    return fonts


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
        page0_has_side = False
        page0_has_bside = False
        for page_idx, page in enumerate(pages):
            width, height = float(page.width), float(page.height)
            # WinAnsi uses the bullet glyph for code 127, which pdfminer leaves unmapped.
            unresolved_bullets = [char for char in page.chars if char["text"] == "(cid:127)"]
            if unresolved_bullets:
                winansi_fonts = _winansi_fonts(page)
                for char in unresolved_bullets:
                    if char.get("fontname") in winansi_fonts:
                        char["text"] = "•"
            words: list[_Word] = page.extract_words(
                extra_attrs=["fontname", "size"],
                use_text_flow=False,
                x_tolerance_ratio=0.15,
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
                if page_idx == 0:
                    page0_has_side = True
                side_texts.append("\n".join(side))
            if bside:
                if page_idx == 0:
                    page0_has_bside = True
                side_body.append("\n".join(bside))
            tables += len(page.find_tables())
            images += len(page.images)
    except ParseError:
        raise
    except Exception:  # noqa: BLE001
        raise ParseError("corrupt_file", "The PDF could not be read.") from None
    finally:
        pdf.close()

    if "column_order_uncertain" not in warnings:
        frozen_big = frozenset(big_lines)
        if page0_has_side and side_texts:
            contact_prefix, remaining_side = _split_leading_sidebar_contact(
                side_texts[0], frozen_big
            )
            if contact_prefix:
                texts[0] = _insert_contact_after_header(texts[0], contact_prefix)
                if remaining_side:
                    side_texts[0] = remaining_side
                else:
                    side_texts.pop(0)
        if page0_has_bside and side_body:
            b_contact, b_remaining = _split_leading_sidebar_contact(side_body[0], frozen_big)
            if b_contact:
                body_texts[0] = _insert_contact_after_header(body_texts[0], b_contact)
                if b_remaining:
                    side_body[0] = b_remaining
                else:
                    side_body.pop(0)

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
