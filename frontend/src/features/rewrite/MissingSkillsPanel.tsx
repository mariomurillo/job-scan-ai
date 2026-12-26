import type { FactsLimit, Gap, ImpliedSkill, UserFact } from "../../api/rewriteTypes";
import Button from "../../components/Button";
import { strings } from "../../strings";
import FactsLimitNotice from "./FactsLimitNotice";

interface Props {
  rid: string;
  gaps: Gap[];
  implied: ImpliedSkill[];
  facts: UserFact[];
  limit: FactsLimit;
  hasEntries: boolean;
  disabled: boolean;
  onHave: (g: Gap) => void;
}

const byOrder = (a: Gap, b: Gap) =>
  Number(b.required) - Number(a.required) || b.importance - a.importance || a.display.localeCompare(b.display);

export default function MissingSkillsPanel({ rid, gaps, implied, facts, limit, hasEntries, disabled, onHave }: Props) {
  const t = strings.rewrite.missing;
  const r = strings.rewrite.review;
  const rejected = new Map(implied.filter((i) => i.status === "rejected").map((i) => [i.canonical, i]));
  const atLimit = facts.length >= limit.current;
  const groups = [
    { key: "hard", title: t.hard, items: gaps.filter((g) => g.category === "hard").sort(byOrder) },
    { key: "soft", title: t.soft, items: gaps.filter((g) => g.category === "soft").sort(byOrder) },
    { key: "other", title: t.other, items: gaps.filter((g) => g.category !== "hard" && g.category !== "soft").sort(byOrder) },
  ].filter((g) => g.items.length > 0);
  return (
    <section id="missing-skills" tabIndex={-1} aria-labelledby="missing-title">
      <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 8 }}>
        <h2 id="missing-title" style={{ fontSize: 18 }}>{t.title}</h2>
        <span role="status" aria-live="polite">{t.count(facts.length, limit.current)}</span>
      </div>
      <FactsLimitNotice rid={rid} limit={limit} count={facts.length} disabled={disabled} idPrefix="panel-limit" />
      <p>{t.intro}</p>
      {!hasEntries && <p role="note">{t.noEntries}</p>}
      {gaps.length === 0 && <p>{r.noGaps}</p>}
      {groups.map((grp) => (
        <div key={grp.key}>
          <h3 id={`missing-${grp.key}`} style={{ fontSize: 16 }}>{grp.title(grp.items.length)}</h3>
          {grp.key === "other" && <p>{r.gapKeyword}</p>}
          <ul aria-labelledby={`missing-${grp.key}`} style={{ padding: 0 }}>
            {grp.items.map((g) => {
              const rj = rejected.get(g.canonical);
              const canAdd = grp.key !== "other" && g.allowed_targets.length > 0;
              return (
                <li key={g.canonical} data-gap={g.canonical} style={{ listStyle: "none", marginBottom: 8 }}>
                  <strong>{g.display}</strong> {g.required && <em>{t.required}</em>}
                  {g.related_to.length > 0 && <div>{r.gapRelated(g.related_to.join(", "))}</div>}
                  {rj && <div>{r.rejectedImplied(rj.evidence.anchor ?? rj.evidence.chain[0]?.source ?? "")}</div>}
                  {canAdd && (
                    <Button aria-label={t.haveFor(g.display)} disabled={disabled || !hasEntries || atLimit} onClick={() => onHave(g)}>
                      {t.have}
                    </Button>
                  )}
                  {!canAdd && grp.key !== "other" && <div>{t.notConfirmable}</div>}
                </li>
              );
            })}
          </ul>
        </div>
      ))}
      <p>{t.jobNotListed}</p>
    </section>
  );
}
