"""Extraction of frequent non-skill terms ("other" keywords) from a job description."""

from collections import Counter, defaultdict

from app.nlp.stem import stem
from app.nlp.tokenize import Token, tokenize

MAX_KEYWORDS = 15


class Keyword:
    def __init__(
        self,
        canonical: str,
        display: str,
        count: int,
        score: float,
        spans: list[tuple[int, int]],
        in_required: bool,
    ) -> None:
        self.canonical = canonical
        self.display = display
        self.count = count
        self.score = score
        self.spans = spans
        self.in_required = in_required


def _eligible(t: Token, stopwords: frozenset[str]) -> bool:
    w = t.lower
    return len(w) >= 3 and w.isalpha() and w not in stopwords


def extract_other_keywords(
    text: str,
    blocked: list[tuple[int, int]],
    required_ranges: list[tuple[int, int]],
    stopwords: frozenset[str],
) -> list[Keyword]:
    """blocked: spans (skills, title, ignored sections) that cannot host a keyword."""

    def is_blocked(s: int, e: int) -> bool:
        return any(s < be and e > bs for bs, be in blocked)

    def in_req(s: int) -> bool:
        return any(rs <= s < re_ for rs, re_ in required_ranges)

    tokens = tokenize(text)
    groups: defaultdict[tuple[str, ...], list[tuple[int, int, str]]] = defaultdict(list)
    for i, t in enumerate(tokens):
        if _eligible(t, stopwords) and not is_blocked(t.start, t.end):
            groups[(stem(t.lower),)].append((t.start, t.end, t.lower))
        if i + 1 < len(tokens):
            u = tokens[i + 1]
            if (
                _eligible(t, stopwords)
                and _eligible(u, stopwords)
                and stem(t.lower) != stem(u.lower)
                and not is_blocked(t.start, u.end)
                and not text[t.end : u.start].strip(" ")
            ):
                key2 = (stem(t.lower), stem(u.lower))
                groups[key2].append((t.start, u.end, f"{t.lower} {u.lower}"))
    kept: dict[tuple[str, ...], Keyword] = {}
    for key, occ in groups.items():
        if len(occ) < 2:
            continue
        req = any(in_req(s) for s, _, _ in occ)
        score = len(occ) * (1.5 if len(key) == 2 else 1.0) * (1.2 if req else 1.0)
        disp = Counter(f for _, _, f in occ).most_common(1)[0][0]
        kept[key] = Keyword(" ".join(key), disp, len(occ), score, [(s, e) for s, e, _ in occ], req)
    bigram_spans = [sp for k, kw in kept.items() if len(k) == 2 for sp in kw.spans]
    for key in [k for k in kept if len(k) == 1]:
        spans = kept[key].spans
        if all(any(bs <= s and e <= be for bs, be in bigram_spans) for s, e in spans):
            del kept[key]
    ranked = sorted(kept.values(), key=lambda k: (-k.score, k.canonical))
    return ranked[:MAX_KEYWORDS]
