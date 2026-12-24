import { useDeleteUserFact } from "../../api/rewriteHooks";
import type { FactsLimit, UserFact } from "../../api/rewriteTypes";
import Button from "../../components/Button";
import ErrorBanner from "../../components/ErrorBanner";
import { strings } from "../../strings";
import { rewriteError } from "./errors";
import FactsLimitNotice from "./FactsLimitNotice";

export default function UserFactList({ rid, facts, limit, disabled }: { rid: string; facts: UserFact[]; limit: FactsLimit; disabled: boolean }) {
  const t = strings.rewrite.facts;
  const del = useDeleteUserFact(rid);
  if (facts.length === 0) return null;
  return (
    <section aria-label={t.listTitle}>
      <h2 style={{ fontSize: 18 }}>{t.listTitle}</h2>
      {del.error && <ErrorBanner message={rewriteError(del.error)} />}
      <ul style={{ padding: 0 }}>
        {facts.map((f) => (
          <li key={f.id} style={{ listStyle: "none", marginBottom: 6 }}>
            <strong>{f.canonical}</strong> {f.statement ? `- ${f.statement}` : ""} {f.has_number && <em>({t.hasNumber})</em>}{" "}
            <Button aria-label={t.remove(f.canonical)} disabled={disabled} busy={del.isPending} onClick={() => del.mutate(f.id)}>
              {strings.common.remove}
            </Button>
          </li>
        ))}
      </ul>
      <FactsLimitNotice rid={rid} limit={limit} count={facts.length} disabled={disabled} idPrefix="list-limit" />
    </section>
  );
}
