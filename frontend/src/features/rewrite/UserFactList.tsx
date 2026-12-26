import { useDeleteUserFact } from "../../api/rewriteHooks";
import type { EntryOption, FactsLimit, UserFact } from "../../api/rewriteTypes";
import Button from "../../components/Button";
import ErrorBanner from "../../components/ErrorBanner";
import { strings } from "../../strings";
import { rewriteError } from "./errors";
import FactsLimitNotice from "./FactsLimitNotice";
import { usedAt } from "./factLabels";

export default function UserFactList({ rid, facts, entries, limit, disabled }: { rid: string; facts: UserFact[]; entries: EntryOption[]; limit: FactsLimit; disabled: boolean }) {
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
            <strong>{f.display || f.canonical}</strong> {f.statement ? `- ${f.statement}` : ""} {f.has_number && <em>({t.hasNumber})</em>}{" "}
            <Button aria-label={t.remove(f.display || f.canonical)} disabled={disabled} busy={del.isPending} onClick={() => del.mutate(f.id)}>
              {strings.common.remove}
            </Button>
            {f.entry_ids.length > 0 && <div>{usedAt(f, entries)}</div>}
            {f.needs_entry && <div role="note">{t.needsEntry}</div>}
          </li>
        ))}
      </ul>
      <FactsLimitNotice rid={rid} limit={limit} count={facts.length} disabled={disabled} idPrefix="list-limit" />
    </section>
  );
}
