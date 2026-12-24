import { useState } from "react";
import Button from "../components/Button";
import ErrorBanner from "../components/ErrorBanner";
import Spinner from "../components/Spinner";
import { useDeleteResume, useResumes } from "../api/hooks";
import { strings } from "../strings";
import css from "./ScanPage.module.css";

type Props = { selectedId: string | null; onSelect: (id: string | null) => void; disabled: boolean };

export default function SavedResumes({ selectedId, onSelect, disabled }: Props) {
  const q = useResumes();
  const del = useDeleteResume();
  const [confirming, setConfirming] = useState<string | null>(null);

  if (q.isLoading) return <Spinner />;
  if (q.isError) return <ErrorBanner message={strings.errors.network_error} onRetry={() => void q.refetch()} />;
  const items = q.data ?? [];
  if (items.length === 0) return <p>{strings.scan.savedEmpty}</p>;

  return (
    <ul className={css.savedList} role="radiogroup" aria-label={strings.scan.savedLabel}>
      {items.map((r) => (
        <li key={r.id} className={css.savedItem}>
          <label>
            <input
              type="radio"
              name="saved-resume"
              checked={selectedId === r.id}
              disabled={disabled}
              onChange={() => onSelect(r.id)}
            />{" "}
            {strings.scan.savedItem(r.name, new Date(r.created_at).toLocaleDateString(), r.word_count)}
          </label>
          {confirming === r.id ? (
            <span role="alert">
              {strings.scan.confirmDelete(r.name)}{" "}
              <Button
                variant="danger"
                onClick={() =>
                  del.mutate(r.id, {
                    onSuccess: () => {
                      if (selectedId === r.id) onSelect(null);
                      setConfirming(null);
                    },
                  })
                }
              >
                {strings.common.confirm}
              </Button>{" "}
              <Button onClick={() => setConfirming(null)}>{strings.common.cancel}</Button>
            </span>
          ) : (
            <Button variant="danger" disabled={disabled} aria-label={strings.scan.deleteSaved(r.name)} onClick={() => setConfirming(r.id)}>
              {strings.common.delete}
            </Button>
          )}
        </li>
      ))}
    </ul>
  );
}
