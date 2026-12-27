#!/usr/bin/env python3
"""Build the SQLite context index (.agents/context/context.db) schema v2 and run guardrails."""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

SCHEMA_VERSION = "2"

SCAN_AREAS: list[tuple[str, str, str]] = [
    ("backend", "backend/app", "*.py"),
    ("backend", "backend/tests", "*.py"),
    ("frontend", "frontend/src", "*.ts*"),
    ("e2e", "e2e/tests", "*.ts"),
    ("scripts", "scripts", "*"),
    ("specs", ".agents/docs/specs", "*.md"),
    ("specs", ".agents/specs", "*.md"),
    ("docs", ".agents/docs", "*.md"),
    ("decisions", ".agents/decisions", "*.md"),
    ("skills", ".agents/skills", "SKILL.md"),
    ("plans", ".agents/plans", "*.md"),
    ("context", ".agents/runbooks", "*.md"),
    ("history", ".agents/history", "*.md"),
]

EXPLICIT_CONTEXT_FILES: list[str] = [
    "context.md",
    ".agents/README.md",
    ".agents/context/README.md",
]

SKIP_DIRS = {"__pycache__", ".git", "node_modules", ".venv", ".pytest_cache"}
SKIP_SUFFIXES = {".pyc", ".pyo", ".db", ".sqlite", ".sqlite3", ".tmp"}

ROUTE_RE = re.compile(
    r'@\w*router\.(get|post|put|patch|delete)\(\s*["\']([^"\']+)["\']'
)
PY_CLASS_RE = re.compile(r"^class\s+([A-Za-z_][A-Za-z0-9_]*)", re.MULTILINE)
PY_DEF_RE = re.compile(r"^(async\s+)?def\s+([A-Za-z_][A-Za-z0-9_]*)", re.MULTILINE)
TS_EXPORT_RE = re.compile(
    r"^\s*export\s+(?:default\s+)?(?:async\s+)?"
    r"(?:function|const|let|var|class|interface|type|enum)\s+([A-Za-z_][A-Za-z0-9_]*)",
    re.MULTILINE,
)
MD_HEADING_RE = re.compile(r"^#\s+(.+?)\s*$")
MD_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
CODE_FENCE_RE = re.compile(r"```.*?```", re.DOTALL)
INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
ADR_CODE_RE = re.compile(r"^(ADR-\d+|[A-Za-z]+-\d+)", re.IGNORECASE)

EPHEMERAL_PHRASES = ("sin commitear", "esta sesión", "debug_*.py")

BUDGETS: list[tuple[str, int, int]] = [
    ("context.md", 70, 4500),
    (".agents/README.md", 60, 2500),
    (".agents/decisions/INDEX.md", 50, 3000),
    (".agents/context/README.md", 60, 2500),
    (".agents/history/INDEX.md", 60, 3500),
]
DECISION_BUDGET = (60, 3500)
SKILL_BUDGET = (50, 2500)

LINK_EXCLUDED_PREFIXES = (
    ".agents/plans/archive/",
    ".agents/plans/superseded/",
    ".agents/plans/optional/",
    ".agents/history/",
)


def _collapse(text: str, limit: int = 240) -> str:
    cleaned = " ".join(text.split())
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 1].rstrip() + "…"


def _read_first_line(path: Path) -> str:
    try:
        with path.open("r", encoding="utf-8", errors="ignore") as fh:
            return fh.readline()
    except OSError:
        return ""


def kind_for(path: Path, first_line: str | None = None) -> str:
    name = path.name
    if name.endswith(".db.tmp") or path.suffix.lower() in SKIP_SUFFIXES:
        return "other"
    suffix = path.suffix.lower()
    if suffix == ".py":
        return "python"
    if suffix in {".ts", ".tsx"}:
        return "typescript"
    if suffix == ".md":
        return "markdown"
    if suffix == ".sh":
        return "script"
    if suffix == ".json":
        return "json"
    line = first_line if first_line is not None else _read_first_line(path)
    if line.startswith("#!"):
        return "script"
    return "other"


def _is_test_file(area: str, rel_posix: str, path: Path) -> int:
    if rel_posix.startswith("backend/tests/") or rel_posix.startswith("e2e/tests/"):
        return 1
    if area == "frontend":
        if ".test." in path.name or ".spec." in path.name or "mocks" in path.parts:
            return 1
    return 0


def _parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    if not text.startswith("---\n") and not text.startswith("---\r\n"):
        return {}, text
    lines = text.splitlines()
    end_idx = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        return {}, text
    meta: dict[str, str] = {}
    for line in lines[1:end_idx]:
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        k = key.strip().lower()
        v = value.strip().strip('"').strip("'")
        if k:
            meta[k] = v
    body = "\n".join(lines[end_idx + 1 :])
    return meta, body


def _infer_status(rel_posix: str, frontmatter: dict[str, str]) -> str:
    fm_status = frontmatter.get("status", "").strip().lower()
    if fm_status:
        return fm_status
    if rel_posix.startswith(".agents/plans/archive/") or rel_posix.startswith(
        ".agents/history/"
    ):
        return "archived"
    if rel_posix.startswith(".agents/plans/superseded/"):
        return "superseded"
    if rel_posix.startswith(".agents/plans/optional/"):
        return "optional"
    return "active"


def _extract_python(text: str, is_test: int) -> tuple[str, list[tuple[str, str]]]:
    symbols: list[tuple[str, str]] = []
    summary = ""
    try:
        tree = ast.parse(text)
        doc = ast.get_docstring(tree)
        if doc:
            summary = _collapse(doc.strip().split("\n\n", 1)[0])
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                symbols.append((node.name, "class"))
            elif isinstance(node, ast.FunctionDef):
                symbols.append((node.name, "def"))
            elif isinstance(node, ast.AsyncFunctionDef):
                symbols.append((node.name, "async_def"))
    except SyntaxError:
        for match in PY_CLASS_RE.finditer(text):
            symbols.append((match.group(1), "class"))
        for match in PY_DEF_RE.finditer(text):
            sym_kind = "async_def" if match.group(1) else "def"
            symbols.append((match.group(2), sym_kind))
    if not is_test:
        for match in ROUTE_RE.finditer(text):
            symbols.append((f"{match.group(1).upper()} {match.group(2)}", "route"))
    if not summary:
        for line in text.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#!"):
                continue
            if stripped.startswith("#"):
                summary = _collapse(stripped.lstrip("#").strip())
                break
            summary = _collapse(stripped)
            break
    return summary, symbols


def _ts_head_comment(text: str) -> str:
    stripped = text.lstrip()
    if stripped.startswith("/*"):
        end = stripped.find("*/")
        if end != -1:
            block = stripped[2:end]
            cleaned = " ".join(
                line.strip().lstrip("*").strip()
                for line in block.splitlines()
                if line.strip().lstrip("*").strip()
            )
            if cleaned:
                return _collapse(cleaned)
    comments: list[str] = []
    for line in text.splitlines():
        s = line.strip()
        if not s:
            if comments:
                break
            continue
        if s.startswith("//"):
            part = s.lstrip("/").strip()
            if part:
                comments.append(part)
            continue
        break
    return _collapse(" ".join(comments)) if comments else ""


def _extract_typescript(text: str) -> tuple[str, list[tuple[str, str]]]:
    summary = _ts_head_comment(text)
    if not summary:
        for line in text.splitlines():
            s = line.strip()
            if not s or s.startswith("import ") or s.startswith('"use '):
                continue
            summary = _collapse(s)
            break
    symbols = [(m.group(1), "export") for m in TS_EXPORT_RE.finditer(text)]
    return summary, symbols


def _extract_script(text: str, is_test: int) -> tuple[str, list[tuple[str, str]]]:
    lines = text.splitlines()
    first = lines[0] if lines else ""
    if "python" in first.lower():
        return _extract_python(text, is_test)
    comments: list[str] = []
    for line in lines:
        s = line.strip()
        if not s or s.startswith("#!"):
            continue
        if s.startswith("set -"):
            continue
        if s.startswith("#"):
            part = s.lstrip("#").strip()
            if part:
                comments.append(part)
                if len(comments) >= 3:
                    break
            continue
        break
    summary = _collapse(" ".join(comments)) if comments else ""
    return summary, []


def _extract_markdown(text: str) -> tuple[str, str, dict[str, str]]:
    frontmatter, body = _parse_frontmatter(text)
    title = ""
    summary = ""
    in_fence = False
    para_lines: list[str] = []
    for raw in body.splitlines():
        s = raw.strip()
        if s.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if not title:
            m = MD_HEADING_RE.match(s)
            if m:
                title = m.group(1).strip()
                continue
        if not s:
            if para_lines and not summary:
                summary = _collapse(" ".join(para_lines))
                break
            continue
        if s.startswith("#") or s.startswith("---") or s.startswith("|"):
            if para_lines and not summary:
                summary = _collapse(" ".join(para_lines))
                break
            continue
        para_lines.append(s)
    if not summary and para_lines:
        summary = _collapse(" ".join(para_lines))
    return title, summary, frontmatter


def _extract_json(text: str) -> str:
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return ""
    if isinstance(data, dict):
        keys = ", ".join(list(data.keys())[:8])
        return _collapse(f"JSON object ({keys})")
    if isinstance(data, list):
        return f"JSON array ({len(data)} items)"
    return ""


def _collect_files(root: Path) -> list[tuple[str, str, Path]]:
    seen: set[str] = set()
    collected: list[tuple[str, str, Path]] = []

    for area, rel_dir, pattern in SCAN_AREAS:
        base = root / rel_dir
        if not base.exists():
            continue
        for candidate in sorted(base.rglob(pattern)):
            if not candidate.is_file():
                continue
            if any(part in SKIP_DIRS for part in candidate.parts):
                continue
            rel_posix = candidate.relative_to(root).as_posix()
            if rel_posix in seen:
                continue
            if kind_for(candidate) == "other":
                continue
            seen.add(rel_posix)
            collected.append((area, rel_posix, candidate))

    for rel_file in EXPLICIT_CONTEXT_FILES:
        path = root / rel_file
        if not path.is_file():
            continue
        if rel_file in seen:
            continue
        if kind_for(path) == "other":
            continue
        seen.add(rel_file)
        collected.append(("context", rel_file, path))

    collected.sort(key=lambda item: item[1])
    return collected


def _create_schema(conn: sqlite3.Connection) -> None:
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.executescript(
        """
        CREATE TABLE meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );

        CREATE TABLE files (
            id INTEGER PRIMARY KEY,
            area TEXT NOT NULL,
            path TEXT NOT NULL UNIQUE,
            kind TEXT NOT NULL,
            lines INTEGER NOT NULL,
            bytes INTEGER NOT NULL,
            est_tokens INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'active',
            is_test INTEGER NOT NULL DEFAULT 0,
            summary TEXT NOT NULL
        );

        CREATE TABLE symbols (
            id INTEGER PRIMARY KEY,
            file_id INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
            name TEXT NOT NULL,
            kind TEXT NOT NULL
        );

        CREATE TABLE topics (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL UNIQUE,
            description TEXT NOT NULL,
            files TEXT NOT NULL
        );

        CREATE TABLE decisions (
            id INTEGER PRIMARY KEY,
            code TEXT NOT NULL UNIQUE,
            path TEXT NOT NULL UNIQUE,
            status TEXT NOT NULL,
            updated TEXT NOT NULL,
            title TEXT NOT NULL,
            summary TEXT NOT NULL
        );

        CREATE VIRTUAL TABLE search_idx USING fts5(
            entity_type,
            ref,
            title,
            body,
            tokenize='unicode61'
        );

        CREATE INDEX idx_symbols_file ON symbols(file_id);
        CREATE INDEX idx_files_area ON files(area);
        CREATE INDEX idx_files_status_test ON files(status, is_test);
        """
    )


def _load_topics(root: Path) -> list[dict]:
    topics_path = root / ".agents" / "context" / "topics.json"
    if not topics_path.is_file():
        return []
    raw = json.loads(topics_path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError(f"{topics_path} must contain a JSON array")
    return raw


def build_index(root: Path) -> Path:
    t0 = time.perf_counter()
    db_path = root / ".agents" / "context" / "context.db"
    tmp_path = db_path.with_name("context.db.tmp")
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if tmp_path.exists():
        tmp_path.unlink()

    conn: sqlite3.Connection | None = None
    try:
        conn = sqlite3.connect(str(tmp_path))
        _create_schema(conn)

        file_count = 0
        symbol_count = 0
        decision_count = 0
        seen_decision_codes: set[str] = set()

        for area, rel_posix, path in _collect_files(root):
            raw_bytes = path.read_bytes()
            text = raw_bytes.decode("utf-8", errors="ignore")
            first_line = text.splitlines()[0] if text else ""
            kind = kind_for(path, first_line)
            if kind == "other":
                continue

            byte_count = len(raw_bytes)
            line_count = len(text.splitlines())
            est_tokens = max(1, (byte_count + 3) // 4)
            is_test = _is_test_file(area, rel_posix, path)

            symbols: list[tuple[str, str]] = []
            frontmatter: dict[str, str] = {}
            md_title = ""
            md_body_summary = ""
            summary = ""

            if kind == "python":
                summary, symbols = _extract_python(text, is_test)
            elif kind == "typescript":
                summary, symbols = _extract_typescript(text)
            elif kind == "script":
                summary, symbols = _extract_script(text, is_test)
            elif kind == "markdown":
                md_title, md_body_summary, frontmatter = _extract_markdown(text)
                summary = md_title or md_body_summary
            elif kind == "json":
                summary = _extract_json(text)

            status = _infer_status(rel_posix, frontmatter)

            cur = conn.execute(
                """
                INSERT INTO files (area, path, kind, lines, bytes, est_tokens, status, is_test, summary)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    area,
                    rel_posix,
                    kind,
                    line_count,
                    byte_count,
                    est_tokens,
                    status,
                    is_test,
                    summary,
                ),
            )
            file_id = int(cur.lastrowid)
            file_count += 1

            if symbols:
                conn.executemany(
                    "INSERT INTO symbols (file_id, name, kind) VALUES (?, ?, ?)",
                    [(file_id, name, skind) for name, skind in symbols],
                )
                symbol_count += len(symbols)

            sym_blob = " ".join(name for name, _ in symbols)
            conn.execute(
                "INSERT INTO search_idx (entity_type, ref, title, body) VALUES (?, ?, ?, ?)",
                ("file", rel_posix, path.name, f"{rel_posix} {summary} {sym_blob}"),
            )

            if (
                rel_posix.startswith(".agents/decisions/")
                and rel_posix.endswith(".md")
                and path.name != "INDEX.md"
            ):
                fm_code = frontmatter.get("code") or frontmatter.get("id") or ""
                if fm_code:
                    code = fm_code.strip().upper()
                else:
                    match = ADR_CODE_RE.match(path.stem)
                    code = match.group(1).upper() if match else path.stem.upper()
                if code in seen_decision_codes:
                    code = path.stem.upper()
                seen_decision_codes.add(code)
                updated = frontmatter.get("updated", "")
                dec_title = md_title or path.stem
                dec_summary = md_body_summary or dec_title
                conn.execute(
                    """
                    INSERT INTO decisions (code, path, status, updated, title, summary)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (code, rel_posix, status, updated, dec_title, dec_summary),
                )
                conn.execute(
                    "INSERT INTO search_idx (entity_type, ref, title, body) VALUES (?, ?, ?, ?)",
                    (
                        "decision",
                        code,
                        dec_title,
                        f"{code} {status} {dec_summary} {rel_posix}",
                    ),
                )
                decision_count += 1

        topics = _load_topics(root)
        topic_count = 0
        for item in topics:
            name = str(item["name"]).strip()
            description = str(item.get("description", "")).strip()
            files_list = [str(p) for p in item.get("files", [])]
            conn.execute(
                "INSERT INTO topics (name, description, files) VALUES (?, ?, ?)",
                (name, description, json.dumps(files_list)),
            )
            conn.execute(
                "INSERT INTO search_idx (entity_type, ref, title, body) VALUES (?, ?, ?, ?)",
                ("topic", name, name, f"{description} {' '.join(files_list)}"),
            )
            topic_count += 1

        duration_ms = int((time.perf_counter() - t0) * 1000)
        generated_at = datetime.now(timezone.utc).isoformat()
        meta_rows = [
            ("generated_at", generated_at),
            ("root", str(root)),
            ("generator", "scripts/build_context_index.py"),
            ("schema_version", SCHEMA_VERSION),
            ("file_count", str(file_count)),
            ("symbol_count", str(symbol_count)),
            ("decision_count", str(decision_count)),
            ("topic_count", str(topic_count)),
            ("duration_ms", str(duration_ms)),
        ]
        conn.executemany("INSERT INTO meta (key, value) VALUES (?, ?)", meta_rows)
        conn.commit()
        conn.close()
        conn = None

        os.replace(tmp_path, db_path)
        return db_path
    except Exception:
        if conn is not None:
            conn.close()
        if tmp_path.exists():
            tmp_path.unlink()
        raise


def _check_budget(
    issues: list[str], root: Path, path: Path, max_lines: int, max_bytes: int
) -> None:
    if not path.is_file():
        return
    raw = path.read_bytes()
    text = raw.decode("utf-8", errors="ignore")
    lines = len(text.splitlines())
    size = len(raw)
    rel = path.relative_to(root).as_posix()
    if lines > max_lines:
        issues.append(f"budget lines exceeded: {rel} has {lines} lines (max {max_lines})")
    if size > max_bytes:
        issues.append(f"budget bytes exceeded: {rel} has {size} bytes (max {max_bytes})")


def _strip_code(text: str) -> str:
    without_fences = CODE_FENCE_RE.sub("", text)
    return INLINE_CODE_RE.sub("", without_fences)


def run_checks(root: Path) -> list[str]:
    issues: list[str] = []

    # 1. Hard budgets
    for rel, max_lines, max_bytes in BUDGETS:
        _check_budget(issues, root, root / rel, max_lines, max_bytes)

    decisions_dir = root / ".agents" / "decisions"
    if decisions_dir.is_dir():
        for dec in sorted(decisions_dir.glob("*.md")):
            if dec.name == "INDEX.md":
                continue
            _check_budget(issues, root, dec, *DECISION_BUDGET)

    skills_dir = root / ".agents" / "skills"
    if skills_dir.is_dir():
        for skill in sorted(skills_dir.glob("*/SKILL.md")):
            _check_budget(issues, root, skill, *SKILL_BUDGET)

    # 2. topics.json path existence
    topics_path = root / ".agents" / "context" / "topics.json"
    if topics_path.is_file():
        try:
            topics = json.loads(topics_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            issues.append(f"invalid topics.json: {exc}")
            topics = []
        for entry in topics:
            name = entry.get("name", "<unnamed>")
            for p in entry.get("files", []):
                if not (root / p).exists():
                    issues.append(f"topic '{name}' references missing path: {p}")

    # 3. Relative markdown links in context.md and .agents/**/*.md
    md_files: list[Path] = []
    root_context = root / "context.md"
    if root_context.is_file():
        md_files.append(root_context)
    agents_dir = root / ".agents"
    if agents_dir.is_dir():
        for md in sorted(agents_dir.rglob("*.md")):
            rel = md.relative_to(root).as_posix()
            if rel != ".agents/history/INDEX.md" and any(
                rel.startswith(prefix) for prefix in LINK_EXCLUDED_PREFIXES
            ):
                continue
            md_files.append(md)

    for md in md_files:
        text = _strip_code(md.read_text(encoding="utf-8", errors="ignore"))
        rel = md.relative_to(root).as_posix()
        for match in MD_LINK_RE.finditer(text):
            raw_target = match.group(1).strip()
            if not raw_target:
                continue
            if raw_target.startswith("<") and ">" in raw_target:
                raw_target = raw_target[1 : raw_target.index(">")]
            else:
                raw_target = raw_target.split()[0]
            lower = raw_target.lower()
            if lower.startswith(("http://", "https://", "mailto:", "file://", "#")):
                continue
            target = raw_target.split("#", 1)[0].strip()
            if not target:
                continue
            resolved = (md.parent / target).resolve()
            if not resolved.exists():
                issues.append(f"broken relative link in {rel}: {raw_target}")

    # 4. Ephemeral-state phrases in context.md
    if root_context.is_file():
        ctx_lower = root_context.read_text(encoding="utf-8", errors="ignore").lower()
        for phrase in EPHEMERAL_PHRASES:
            if phrase in ctx_lower:
                issues.append(f"ephemeral phrase in context.md: '{phrase}'")

    # 5. No specs outside .agents/ (docs/specs/)
    legacy_specs = root / "docs" / "specs"
    if legacy_specs.is_dir():
        for md in sorted(legacy_specs.rglob("*.md")):
            rel = md.relative_to(root).as_posix()
            issues.append(
                f"spec outside .agents/: {rel} (move to .agents/specs/ or .agents/history/specs/)"
            )

    # 6. Every file in .agents/history/ must be indexed in .agents/history/INDEX.md
    history_dir = root / ".agents" / "history"
    history_index = history_dir / "INDEX.md"
    if history_dir.is_dir() and history_index.is_file():
        index_text = history_index.read_text(encoding="utf-8", errors="ignore")
        for md in sorted(history_dir.rglob("*.md")):
            if md == history_index:
                continue
            rel_in_history = md.relative_to(history_dir).as_posix()
            if rel_in_history not in index_text:
                issues.append(
                    f"orphan file in .agents/history/ missing from INDEX.md: {rel_in_history}"
                )

    return issues


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build .agents/context/context.db (schema v2) and optionally run guardrails."
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="Repository root directory (default: auto-detected).",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Run context budget, link, topic, and hygiene checks after building.",
    )
    parser.add_argument(
        "--warn-only",
        action="store_true",
        help="With --check, print warnings and exit 0 instead of 1.",
    )
    args = parser.parse_args()
    root = args.root.resolve()

    db_path = build_index(root)
    print(f"Built {db_path.relative_to(root).as_posix()} (schema v{SCHEMA_VERSION})")

    if args.check:
        issues = run_checks(root)
        for issue in issues:
            print(f"CONTEXT CHECK WARN: {issue}")
        if issues and not args.warn_only:
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
