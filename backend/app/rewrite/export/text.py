"""TXT and Markdown renderers over the neutral layout (plan 16e2 / Phase 5)."""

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
        if b.kind == "entry_header":
            left = (
                f"{b.text} \u2014 {b.secondary}"
                if b.text and b.secondary
                else (b.text or b.secondary)
            )
            line = " | ".join(p for p in (left, b.right) if p)
            if line:
                out.append(line)
        elif b.kind == "bullet":
            out.append(f"- {b.text}")
        elif b.kind in ("tech_stack", "skill_group"):
            out.append(f"{b.text}: {b.secondary}" if b.secondary else b.text)
        else:
            out.append(b.text)
    return "\n".join(out) + "\n"


def to_markdown(blocks: list[Block]) -> str:
    out: list[str] = []
    prev = ""
    for b in blocks:
        t = _md(b.text)
        sec = _md(b.secondary)
        right = _md(b.right)
        if b.kind == "name":
            out += [f"# {t}", ""]
        elif b.kind == "headline":
            out.append(f"**{t}**  ")
        elif b.kind == "heading":
            out += ["", f"## {t}", ""]
        elif b.kind == "entry_header":
            if prev in ("bullet", "tech_stack"):
                out.append("")
            left_parts = [f"**{p}**" for p in (t, sec) if p]
            left = " \u2014 ".join(left_parts)
            right_fmt = f"*{right}*" if right else ""
            line = " | ".join(p for p in (left, right_fmt) if p)
            if line:
                out.append(f"{line}  ")
        elif b.kind == "bullet":
            out.append(f"- {t}")
        elif b.kind == "tech_stack":
            val = f"{t}: {sec}" if sec else t
            out.append(f"*{val}*")
        elif b.kind == "skill_group":
            if prev in ("bullet", "tech_stack"):
                out.append("")
            out.append(f"**{t}:** {sec}  " if sec else f"**{t}**  ")
        elif b.kind == "title":
            if prev in ("bullet", "tech_stack"):
                out.append("")
            out.append(f"**{t}**  ")
        elif b.kind in ("line", "contact"):
            out.append(f"{t}  ")
        else:
            if prev in ("bullet", "tech_stack"):
                out.append("")
            out.append(t + ("  " if b.kind == "dates" else ""))
        prev = b.kind
    text = "\n".join(out)
    return re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"
