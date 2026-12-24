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


def clean_text(raw: str) -> str:
    # Replace ligatures/quotes first: NFKC would also fold ligatures, but be explicit.
    for k, v in _LIGATURES.items():
        raw = raw.replace(k, v)
    raw = unicodedata.normalize("NFKC", raw)
    for k, v in _QUOTES.items():
        raw = raw.replace(k, v)
    raw = raw.replace("\r\n", "\n").replace("\r", "\n").replace("\t", " ")
    raw = raw.replace("\xa0", " ")
    raw = _CONTROL.sub("", raw)
    raw = _BULLET.sub("- ", raw)
    raw = re.sub(r"[ ]{2,}", " ", raw)
    raw = re.sub(r" *\n *", "\n", raw)
    raw = re.sub(r"(\w)-\n([a-z])", r"\1\2", raw)
    raw = re.sub(r"\n{3,}", "\n\n", raw)
    return raw.strip()


def count_words(text: str) -> int:
    return len(_WORD.findall(text))
