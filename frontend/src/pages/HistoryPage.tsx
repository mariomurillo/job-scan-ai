import { useCallback, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useDeleteScan, useScans } from "../api/hooks";
import type { AppStatus, ScanSummary } from "../api/types";
import Button from "../components/Button";
import ErrorBanner from "../components/ErrorBanner";
import Spinner from "../components/Spinner";
import CleanupDialog from "../features/history/CleanupDialog";
import ConfirmDialog from "../features/history/ConfirmDialog";
import HistoryFilters from "../features/history/HistoryFilters";
import ScanRow from "../features/history/ScanRow";
import StatsBar from "../features/history/StatsBar";
import { STATUSES } from "../features/history/StatusSelect";
import { strings } from "../strings";
import css from "./HistoryPage.module.css";

export const PAGE_SIZE = 20;

export default function HistoryPage() {
  const [params, setParams] = useSearchParams();
  const q = params.get("q") ?? "";
  const rawStatus = params.get("status") ?? "";
  const status = (STATUSES as string[]).includes(rawStatus) ? (rawStatus as AppStatus) : "";
  const page = Math.max(1, Number(params.get("page")) || 1);
  const [toDelete, setToDelete] = useState<ScanSummary | null>(null);
  const [cleanup, setCleanup] = useState(false);
  const del = useDeleteScan();

  const update = useCallback(
    (next: { q?: string; status?: string; page?: number }) => {
      setParams(
        (prev) => {
          const p = new URLSearchParams(prev);
          for (const [k, v] of Object.entries(next)) {
            if (v === undefined || v === "" || (k === "page" && v === 1)) p.delete(k);
            else p.set(k, String(v));
          }
          return p;
        },
        { replace: true },
      );
    },
    [setParams],
  );
  const onQ = useCallback((v: string) => update({ q: v, page: 1 }), [update]);

  const list = useScans({ limit: PAGE_SIZE, offset: (page - 1) * PAGE_SIZE, ...(status && { status }), ...(q && { q }) });
  const filtered = !!q || !!status;
  const total = list.data?.total ?? 0;
  const items = list.data?.items ?? [];

  const confirmDelete = () => {
    if (!toDelete) return;
    const goBack = items.length === 1 && page > 1;
    del.mutate(toDelete.id, {
      onSuccess: () => {
        setToDelete(null);
        if (goBack) update({ page: page - 1 });
      },
    });
  };

  return (
    <div className={css.page}>
      <h1>{strings.history.title}</h1>
      <StatsBar />
      <HistoryFilters q={q} status={status} onQ={onQ} onStatus={(s) => update({ status: s, page: 1 })} />
      {list.isError && <ErrorBanner message={strings.history.loadError} onRetry={() => void list.refetch()} />}
      {list.isLoading && <Spinner />}
      {list.data && total === 0 && (
        <div className={css.empty}>
          <div className={css.illustration} aria-hidden="true" />
          {filtered ? (
            <>
              <p>{strings.history.noMatches}</p>
              <Button onClick={() => setParams({}, { replace: true })}>{strings.history.clearFilters}</Button>
            </>
          ) : (
            <>
              <p>{strings.history.emptyTitle}</p>
              <Link to="/">{strings.history.emptyCta}</Link>
            </>
          )}
        </div>
      )}
      {items.length > 0 && (
        <table className={css.table}>
          <thead>
            <tr>
              {[
                strings.history.colDate,
                strings.history.colTitle,
                strings.history.colCompany,
                strings.history.colResume,
                strings.history.colMatch,
                strings.history.colStatus,
                strings.history.colActions,
              ].map((h) => (
                <th key={h} scope="col">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {items.map((s) => (
              <ScanRow key={s.id} scan={s} onDelete={setToDelete} />
            ))}
          </tbody>
        </table>
      )}
      {total > 0 && (
        <div className={css.pager}>
          <Button disabled={page <= 1} onClick={() => update({ page: page - 1 })}>
            {strings.history.previous}
          </Button>
          <span>{strings.history.showing((page - 1) * PAGE_SIZE + 1, Math.min(page * PAGE_SIZE, total), total)}</span>
          <Button disabled={page * PAGE_SIZE >= total} onClick={() => update({ page: page + 1 })}>
            {strings.history.next}
          </Button>
        </div>
      )}
      <div>
        <button type="button" className={css.link} onClick={() => setCleanup(true)}>
          {strings.history.cleanup}
        </button>
      </div>
      {toDelete && (
        <ConfirmDialog
          title={strings.history.deleteTitle}
          confirmLabel={strings.common.delete}
          busy={del.isPending}
          onConfirm={confirmDelete}
          onCancel={() => setToDelete(null)}
        >
          <p>{strings.history.deleteBody}</p>
          {del.isError && <p role="alert">{strings.history.deleteError}</p>}
        </ConfirmDialog>
      )}
      {cleanup && <CleanupDialog onClose={() => setCleanup(false)} />}
    </div>
  );
}
