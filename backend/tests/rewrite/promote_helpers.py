"""Synthetic resume builders for the promotion tests (plans 19a/19a2/19d)."""
# ruff: noqa: E501

from app.parsing import parse_resume
from app.rewrite.promote import Promotions, find_promotions
from app.schemas import LayoutInfo, ParsedDocument

HEAD = "Alex Sample\nalex@example.com\n\nSUMMARY\nEngineer who builds reliable backend services and mentors teammates across several teams.\n\n"
EXP = "EXPERIENCE\nSenior Engineer, Acme Corp | 2018 - 2021\n- Built APIs\n- Ran on-call\n\n"
JOB1 = "Senior Software Engineer, Globex Inc | Jan 2022 - Present\n- Led the platform team\n"
JOB2 = "Research Assistant, State University | 2015 - 2016\n* Ran experiments\n"


def doc(text: str, columns: int = 1) -> ParsedDocument:
    d = parse_resume(None, None, text)
    if columns > 1:
        d.layout = (d.layout or LayoutInfo()).model_copy(update={"column_count": columns})
    return d


def promo(text: str, columns: int = 1) -> Promotions:
    return find_promotions(doc(text, columns))


def z1(heading: str, body: str, columns: int = 1) -> Promotions:
    return promo(f"{HEAD}{EXP}{heading}\n{body}", columns)


def z2(heading: str, body: str, after: str = "Skills\nPython, Java\n") -> Promotions:
    return promo(f"{HEAD}{EXP}{after}\n{heading}\n{body}")


def texts(d: ParsedDocument, p: Promotions) -> list[str]:
    return [d.text[a:b] for z in p.zones for blk in z.blocks for a, b in blk.header]


def raw_doc(text: str) -> ParsedDocument:
    """Document built without parse_resume's minimum-length gate."""
    from app.parsing.sections import split_sections

    return ParsedDocument(
        source_type="text",
        text=text,
        word_count=len(text.split()),
        sections=split_sections(text),
    )
