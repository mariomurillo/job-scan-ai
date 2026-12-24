import { sampleRewrite } from "../../../mocks/rewriteFixtures";
import { highlightedSpanIds, isUnused, itemsUsingSpan, segmentSource } from "../provenance";

const rw = sampleRewrite();

describe("provenance", () => {
  it("an item selection highlights exactly its sources", () => {
    expect([...highlightedSpanIds({ kind: "item", id: "i2" }, rw.items)]).toEqual(["s3"]);
    expect([...highlightedSpanIds({ kind: "item", id: "i3" }, rw.items)]).toEqual(["s2"]);
    expect(highlightedSpanIds(null, rw.items).size).toBe(0);
  });

  it("a span selection highlights itself and finds the items that use it", () => {
    expect([...highlightedSpanIds({ kind: "span", id: "s2" }, rw.items)]).toEqual(["s2"]);
    expect(itemsUsingSpan(rw.items, "s3").map((i) => i.id)).toEqual(["i2"]);
    expect(itemsUsingSpan(rw.items, "s4")).toEqual([]);
  });

  it("segments the source and marks highlighted and dropped spans", () => {
    const segs = segmentSource(rw.source.text, rw.source.spans, new Set(["s3"]), new Set(["s4"]));
    const hl = segs.filter((s) => s.highlighted).map((s) => s.text);
    expect(hl).toEqual(["Wrote weekly reports for managers"]);
    expect(segs.filter((s) => s.dropped).map((s) => s.spanId)).toEqual(["s4"]);
    expect(segs.map((s) => s.text).join("")).toBe(rw.source.text);
  });

  it("skips overlapping or out-of-range spans", () => {
    const segs = segmentSource("abcdef", [{ id: "a", start: 0, end: 4, kind: "x" }, { id: "b", start: 2, end: 5, kind: "x" }, { id: "c", start: 5, end: 99, kind: "x" }], new Set(), new Set());
    expect(segs.map((s) => s.spanId)).toEqual(["a", null]);
  });

  it("flags dropped spans that nothing uses", () => {
    expect(isUnused("s4", rw.items, new Set(["s4"]))).toBe(true);
    expect(isUnused("s3", rw.items, new Set(["s4"]))).toBe(false);
  });
});
