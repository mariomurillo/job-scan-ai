import { useEffect, useRef } from "react";
import type { DraftItem, SourceSpanOut } from "../../api/rewriteTypes";
import { strings } from "../../strings";
import { highlightedSpanIds, isUnused, segmentSource, type Selection } from "./provenance";

interface Props {
  text: string;
  spans: SourceSpanOut[];
  items: DraftItem[];
  dropped: string[];
  selection: Selection;
  onSelect: (s: Selection) => void;
}

export default function SourcePane({ text, spans, items, dropped, selection, onSelect }: Props) {
  const hl = highlightedSpanIds(selection, items);
  const drop = new Set(dropped);
  const segs = segmentSource(text, spans, hl, drop);
  const first = useRef<HTMLElement | null>(null);
  useEffect(() => {
    if (selection?.kind === "item") first.current?.scrollIntoView?.({ block: "nearest" });
  }, [selection]);
  let seen = false;
  return (
    <pre style={{ whiteSpace: "pre-wrap", fontFamily: "inherit", margin: 0, overflow: "auto", maxHeight: "70vh" }}>
      {segs.map((s, i) => {
        if (!s.spanId) return <span key={i}>{s.text}</span>;
        const id = s.spanId;
        const unused = isUnused(id, items, drop);
        const setRef = s.highlighted && !seen ? ((seen = true), (el: HTMLElement | null) => (first.current = el)) : undefined;
        const Tag = s.dropped ? "del" : s.highlighted ? "mark" : "span";
        return (
          <Tag
            key={i}
            ref={setRef}
            role="button"
            tabIndex={0}
            data-span-id={id}
            data-highlighted={s.highlighted ? "true" : undefined}
            title={unused ? strings.rewrite.notUsed : undefined}
            onClick={() => onSelect({ kind: "span", id })}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                onSelect({ kind: "span", id });
              }
            }}
            style={s.highlighted ? { outline: "2px solid var(--color-primary)" } : { cursor: "pointer" }}
          >
            {s.text}
          </Tag>
        );
      })}
    </pre>
  );
}
