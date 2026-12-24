import { forwardRef } from "react";
import { buildSegments } from "./highlight";

type Props = { text: string; spans: [number, number][]; activeIndex: number };

/** Marks are numbered in order; the segment list is built from merged spans, so the
 *  active index refers to the merged highlight sequence. */
const HighlightedText = forwardRef<HTMLPreElement, Props>(function HighlightedText({ text, spans, activeIndex }, ref) {
  const segs = buildSegments(text, spans);
  let n = -1;
  return (
    <pre
      ref={ref}
      style={{ whiteSpace: "pre-wrap", fontFamily: "inherit", margin: 0, overflow: "auto", maxHeight: "60vh" }}
    >
      {segs.map((s, i) => {
        if (!s.highlighted) return <span key={i}>{s.text}</span>;
        n += 1;
        return (
          <mark key={i} data-active={n === activeIndex ? "true" : undefined} style={n === activeIndex ? { outline: "2px solid var(--color-primary)" } : undefined}>
            {s.text}
          </mark>
        );
      })}
    </pre>
  );
});
export default HighlightedText;
