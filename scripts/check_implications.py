"""Validate backend/app/nlp/data/implications.json and print the 2-hop closure per skill."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.nlp.implications import ImplicationDataError, load_implications  # noqa: E402


def main() -> int:
    try:
        graph = load_implications()
    except ImplicationDataError as e:
        print(f"implications.json invalid: {e}", file=sys.stderr)
        return 1
    print(f"implications {graph.version}: {len(graph.relations)} relations")
    for src, paths in graph.closure().items():
        print(f"{src}: " + "; ".join(" -> ".join(p) for p in paths))
    return 0


if __name__ == "__main__":
    sys.exit(main())
