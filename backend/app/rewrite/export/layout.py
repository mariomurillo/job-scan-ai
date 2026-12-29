"""Neutral, format-independent document structure built from a verified draft (plan 16e2 / v3)."""

import re
from dataclasses import dataclass, field
from typing import Literal

from app.rewrite.effective import effective_items
from app.schemas import DraftItem, ResumeDraft, ResumeModel

Kind = Literal[
    "name",
    "headline",
    "contact",
    "heading",
    "entry_header",
    "title",
    "line",
    "dates",
    "bullet",
    "tech_stack",
    "skill_group",
    "para",
]

_TECH_STACK_PREFIX_RE = re.compile(
    r"^(?:Tech\s+Stack|Technologies|Stack|Environment|"
    r"Tools(?:\s*(?:&|and)\s*Technologies)?)\s*:\s*",
    re.IGNORECASE,
)
_MIDDLE_DOT_RE = re.compile(r"\s*[\u00b7\u2022]\s*")
_MULTI_COMMA_RE = re.compile(r"(?:,\s*){2,}")
_DATE_RANGE_DASH_RE = re.compile(
    r"(?<=[A-Za-z0-9])\s*([\u2012\u2013\u2014-])\s*"
    r"(?=(?:[A-Z][a-z]{2}\b|\d{4}\b|Present\b|Current\b))"
)
_ENTRY_HEADER_ROLES = frozenset({"entry_title", "entry_company", "entry_location", "entry_dates"})


@dataclass(frozen=True)
class Block:
    kind: Kind
    text: str
    secondary: str = ""
    right: str = ""


@dataclass
class _EntryBuf:
    titles: list[str] = field(default_factory=list)
    companies: list[str] = field(default_factory=list)
    locations: list[str] = field(default_factory=list)
    dates: list[str] = field(default_factory=list)
    others: list[str] = field(default_factory=list)
    bullets: list[str] = field(default_factory=list)
    tech_stacks: list[str] = field(default_factory=list)

    def empty(self) -> bool:
        return not (
            self.titles
            or self.companies
            or self.locations
            or self.dates
            or self.others
            or self.bullets
            or self.tech_stacks
        )


def normalize_date_range(text: str) -> str:
    """Normalize spacing around date-range dashes while preserving the dash character."""
    return _DATE_RANGE_DASH_RE.sub(r" \1 ", " ".join(text.split()))


def normalize_tech_stack_items(raw: str) -> str:
    """Strip leading Tech Stack/Technologies label and normalize middle-dot separators."""
    body = _TECH_STACK_PREFIX_RE.sub("", " ".join(raw.split())).strip()
    body = _MIDDLE_DOT_RE.sub(", ", body)
    return _MULTI_COMMA_RE.sub(", ", body).strip(" ,")


def _flush_contact(blocks: list[Block], parts: list[str]) -> None:
    if parts:
        blocks.append(Block("contact", " | ".join(parts)))
        parts.clear()


def _flush_skills(blocks: list[Block], label: str, skills: list[str]) -> str:
    if label:
        blocks.append(Block("skill_group", label, secondary=", ".join(skills)))
        skills.clear()
        return ""
    if skills:
        blocks.append(Block("para", ", ".join(skills)))
        skills.clear()
    return ""


def _flush_entry(blocks: list[Block], buf: _EntryBuf) -> None:
    if buf.empty():
        return
    title = ", ".join(buf.titles)
    company = ", ".join(buf.companies)
    location = ", ".join(buf.locations)
    dates = ", ".join(normalize_date_range(d) for d in buf.dates)
    others = list(buf.others)

    if title:
        if not company:
            parts = re.split(r"\s+[\u2014\u2013]\s+", title, maxsplit=1)
            if len(parts) == 2:
                left = parts[0].strip()
                secondary = ", ".join([parts[1].strip(), *others])
            else:
                left = title
                secondary = ", ".join(others)
        else:
            left = title
            secondary = ", ".join([company, *others])
    elif company:
        left = company
        secondary = ", ".join(others)
    elif others:
        left = others[0]
        secondary = ", ".join(others[1:])
    else:
        left = ""
        secondary = ""

    right = " | ".join(p for p in (location, dates) if p)
    if left or secondary or right:
        if not left and not secondary:
            blocks.append(Block("entry_header", text=right))
        else:
            blocks.append(Block("entry_header", text=left, secondary=secondary, right=right))

    for bullet in buf.bullets:
        blocks.append(Block("bullet", bullet))

    ts_parts = [normalize_tech_stack_items(ts) for ts in buf.tech_stacks]
    ts_str = ", ".join(p for p in ts_parts if p)
    if ts_str:
        blocks.append(Block("tech_stack", text="Tech Stack", secondary=ts_str))

    buf.titles.clear()
    buf.companies.clear()
    buf.locations.clear()
    buf.dates.clear()
    buf.others.clear()
    buf.bullets.clear()
    buf.tech_stacks.clear()


def _add_to_entry(buf: _EntryBuf, role: str, text: str) -> None:
    if role == "entry_title":
        buf.titles.append(text)
    elif role == "entry_company":
        buf.companies.append(text)
    elif role == "entry_location":
        buf.locations.append(text)
    elif role == "entry_dates":
        buf.dates.append(text)
    elif role == "bullet":
        buf.bullets.append(text)
    elif role == "entry_tech_stack":
        buf.tech_stacks.append(text)
    else:
        buf.others.append(text)


def build_layout(draft: ResumeDraft, model: ResumeModel) -> list[Block]:
    """Order is the draft's. Groups contacts, entry headers/tech stacks, and skill categories."""
    items: list[DraftItem] = [i for i in effective_items(draft.items, model) if i.text.strip()]
    blocks: list[Block] = []
    contact: list[str] = []
    skill_label = ""
    skills: list[str] = []
    entry_buf = _EntryBuf()
    current_eid: str | None = None
    in_anon_entry = False

    for n, it in enumerate(items):
        text, role, eid = " ".join(it.text.split()), it.role, it.entry_id
        nxt = items[n + 1].role if n + 1 < len(items) else ""

        if role != "contact":
            _flush_contact(blocks, contact)
        if role != "skill":
            skill_label = _flush_skills(blocks, skill_label, skills)

        if eid is not None:
            if in_anon_entry or (current_eid is not None and eid != current_eid):
                _flush_entry(blocks, entry_buf)
                in_anon_entry = False
            current_eid = eid
            _add_to_entry(entry_buf, role, text)
            continue

        if current_eid is not None:
            _flush_entry(blocks, entry_buf)
            current_eid = None

        if role in _ENTRY_HEADER_ROLES:
            if in_anon_entry and role == "entry_title" and entry_buf.titles:
                _flush_entry(blocks, entry_buf)
            in_anon_entry = True
            _add_to_entry(entry_buf, role, text)
            continue

        if in_anon_entry:
            _flush_entry(blocks, entry_buf)
            in_anon_entry = False

        if role == "contact":
            contact.append(text)
        elif role == "skill_group_label" or (role == "other" and nxt == "skill"):
            skill_label = text.rstrip(":").strip()
        elif role == "skill":
            skills.append(text)
        elif role == "entry_tech_stack":
            ts_str = normalize_tech_stack_items(text)
            if ts_str:
                blocks.append(Block("tech_stack", text="Tech Stack", secondary=ts_str))
        elif role == "name":
            blocks.append(Block("name", text))
        elif role == "headline":
            blocks.append(Block("headline", text))
        elif role == "heading":
            blocks.append(Block("heading", text))
        elif role == "bullet":
            blocks.append(Block("bullet", text))
        else:
            blocks.append(Block("para", text))

    _flush_contact(blocks, contact)
    _flush_skills(blocks, skill_label, skills)
    _flush_entry(blocks, entry_buf)
    return blocks
