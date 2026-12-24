import { useState } from "react";
import { usePurge } from "../../api/history";
import { strings } from "../../strings";
import ConfirmDialog from "./ConfirmDialog";

export default function CleanupDialog({ onClose }: { onClose: () => void }) {
  const [orphans, setOrphans] = useState(true);
  const [days, setDays] = useState("");
  const purge = usePurge();
  const n = Number(days);
  const run = () =>
    purge.mutate({ orphan_resumes: orphans, scans_older_than_days: days !== "" && n >= 1 ? Math.floor(n) : null });
  const r = purge.data;
  return (
    <ConfirmDialog
      title={strings.history.cleanupTitle}
      confirmLabel={strings.history.cleanupRun}
      cancelLabel={strings.history.cleanupClose}
      busy={purge.isPending}
      onConfirm={run}
      onCancel={onClose}
    >
      <label style={{ display: "block", marginBottom: 8 }}>
        <input type="checkbox" checked={orphans} onChange={(e) => setOrphans(e.target.checked)} />{" "}
        {strings.history.cleanupOrphans}
      </label>
      <label style={{ display: "block" }}>
        {strings.history.cleanupDays}{" "}
        <input type="number" min={1} value={days} onChange={(e) => setDays(e.target.value)} style={{ width: 80 }} />
      </label>
      {purge.isError && <p role="alert">{strings.history.cleanupError}</p>}
      {r && <p role="status">{strings.history.cleanupResult(r.deleted_resumes, r.deleted_scans, r.freed_bytes)}</p>}
    </ConfirmDialog>
  );
}
