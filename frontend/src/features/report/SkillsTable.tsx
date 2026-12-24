import { useState } from "react";
import type { ReactNode } from "react";
import type { SkillCategory, SkillMatch } from "../../api/types";
import { usePatchScan } from "../../api/hooks";
import Card from "../../components/Card";
import ErrorBanner from "../../components/ErrorBanner";
import { strings } from "../../strings";
import { countActive, countFound, sortSkills } from "./selectors";
import type { SkillSort } from "./selectors";
import SkillRow from "./SkillRow";

type Filter = "all" | "missing" | "matched";
type Props = {
  scanId: string;
  category: SkillCategory;
  title: string;
  badge?: ReactNode;
  skills: SkillMatch[];
  excludedSkills: string[];
  onOpen: (s: SkillMatch) => void;
};

export default function SkillsTable({ scanId, category, title, badge, skills, excludedSkills, onOpen }: Props) {
  const t = strings.report;
  const patch = usePatchScan();
  const [filter, setFilter] = useState<Filter>("all");
  const [sort, setSort] = useState<{ by: SkillSort; dir: 1 | -1 }>({ by: "default", dir: 1 });
  const [optimistic, setOptimistic] = useState<Record<string, boolean>>({});
  const [failed, setFailed] = useState(false);

  const view = skills.map((s) => (s.canonical in optimistic ? { ...s, excluded: optimistic[s.canonical]! } : s));
  const filtered = view.filter((s) => s.excluded || filter === "all" || (filter === "missing" ? !s.matched : s.matched));
  const rows = sortSkills(filtered, sort.by, sort.dir);

  const toggle = (s: SkillMatch) => {
    const next = !s.excluded;
    const base = excludedSkills.filter((c) => c !== s.canonical);
    const list = next ? [...base, s.canonical] : base;
    setFailed(false);
    setOptimistic((o) => ({ ...o, [s.canonical]: next }));
    patch.mutate(
      { id: scanId, body: { excluded_skills: list } },
      {
        onError: () => setFailed(true),
        onSettled: () =>
          setOptimistic((o) => {
            const rest = { ...o };
            delete rest[s.canonical];
            return rest;
          }),
      },
    );
  };

  const head = (by: SkillSort, label: string) => (
    <th
      scope="col"
      aria-sort={sort.by === by ? (sort.dir === 1 ? "ascending" : "descending") : "none"}
      style={{ textAlign: "left" }}
    >
      <button
        type="button"
        style={{ all: "unset", cursor: "pointer", fontWeight: 700 }}
        onClick={() => setSort((p) => ({ by, dir: p.by === by && p.dir === 1 ? -1 : 1 }))}
      >
        {label}
      </button>
    </th>
  );

  const total = countActive(view);
  return (
    <div id={category === "other" ? undefined : `section-${category === "hard" ? "hard_skills" : "soft_skills"}`}>
      <Card title={title} badge={badge}>
        {failed && <ErrorBanner message={t.actionFailed} />}
        {skills.length === 0 ? (
          <p>{t.noSkills(t.skillNames[category])}</p>
        ) : (
          <>
            <div style={{ display: "flex", justifyContent: "space-between", margin: "var(--space-2) 0" }}>
              <span>{t.found(countFound(view), total)}</span>
              <select aria-label={t.filterLabel} value={filter} onChange={(e) => setFilter(e.target.value as Filter)}>
                <option value="all">{t.filterAll}</option>
                <option value="missing">{t.filterMissing}</option>
                <option value="matched">{t.filterMatched}</option>
              </select>
            </div>
            {category === "other" && <p style={{ color: "var(--color-muted)", margin: 0 }}>{t.otherNote}</p>}
            <table style={{ width: "100%", borderCollapse: "collapse" }}>
              <thead>
                <tr>
                  {head("skill", t.colSkill)}
                  {head("resume", t.colResume)}
                  {head("job", t.colJob)}
                  <th scope="col" style={{ textAlign: "left" }}>{t.colAction}</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((s) => (
                  <SkillRow key={s.canonical} skill={s} onOpen={onOpen} onToggle={toggle} />
                ))}
              </tbody>
            </table>
          </>
        )}
      </Card>
    </div>
  );
}
