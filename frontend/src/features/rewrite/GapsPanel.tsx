import type { Gap, ImpliedSkill } from "../../api/rewriteTypes";
import Button from "../../components/Button";
import { strings } from "../../strings";

interface Props {
  gaps: Gap[];
  implied: ImpliedSkill[];
  disabled: boolean;
  onHave: (g: Gap) => void;
}

export default function GapsPanel({ gaps, implied, disabled, onHave }: Props) {
  const t = strings.rewrite.review;
  const sorted = [...gaps].sort((a, b) => b.importance - a.importance);
  const rejected = new Map(implied.filter((i) => i.status === "rejected").map((i) => [i.canonical, i]));
  return (
    <section aria-label={t.gapsTitle}>
      <h2 style={{ fontSize: 18 }}>{t.gapsTitle}</h2>
      <p>{t.gapsIntro}</p>
      {sorted.length === 0 && <p>{t.noGaps}</p>}
      <ul style={{ padding: 0 }}>
        {sorted.map((g) => {
          const rj = rejected.get(g.canonical);
          return (
            <li key={g.canonical} data-gap={g.canonical} style={{ listStyle: "none", marginBottom: 8 }}>
              <strong>{g.display}</strong>
              {g.related_to.length > 0 && <div>{t.gapRelated(g.related_to.join(", "))}</div>}
              {rj && <div>{t.rejectedImplied(rj.evidence.anchor ?? rj.evidence.chain[0]?.source ?? "")}</div>}
              {g.fact_eligible ? (
                <Button aria-label={t.gapHaveFor(g.display)} disabled={disabled} onClick={() => onHave(g)}>
                  {t.gapHave}
                </Button>
              ) : (
                <div>{t.gapKeyword}</div>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
