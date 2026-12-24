"""Neutral, format-independent document structure built from a verified draft (plan 16e2)."""

from dataclasses import dataclass
from typing import Literal

from app.rewrite.effective import effective_items
from app.schemas import DraftItem, ResumeDraft, ResumeModel

Kind = Literal["name", "contact", "heading", "title", "line", "dates", "bullet", "para"]


@dataclass(frozen=True)
class Block:
    kind: Kind
    text: str


def _flush(blocks: list[Block], kind: Kind, parts: list[str], sep: str) -> None:
    if parts:
        blocks.append(Block(kind, sep.join(parts)))
        parts.clear()


def build_layout(draft: ResumeDraft, model: ResumeModel) -> list[Block]:
    """Order is the draft's (= the resume's). Consecutive items of a group share one line."""
    items: list[DraftItem] = [i for i in effective_items(draft.items, model) if i.text.strip()]
    blocks: list[Block] = []
    contact: list[str] = []
    company: list[str] = []
    skills: list[str] = []
    for n, it in enumerate(items):
        text, role = " ".join(it.text.split()), it.role
        nxt = items[n + 1].role if n + 1 < len(items) else ""
        if role != "contact":
            _flush(blocks, "contact", contact, " | ")
        if role not in ("entry_company", "entry_location"):
            _flush(blocks, "line", company, ", ")
        if role != "skill":
            _flush(blocks, "para", skills, ", ")
        if role == "contact":
            contact.append(text)
        elif role in ("entry_company", "entry_location"):
            company.append(text)
        elif role == "skill":
            skills.append(text)
        elif role == "other" and nxt == "skill":
            _flush(blocks, "para", skills, ", ")
            skills.append(f"{text}:")
        elif role == "name":
            blocks.append(Block("name", text))
        elif role == "heading":
            blocks.append(Block("heading", text))
        elif role == "entry_title":
            blocks.append(Block("title", text))
        elif role == "entry_dates":
            blocks.append(Block("dates", text))
        elif role == "bullet":
            blocks.append(Block("bullet", text))
        else:
            blocks.append(Block("para", text))
    _flush(blocks, "contact", contact, " | ")
    _flush(blocks, "line", company, ", ")
    _flush(blocks, "para", skills, ", ")
    return [_fix_label(b) for b in blocks]


def _fix_label(b: Block) -> Block:
    """`Languages:, Python, SQL` -> `Languages: Python, SQL`."""
    return Block(b.kind, b.text.replace(":, ", ": ")) if b.kind == "para" else b
