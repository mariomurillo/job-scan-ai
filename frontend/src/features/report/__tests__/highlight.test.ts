import { buildSegments } from "../highlight";
import { countMissing, skillsByCategory, sortSkills } from "../selectors";
import { sampleReport } from "../../../mocks/fixtures";

describe("buildSegments", () => {
  it("merges overlapping spans", () => {
    expect(buildSegments("abcdef", [[1, 3], [2, 4]])).toEqual([
      { text: "a", highlighted: false },
      { text: "bcd", highlighted: true },
      { text: "ef", highlighted: false },
    ]);
  });
  it("clips and ignores bad spans", () => {
    expect(buildSegments("abc", [[-5, 1], [2, 99], [2, 2], [3, 1]])).toEqual([
      { text: "a", highlighted: true },
      { text: "b", highlighted: false },
      { text: "c", highlighted: true },
    ]);
  });
  it("empty spans give one segment", () => {
    expect(buildSegments("abc", [])).toEqual([{ text: "abc", highlighted: false }]);
  });
});

describe("selectors", () => {
  it("filters, counts and sorts", () => {
    const hard = skillsByCategory(sampleReport, "hard");
    expect(hard.every((s) => s.category === "hard")).toBe(true);
    expect(countMissing(hard)).toBe(hard.filter((s) => !s.matched).length);
    const sorted = sortSkills(hard);
    const firstMatched = sorted.findIndex((s) => s.matched);
    expect(sorted.slice(0, firstMatched).every((s) => !s.matched)).toBe(true);
  });
});
