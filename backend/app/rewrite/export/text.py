"""TXT and Markdown renderers over the neutral layout (plan 16e2)."""

import re

from app.rewrite.export.layout import Block

_MD_SPECIAL = re.compile(r"([\\`*<>\[\]])")


def _md(text: str) -> str:
    return _MD_SPECIAL.sub(r"\\\1", text)


def to_txt(blocks: list[Block]) -> str:
    out: list[str] = []
    for b in blocks:
        if b.kind == "heading" and out:
            out.append("")
        out.append(("- " if b.kind == "bullet" else "") + b.text)
    return "\n".join(out) + "\n"


def to_markdown(blocks: list[Block]) -> str:
    out: list[str] = []
    prev = ""
    for b in blocks:
        t = _md(b.text)
        if b.kind == "name":
            out += [f"# {t}", ""]
        elif b.kind == "heading":
            out += ["", f"## {t}", ""]
        elif b.kind == "bullet":
            out.append(f"- {t}")
        elif b.kind == "title":
            if prev == "bullet":
                out.append("")
            out += [f"**{t}**  "]
        elif b.kind in ("line", "contact"):
            out.append(f"{t}  ")
        else:
            if prev == "bullet":
                out.append("")
            out.append(t + ("  " if b.kind == "dates" else ""))
        prev = b.kind
    text = "\n".join(out)
    return re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"
