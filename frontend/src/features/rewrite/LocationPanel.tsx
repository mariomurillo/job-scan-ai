import { useDeleteLocation } from "../../api/rewriteHooks";
import type { UserLocation } from "../../api/rewriteTypes";
import Button from "../../components/Button";
import ErrorBanner from "../../components/ErrorBanner";
import { strings } from "../../strings";
import { rewriteError } from "./errors";

interface Props {
  rid: string;
  location: UserLocation | null;
  needed: boolean;
  /** The report panel already offers the add button. */
  rowOffered: boolean;
  disabled: boolean;
  onAdd: () => void;
}

/** Saved location with its Remove button, or the entry point to add one. Renders nothing when neither applies. */
export default function LocationPanel({ rid, location, needed, rowOffered, disabled, onAdd }: Props) {
  const t = strings.rewrite.location;
  const del = useDeleteLocation(rid);
  if (!location && (!needed || rowOffered)) return null;
  return (
    <section aria-labelledby="loc-panel-title">
      <h2 id="loc-panel-title" style={{ fontSize: 18 }}>{t.title}</h2>
      {del.error && <ErrorBanner message={rewriteError(del.error)} />}
      {location ? (
        <p>
          <strong>{t.added(location.city, location.region)}</strong> {"\u00B7 "}
          <small>{t.addedBy}</small>{" "}
          <Button
            aria-label={t.removeLabel(location.city)}
            disabled={disabled}
            busy={del.isPending}
            onClick={() => del.mutate()}
          >
            {t.remove}
          </Button>
        </p>
      ) : (
        <p>
          {t.intro} <Button disabled={disabled} onClick={onAdd}>{strings.rewrite.report.addLocation}</Button>
        </p>
      )}
    </section>
  );
}
