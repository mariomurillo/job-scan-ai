import re
import unicodedata

_BULLETS = "•◦▪▫●○■□►▶–—‣⁃∙·*"
_BULLET_RE = re.compile(rf"(?m)^[ \t]*[{re.escape(_BULLETS)}][ \t]*")
_QUOTES = {
    "\u2018": "'",
    "\u2019": "'",
    "\u201a": "'",
    "\u201b": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u201e": '"',
    "\u00b4": "'",
    "`": "'",
}


def normalize_text(text: str) -> str:
    """NFKC, straight quotes, bullets to '- ', collapsed whitespace. Case is preserved."""
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\xa0", " ")
    for k, v in _QUOTES.items():
        text = text.replace(k, v)
    text = _BULLET_RE.sub("- ", text)
    text = re.sub(r"[ \t\f\v]+", " ", text)
    text = re.sub(r" ?\n ?", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()
