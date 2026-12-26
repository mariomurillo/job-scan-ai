"""Redaction before anything leaves the machine (plan 16d). Pure, no I/O.

Only bullet/summary texts that the LLM may rephrase are sent, with contact data replaced by
markers and company names replaced by `[COMPANY_n]`. The marker -> name map lives only in
the returned object (memory); `restore` puts the names back locally.
"""

import re
from dataclasses import dataclass, field

from app.rewrite.normalize import squash
from app.rewrite.recency import recency_ids
from app.schemas import ParsedDocument, ResumeDraft, ResumeModel, UserLocation

MAX_RESUME_CHARS = 12_000
RECENT_ENTRIES = 4
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
URL = re.compile(r"(?:https?://|www\.)\S+|\b[\w-]+(?:\.[\w-]+)*\.(?:com|net|org|io|dev|me|co)\b\S*")
PHONE = re.compile(r"(?<![\w.])\+?\(?\d[\d\s().-]{6,}\d(?![\w.])")
MARKER = re.compile(r"\[(NAME|EMAIL|PHONE|URL|ADDRESS|COMPANY_\d+)\]")
COMPANY = re.compile(r"\[COMPANY_(\d+)\]")


@dataclass
class LlmItem:
    id: str
    text: str  # redacted
    sources: list[str]
    original: str  # never sent
    locked: bool = False


@dataclass
class LlmPayload:
    items: list[LlmItem] = field(default_factory=list)
    companies: dict[str, str] = field(default_factory=dict)  # marker -> name (memory only)

    @property
    def editable(self) -> list[LlmItem]:
        return [i for i in self.items if not i.locked]


def _word_re(term: str) -> re.Pattern[str]:
    return re.compile(r"(?<!\w)" + re.escape(term) + r"(?!\w)", re.IGNORECASE)


def mask_patterns(text: str) -> str:
    """Regex-based masking that applies even when `contact` did not list the value."""
    for pat, tag in ((EMAIL, "[EMAIL]"), (URL, "[URL]"), (PHONE, "[PHONE]")):
        text = pat.sub(tag, text)
    return text


def _terms(
    model: ResumeModel, doc: ParsedDocument, loc: UserLocation | None = None
) -> list[tuple[str, str]]:
    c = doc.contact
    pairs = [(v, "[EMAIL]") for v in c.emails] + [(v, "[PHONE]") for v in c.phones]
    pairs += [(v, "[URL]") for v in [*c.urls, c.linkedin_url or ""]]
    pairs.append((c.address_text or "", "[ADDRESS]"))
    if loc is not None:  # the confirmed location is never sent (plan 17a2)
        pairs += [(f"{loc.city}, {loc.region}", "[ADDRESS]"), (loc.city, "[ADDRESS]")]
    for sp in model.spans.values():
        if sp.kind == "name":
            pairs.append((squash(sp.text), "[NAME]"))
            pairs += [(w, "[NAME]") for w in re.findall(r"[^\W\d_]{3,}", sp.text)]
    return sorted((p for p in pairs if p[0].strip()), key=lambda p: -len(p[0]))


def _companies(model: ResumeModel) -> dict[str, str]:
    names: list[str] = []
    for e in model.experience:
        sp = model.spans.get(e.company or "")
        if sp and squash(sp.text) and squash(sp.text) not in names:
            names.append(squash(sp.text))
    return {f"[COMPANY_{n}]": name for n, name in enumerate(names, 1)}


def redact_text(text: str, terms: list[tuple[str, str]], companies: dict[str, str]) -> str:
    out = squash(text)
    for value, tag in terms:
        out = _word_re(value).sub(tag, out) if value.isalnum() else out.replace(value, tag)
    for marker, name in sorted(companies.items(), key=lambda kv: -len(kv[1])):
        out = _word_re(name).sub(marker, out)
    return mask_patterns(out)


def restore(text: str, companies: dict[str, str]) -> str:
    return COMPANY.sub(lambda m: companies.get(m.group(0), m.group(0)), text)


def _recent_ids(model: ResumeModel) -> set[str]:
    return set(recency_ids(model)[:RECENT_ENTRIES])


def redact_for_llm(
    model: ResumeModel, draft: ResumeDraft, doc: ParsedDocument, loc: UserLocation | None = None
) -> LlmPayload:
    terms, companies = _terms(model, doc, loc), _companies(model)
    pay = LlmPayload(companies=companies)
    for it in draft.items:
        if it.role not in ("bullet", "summary") or it.origin != "engine" or not it.sources:
            continue
        if it.op not in ("keep", "imply", "surface") or it.decision == "rejected":
            continue  # reordered / composed / user items are never sent
        red = redact_text(it.text, terms, companies)
        other = [t for t in MARKER.findall(red) if not t.startswith("COMPANY_")]
        locked = it.op != "keep" or bool(other)
        pay.items.append(LlmItem(it.id, red, list(it.sources), it.text, locked=locked))
    if sum(len(i.text) for i in pay.items) > MAX_RESUME_CHARS:
        recent = _recent_ids(model)
        keep = {it.id for it in draft.items if it.entry_id in recent or it.role == "summary"}
        pay.items = [i for i in pay.items if i.id in keep]
    return pay
