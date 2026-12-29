"""Deterministic text hygiene, typo repair, inverted-metric detection & skill grouping (Phase 3)."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from app.nlp.stem import stem
from app.nlp.taxonomy import load_taxonomy
from app.rewrite.explain import REASON_HYGIENE, REASON_INVERTED_METRIC
from app.rewrite.facts import extract_facts
from app.rewrite.normalize import squash, vocab_stems, words
from app.rewrite.recency import is_current_entry
from app.schemas import Change, DraftItem

if TYPE_CHECKING:
    from app.rewrite.builder import Builder


@dataclass(frozen=True)
class TypoRule:
    pattern: re.Pattern[str]
    replacement: str
    tech_only: bool = False
    blockchain_only: bool = False


_BLOCKCHAIN_CONTEXT_RE = re.compile(
    r"(?:blockchain|algorand|ethereum|web3|nfticket|token)", re.IGNORECASE
)

TECH_TYPO_TABLE: tuple[TypoRule, ...] = (
    TypoRule(re.compile(r"\bSpringboot\b", re.IGNORECASE), "Spring Boot"),
    TypoRule(re.compile(r"\bRabitMQ\b", re.IGNORECASE), "RabbitMQ"),
    TypoRule(re.compile(r"\bKasandra\b", re.IGNORECASE), "Cassandra"),
    TypoRule(re.compile(r"\bgRP\b"), "gRPC", tech_only=True),
    TypoRule(re.compile(r"\bGCLoud\b"), "GCloud"),
    TypoRule(re.compile(r"\b(?:Web\s+Logic|weblogic)\b", re.IGNORECASE), "WebLogic"),
    TypoRule(re.compile(r"\bHibryd\b", re.IGNORECASE), "Hybrid"),
    TypoRule(re.compile(r"\bNode\.?JS\b"), "Node.js"),
    TypoRule(re.compile(r"\bTypescript\b"), "TypeScript"),
    TypoRule(re.compile(r"\bJavascript\b"), "JavaScript"),
    TypoRule(re.compile(r"\bElasticSearch\b"), "Elasticsearch"),
    TypoRule(re.compile(r"\bNTF\b"), "NFT", tech_only=True, blockchain_only=True),
    TypoRule(
        re.compile(r"\bServicios\s+web\s+de\s+RESTful\b", re.IGNORECASE),
        "RESTful Web Services",
    ),
    TypoRule(re.compile(r"\bmanager\s+rol\b", re.IGNORECASE), "manager role"),
    TypoRule(re.compile(r"\bhighvolume\b", re.IGNORECASE), "high-volume"),
    TypoRule(re.compile(r"\bfulltime\b", re.IGNORECASE), "full-time"),
    TypoRule(re.compile(r"\bendtoend\b", re.IGNORECASE), "end-to-end"),
    TypoRule(re.compile(r"\bmissioncritical\b", re.IGNORECASE), "mission-critical"),
)

# Closed stem-equivalence map derived from TECH_TYPO_TABLE (for verifier reference & tests).
TYPO_STEM_EQUIVALENTS: dict[str, frozenset[str]] = {
    "springboot": frozenset({stem("spring"), stem("boot")}),
    "rabitmq": frozenset({stem("rabbitmq")}),
    "kasandra": frozenset({stem("cassandra")}),
    "grp": frozenset({stem("grpc")}),
    "gcloud": frozenset({stem("gcloud")}),
    "weblogic": frozenset({stem("weblogic")}),
    "hibryd": frozenset({stem("hybrid")}),
    "nodejs": frozenset({stem("node"), stem("js")}),
    "typescript": frozenset({stem("typescript")}),
    "javascript": frozenset({stem("javascript")}),
    "elasticsearch": frozenset({stem("elasticsearch")}),
    "ntf": frozenset({stem("nft")}),
    "servicios": frozenset({stem("restful"), stem("web"), stem("services")}),
    "rol": frozenset({stem("role")}),
    "highvolume": frozenset({stem("high"), stem("volume")}),
    "fulltime": frozenset({stem("full"), stem("time")}),
    "endtoend": frozenset({stem("end"), stem("to")}),
    "missioncritical": frozenset({stem("mission"), stem("critical")}),
}

_DEV_OF_RE = re.compile(r"^Development\s+of\s+(a|an|the)\b", re.IGNORECASE)
_DEV_LEAD_RE = re.compile(r"^Development\s+(a|an|the|requirement)\b", re.IGNORECASE)
_I_DID_FEEDBACK_RE = re.compile(r"^I\s+did\s+feedback\b", re.IGNORECASE)
_I_PAST_VERB_RE = re.compile(
    r"^I\s+(led|built|developed|designed|created|implemented|managed|migrated|optimized|"
    r"architected|collaborated|worked|provided|delivered|maintained|supported|tested|"
    r"resolved|refactored|improved|automated|deployed|integrated|configured)\b",
    re.IGNORECASE,
)
_BARE_DEVELOP_RE = re.compile(r"^Develop(\s+)")

_INVERTED_METRIC_RE = re.compile(
    r"\b(Increased)\b("
    r"[^.;]{0,45}?\b(?:response\s+time|query\s+time|load\s+time|execution\s+time|"
    r"latency|page\s+load|downtime|error\s+rate)[^.;]{0,25}?\bby\s+\d+(?:\.\d+)?\s*%"
    r")",
    re.IGNORECASE,
)
_OPT_CONTEXT_RE = re.compile(
    r"\b(?:improv\w*|optimiz\w*|analyz\w*|refactor\w*|cach\w*|index\w*|tun\w*|reduc\w*|fast\w*)\b",
    re.IGNORECASE,
)

_TECH_STACK_PREFIX_RE = re.compile(
    r"^(?:technologies|tech\s+stack|stack|environment|tools\s*(?:&|and)\s*technologies)\s*:\s*",
    re.IGNORECASE,
)
_TECH_STACK_SEP_RE = re.compile(r"(?:\s*[\u00b7\u2022|]\s*)+")
_MULTI_COMMA_RE = re.compile(r"(?:\s*,\s*){2,}")

# ---- Spoken-language isolation & ATS skill category routing ----

_SPOKEN_LANG_LABEL_RE = re.compile(
    r"^(?:spoken\s+|human\s+|natural\s+|foreign\s+)?languages?$", re.IGNORECASE
)
_SPOKEN_LANGS = frozenset(
    {
        "english",
        "spanish",
        "french",
        "german",
        "portuguese",
        "italian",
        "mandarin",
        "chinese",
        "japanese",
        "korean",
        "arabic",
        "hindi",
        "russian",
        "dutch",
        "polish",
        "swedish",
        "hebrew",
        "turkish",
        "vietnamese",
        "native",
        "fluent",
        "bilingual",
        "intermediate",
        "conversational",
        "b1",
        "b2",
        "c1",
        "c2",
    }
)

TECHNICAL_SKILL_GROUPS = frozenset(
    {
        "programming",
        "data",
        "cloud",
        "devops",
        "security",
        "quality",
        "engineering",
        "networking",
        "it_support",
    }
)

STANDARD_SKILL_LABELS = frozenset(
    {
        "Programming Languages",
        "Languages & Frameworks",
        "Databases & Messaging",
        "Cloud, DevOps & Tools",
        "Cloud & Infrastructure",
        "Technical Skills",
        "Core Competencies",
        "Languages",
        "Skills",
    }
)


def is_spoken_language_text(text: str) -> bool:
    """True when a single skill item names a human spoken language (and zero programming skills)."""
    tax = load_taxonomy()
    if any(
        m.canonical in tax.skills and tax.skills[m.canonical].group == "programming"
        for m in tax.matcher.find(text)
        if m.match_type == "exact"
    ):
        return False
    toks = {w.lower() for w in words(text)}
    return bool(toks & _SPOKEN_LANGS)


def is_spoken_language_group(label: str | None, member_texts: Sequence[str]) -> bool:
    """True when a skill group is a spoken-language group (e.g. Languages: English, Spanish)."""
    if not label or not _SPOKEN_LANG_LABEL_RE.match(label.strip().rstrip(":")):
        return False
    if not member_texts:
        return False
    tax = load_taxonomy()
    has_spoken = False
    for text in member_texts:
        for m in tax.matcher.find(text):
            if (
                m.match_type == "exact"
                and m.canonical in tax.skills
                and tax.skills[m.canonical].group == "programming"
            ):
                return False
        if {w.lower() for w in words(text)} & _SPOKEN_LANGS:
            has_spoken = True
    return has_spoken


def taxonomy_group_for(canonical_or_text: str) -> str:
    """Resolve the taxonomy SkillEntry.group for a canonical ID or skill display text."""
    tax = load_taxonomy()
    key = canonical_or_text.strip().lower()
    if key in tax.skills:
        return tax.skills[key].group
    norm = normalize_tech_typos(canonical_or_text, tech_context=True)
    for m in tax.matcher.find(norm):
        if m.match_type == "exact" and m.canonical in tax.skills:
            return tax.skills[m.canonical].group
    return "other"


@dataclass
class SkillGroupSpan:
    """Contiguous group of skill items (optionally led by a `skill_group_label`)."""

    label_idx: int | None
    label_text: str | None
    skill_indices: list[int]
    insert_at: int
    is_spoken: bool


def skill_groups(items: Sequence[DraftItem]) -> list[SkillGroupSpan]:
    """Identify skill groups inside `section == 'skills'`, flagging spoken-language groups."""
    groups: list[SkillGroupSpan] = []
    cur: SkillGroupSpan | None = None

    def flush() -> None:
        nonlocal cur
        if cur is not None:
            cur.is_spoken = is_spoken_language_group(
                cur.label_text, [items[i].text for i in cur.skill_indices]
            )
            groups.append(cur)
            cur = None

    for p, it in enumerate(items):
        if it.section != "skills":
            flush()
            continue
        if it.role == "heading":
            flush()
            continue
        if it.role == "skill_group_label" or (
            it.role == "other" and it.op != "drop" and it.decision != "rejected"
        ):
            flush()
            cur = SkillGroupSpan(
                label_idx=p,
                label_text=it.text.rstrip(":").strip(),
                skill_indices=[],
                insert_at=p + 1,
                is_spoken=False,
            )
            continue
        if it.role == "skill":
            if cur is None:
                cur = SkillGroupSpan(
                    label_idx=None,
                    label_text=None,
                    skill_indices=[],
                    insert_at=p + 1,
                    is_spoken=False,
                )
            if it.op != "drop" and it.decision != "rejected":
                cur.skill_indices.append(p)
            cur.insert_at = p + 1
            continue
        flush()
    flush()
    return groups


_AI_SKILL_RE = re.compile(
    r"\b(?:large\s+language\s+models?|llms?|claude(?:\s+code)?|codex|mcps?|ai\s+agents?|"
    r"generative\s+ai|rag|prompt\s+engineering|openai|anthropic|machine\s+learning|"
    r"deep\s+learning)\b",
    re.IGNORECASE,
)
_AI_GROUP_LABEL_RE = re.compile(
    r"\b(?:ai|llm|ml|machine\s+learning|artificial\s+intelligence)\b",
    re.IGNORECASE,
)


def find_skill_insert_slot(
    items: Sequence[DraftItem], canonical: str, display: str
) -> tuple[int, str | None] | None:
    """Return `(insert_index, optional_new_label)` for adding a skill into `items`.

    NEVER inserts technical or soft skills into a spoken-language group (`Languages: English`).
    When the resume only has `Programming Languages` + spoken `Languages` (or only spoken
    `Languages`) and a non-programming skill is inserted, requests creating `"Technical Skills"`
    immediately before the spoken-language group.
    """
    groups = skill_groups(items)
    if not groups:
        return None
    if is_spoken_language_text(display):
        spoken = [g for g in groups if g.is_spoken]
        target = spoken[-1] if spoken else groups[-1]
        return target.insert_at, None

    non_spoken = [g for g in groups if not g.is_spoken]
    spoken = [g for g in groups if g.is_spoken]
    if _AI_SKILL_RE.search(display) or _AI_SKILL_RE.search(canonical):
        for g in non_spoken:
            if g.label_text and (
                _AI_GROUP_LABEL_RE.search(g.label_text) or "ai-" in g.label_text.lower()
            ):
                return g.insert_at, None
    grp = taxonomy_group_for(canonical or display)
    preferred, _fallback = skill_group_preferences(grp)

    # 1. Best matching labelled non-spoken group (in preference order)
    for pref in preferred:
        for g in non_spoken:
            if g.label_text and pref in g.label_text.lower():
                return g.insert_at, None

    # 2. Unlabelled non-spoken group
    for g in non_spoken:
        if g.label_text is None:
            return g.insert_at, None

    # 3. Generic non-programming labelled group (e.g. "Tools", "Frameworks", "Technologies")
    if grp != "programming":
        for g in non_spoken:
            lbl = (g.label_text or "").lower()
            if lbl and "programming" not in lbl and "language" not in lbl:
                return g.insert_at, None

    # 4. Create a new "Technical Skills" group before spoken `Languages:` (or after last non-spoken)
    if spoken and spoken[0].label_idx is not None:
        return spoken[0].label_idx, "Technical Skills"
    if non_spoken:
        return non_spoken[-1].insert_at, "Technical Skills"
    return groups[0].label_idx if groups[0].label_idx is not None else groups[0].insert_at, (
        "Technical Skills"
    )


def skill_group_preferences(group: str) -> tuple[tuple[str, ...], str]:
    """(preferred existing label substrings, fallback label) for a taxonomy skill group."""
    if group == "programming":
        return (
            ("programming", "backend & languages", "languages & frameworks", "languages"),
            "Programming Languages",
        )
    if group == "data":
        return (
            ("database", "data", "storage", "messaging", "technical skills", "tools"),
            "Databases & Messaging",
        )
    if group in ("cloud", "devops", "networking", "security", "quality", "it_support"):
        return (
            ("cloud", "devops", "infrastructure", "tools", "platform", "technical skills"),
            "Technical Skills",
        )
    return (
        ("architecture", "frameworks", "technical skills", "core competencies", "tools", "skills"),
        "Technical Skills",
    )


def partition_bucket_for(text: str, *, allow_devops_label: bool) -> str:
    """Map a skill item to one of the standard deterministic buckets for oversized flat lists."""
    if is_spoken_language_text(text):
        return "Languages"
    grp = taxonomy_group_for(text)
    if grp == "programming":
        return "Languages & Frameworks"
    if grp == "data":
        return "Databases & Messaging"
    if grp in ("cloud", "devops", "networking", "security", "quality", "it_support"):
        return "Cloud, DevOps & Tools" if allow_devops_label else "Cloud & Infrastructure"
    return "Technical Skills"


def normalize_tech_stack_text(raw: str) -> str:
    """Normalize any Technologies/Tech Stack line to 'Tech Stack: <comma-separated items>'."""
    s = squash(raw)
    if not s:
        return s
    body = _TECH_STACK_PREFIX_RE.sub("", s).strip()
    body = _TECH_STACK_SEP_RE.sub(", ", body)
    body = _MULTI_COMMA_RE.sub(", ", body)
    body = re.sub(r"\s+,", ",", body)
    body = body.strip(" ,;\u00b7\u2022|")
    return f"Tech Stack: {body}" if body else s


def normalize_tech_typos(text: str, *, tech_context: bool = True, context_text: str = "") -> str:
    """Apply closed TECH_TYPO_TABLE replacements without making no-op edits."""
    out = text
    combined = f"{context_text}\n{text}" if context_text else text
    has_blockchain = bool(_BLOCKCHAIN_CONTEXT_RE.search(combined))
    for rule in TECH_TYPO_TABLE:
        if rule.tech_only and not tech_context:
            continue
        if rule.blockchain_only and not has_blockchain:
            continue

        def _repl(m: re.Match[str], target: str = rule.replacement) -> str:
            return target if m.group(0) != target else m.group(0)

        out = rule.pattern.sub(_repl, out)
    return out


def normalize_lead_verb(text: str, *, is_current: bool) -> str:
    """Deterministically repair broken lead-verb grammar on resume bullets."""
    out = text
    out = _DEV_OF_RE.sub(r"Developed \1", out, count=1)
    out = _DEV_LEAD_RE.sub(r"Developed \1", out, count=1)
    out = _I_DID_FEEDBACK_RE.sub("Provided feedback", out, count=1)
    out = _I_PAST_VERB_RE.sub(lambda m: m.group(1).capitalize(), out, count=1)
    if not is_current:
        out = _BARE_DEVELOP_RE.sub(r"Developed\1", out, count=1)
    return out


def normalize_user_bullet(text: str, *, is_current: bool) -> str:
    """Apply closed typo and grammar fixes to an attested statement."""
    return normalize_lead_verb(normalize_tech_typos(text), is_current=is_current)


def detect_inverted_metric(text: str) -> str | None:
    """Return proposed fix if an optimization bullet says 'Increased <latency/response time>...'."""
    if _INVERTED_METRIC_RE.search(text) and _OPT_CONTEXT_RE.search(text):
        fixed = _INVERTED_METRIC_RE.sub(r"Reduced\2", text, count=1)
        return fixed if fixed != text else None
    return None


def typo_grounding_extras(
    src_text: str, context_text: str = ""
) -> tuple[set[str], set[str], set[str]]:
    """Return (extra_skills, extra_stems, extra_words) justified by typos/rules in `src_text`."""
    extra_skills: set[str] = set()
    extra_stems: set[str] = set()
    extra_words: set[str] = set()
    combined = f"{context_text}\n{src_text}" if context_text else src_text
    has_blockchain = bool(_BLOCKCHAIN_CONTEXT_RE.search(combined))
    for rule in TECH_TYPO_TABLE:
        if rule.blockchain_only and not has_blockchain:
            continue
        if rule.pattern.search(src_text):
            extra_skills |= set(extract_facts(rule.replacement).skills)
            extra_stems |= vocab_stems(rule.replacement)
            extra_words |= {w.lower() for w in words(rule.replacement)}
    if _I_DID_FEEDBACK_RE.search(src_text):
        extra_stems.add(stem("provided"))
        extra_words.add("provided")
    if _INVERTED_METRIC_RE.search(src_text) and _OPT_CONTEXT_RE.search(src_text):
        extra_stems.add(stem("reduced"))
        extra_words.add("reduced")
    return extra_skills, extra_stems, extra_words


def _entry_context(b: Builder, entry_id: str | None) -> str:
    if not entry_id:
        return ""
    return " ".join(i.text for i in b.items if i.entry_id == entry_id and i.text)


def _detach_from_reorder(b: Builder, item_id: str) -> None:
    """Remove `item_id` from any reorder change before giving it its own rephrase change."""
    for ch in list(b.changes):
        if ch.op == "reorder" and item_id in ch.item_ids:
            ch.item_ids = [x for x in ch.item_ids if x != item_id]
            if not ch.item_ids:
                b.changes.remove(ch)


def _dedupe_experience_bullets(b: Builder) -> None:
    """Drop exact or inflection-identical duplicate bullets within the same experience entry."""
    total_words = sum(
        len(it.text.split())
        for it in b.items
        if it.op != "drop" and it.decision != "rejected" and it.text.strip()
    )
    if total_words > 1000:
        return  # Over-length drafts delegate duplicate drops to length.py as pending changes.
    seen_norms: dict[str, set[str]] = {}
    seen_stems: dict[str, set[tuple[frozenset[str], tuple[str, ...]]]] = {}
    for it in b.items:
        if (
            not it.entry_id
            or it.role != "bullet"
            or it.op == "drop"
            or it.decision == "rejected"
            or not it.text.strip()
        ):
            continue
        norm = squash(re.sub(r"[^\w\s]", "", it.text.casefold()))
        stems = frozenset(vocab_stems(it.text))
        digits = tuple(re.findall(r"\d+", it.text))
        norms = seen_norms.setdefault(it.entry_id, set())
        prev_stems_set = seen_stems.setdefault(it.entry_id, set())
        stem_key = (stems, digits)
        is_dup = norm in norms or (len(stems) >= 4 and stem_key in prev_stems_set)
        if is_dup:
            _detach_from_reorder(b, it.id)
            for ch in list(b.changes):
                if ch.op == "rephrase" and it.id in ch.item_ids:
                    ch.item_ids = [x for x in ch.item_ids if x != it.id]
                    if not ch.item_ids:
                        b.changes.remove(ch)
            before = it.text
            it.op = "drop"
            it.decision = "accepted"
            it.reason = "This bullet repeats an earlier bullet in the same experience."
            it.text = ""
            for src in it.sources:
                if src not in b.dropped:
                    b.dropped.append(src)
            b.add_change(
                op="drop",
                item_ids=[it.id],
                before=before,
                after="",
                sources=list(it.sources),
                reason=it.reason,
                decision="accepted",
            )
            continue
        norms.add(norm)
        prev_stems_set.add(stem_key)


def apply_hygiene(b: Builder) -> None:
    """Apply deterministic typo, grammar, and pending inverted-metric checks to draft items."""
    entry_ctx_cache: dict[str, str] = {}
    skills_ctx = " ".join(i.text for i in b.items if i.section == "skills" and i.text)
    for it in b.items:
        if it.op in ("drop", "imply", "compose_summary", "surface", "user_fact", "user_contact"):
            continue
        if it.decision == "rejected" or not it.text.strip():
            continue
        if it.role not in ("bullet", "entry_tech_stack", "skill", "entry_location"):
            continue
        orig = it.text
        if it.entry_id:
            if it.entry_id not in entry_ctx_cache:
                entry_ctx_cache[it.entry_id] = _entry_context(b, it.entry_id)
            ctx = entry_ctx_cache[it.entry_id]
        elif it.section == "skills":
            ctx = skills_ctx
        else:
            ctx = ""
        tech_ctx = it.role in ("bullet", "entry_tech_stack", "skill")
        cleaned = normalize_tech_typos(orig, tech_context=tech_ctx, context_text=ctx)
        if it.role == "bullet":
            cleaned = normalize_lead_verb(
                cleaned, is_current=is_current_entry(b.model, it.entry_id)
            )
            metric_fix = detect_inverted_metric(cleaned)
            if metric_fix is not None:
                _detach_from_reorder(b, it.id)
                it.op = "rephrase"
                it.origin = "engine"
                it.text = metric_fix
                it.decision = "pending"
                it.reason = REASON_INVERTED_METRIC
                b.changes.append(
                    Change(
                        id=f"c_metric_{it.id}",
                        op="rephrase",
                        item_ids=[it.id],
                        before=orig,
                        after=metric_fix,
                        sources=list(it.sources),
                        reason=REASON_INVERTED_METRIC,
                        decision="pending",
                    )
                )
                continue
        if cleaned != orig:
            _detach_from_reorder(b, it.id)
            it.op = "rephrase"
            it.origin = "engine"
            it.text = cleaned
            it.decision = "pending"
            it.reason = REASON_HYGIENE
            b.add_change(
                op="rephrase",
                item_ids=[it.id],
                before=orig,
                after=cleaned,
                sources=list(it.sources),
                reason=REASON_HYGIENE,
                decision="pending",
            )
    _dedupe_experience_bullets(b)
