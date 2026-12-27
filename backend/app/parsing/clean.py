import re
import unicodedata

_LIGATURES = {
    "\ufb00": "ff",
    "\ufb01": "fi",
    "\ufb02": "fl",
    "\ufb03": "ffi",
    "\ufb04": "ffl",
    "\ufb05": "st",
    "\ufb06": "st",
}
_QUOTES = {
    "\u2018": "'",
    "\u2019": "'",
    "\u201a": "'",
    "\u201b": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u201e": '"',
    "\u201f": '"',
}
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u200b-\u200f\u2028\u2029\ufeff]")
_BULLET = re.compile(r"^[ \t]*[•◦▪●■–—*·▫○◆►‣⁃][ \t]*(?=\S)", re.MULTILINE)
_WORD = re.compile(r"[A-Za-z0-9][\w'+#.-]*")
_URL_WRAP_RE = re.compile(
    r"((?:https?://|www\.|(?:linkedin|github|gitlab)\.com/)\S*-)\n([A-Za-z0-9])",
    re.IGNORECASE,
)

# Subsetted serif PDF fonts (e.g. Google Docs/Skia) can emit NUL (\x00) for unmapped f-ligatures.
_NULL_LIGATURE_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?i)\b(back-o|o)\x00(c(?:e|es|er|ers|ial|ials))\b"), r"\1ffi\2"),
    (re.compile(r"(?i)\b(e|su|ine|insu)\x00(cien\w*)\b"), r"\1ffi\2"),
    (re.compile(r"(?i)\b(tra)\x00(c|cking)\b"), r"\1ffi\2"),
    (re.compile(r"(?i)\b(di)\x00(cult\w*)\b"), r"\1ffi\2"),
    (re.compile(r"(?i)\b(a)\x00(liat\w*)\b"), r"\1ffi\2"),
    (re.compile(r"(?i)\b(o)\x00(line)\b"), r"\1ff\2"),
    (re.compile(r"(?i)\b(sca)\x00(old\w*)\b"), r"\1ff\2"),
    (re.compile(r"(?i)\b(di|o|su|bu)\x00(er\w*)\b"), r"\1ff\2"),
    (re.compile(r"(?i)\b(e|a)\x00(ect\w*|ort\w*)\b"), r"\1ff\2"),
    (re.compile(r"(?i)\b(sta)\x00(?!\w)"), r"\1ff"),
    (re.compile(r"(?i)(?<!\w)(work|over|data)?\x00(ow\w*)\b"), r"\1fl\2"),
    (re.compile(r"(?i)(?<!\w)\x00(ight\w*|ex\w*|ag\w*|at\w*)\b"), r"fl\1"),
    (re.compile(r"(?i)\b(in)\x00(uenc\w*)\b"), r"\1fl\2"),
    (re.compile(r"(?i)\b(con)\x00(ict\w*)\b"), r"\1fl\2"),
    (re.compile(r"(?i)\b(re)\x00(ect\w*)\b"), r"\1fl\2"),
    (re.compile(r"(?i)\b(pro|con)\x00(l\w*|g\w*|d\w*|rm\w*)\b"), r"\1fi\2"),
    (re.compile(r"(?i)\b(speci|signi|certi|noti|arti)\x00(c\w*)\b"), r"\1fi\2"),
    (
        re.compile(
            r"(?i)\b(identi|veri|modi|quali|classi|simpli|uni)\x00(ed|er|ers|cation\w*|y)\b"
        ),
        r"\1fi\2",
    ),
    (re.compile(r"(?i)\b(bene)\x00(t\w*)\b"), r"\1fi\2"),
    (re.compile(r"(?i)\b(de|re|in)\x00(n\w*)\b"), r"\1fi\2"),
    (re.compile(r"(?i)(?<!\w)\x00(nanc\w*|rst|eld\w*|le\w*|lter\w*|x\w*|nd\w*|rm\w*)\b"), r"fi\1"),
)


def _repair_null_ligatures(raw: str) -> str:
    if "\x00" not in raw:
        return raw
    for rx, repl in _NULL_LIGATURE_RULES:
        raw = rx.sub(repl, raw)
    return raw


def clean_text(raw: str) -> str:
    # Replace ligatures/quotes first: NFKC would also fold ligatures, but be explicit.
    for k, v in _LIGATURES.items():
        raw = raw.replace(k, v)
    raw = unicodedata.normalize("NFKC", raw)
    for k, v in _QUOTES.items():
        raw = raw.replace(k, v)
    raw = raw.replace("\r\n", "\n").replace("\r", "\n").replace("\t", " ")
    raw = raw.replace("\xa0", " ")
    raw = _repair_null_ligatures(raw)
    raw = _CONTROL.sub("", raw)
    raw = _BULLET.sub("- ", raw)
    raw = re.sub(r"[ ]{2,}", " ", raw)
    raw = re.sub(r" *\n *", "\n", raw)
    while True:
        nxt = _URL_WRAP_RE.sub(r"\1\2", raw)
        if nxt == raw:
            break
        raw = nxt
    raw = re.sub(r"(\w)-\n([a-z])", r"\1\2", raw)
    raw = re.sub(r"\n{3,}", "\n\n", raw)
    return raw.strip()


def count_words(text: str) -> int:
    return len(_WORD.findall(text))
