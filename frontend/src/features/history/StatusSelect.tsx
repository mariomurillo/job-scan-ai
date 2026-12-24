import { useEffect, useState } from "react";
import { usePatchScan } from "../../api/hooks";
import type { AppStatus } from "../../api/types";
import { strings } from "../../strings";

export const STATUSES: AppStatus[] = ["saved", "applied", "interviewing", "offer", "rejected"];

interface Props {
  scanId: string;
  value: AppStatus;
  label?: string;
}

export default function StatusSelect({ scanId, value, label }: Props) {
  const [current, setCurrent] = useState<AppStatus>(value);
  const [failed, setFailed] = useState(false);
  const patch = usePatchScan();
  useEffect(() => setCurrent(value), [value]);

  const change = (next: AppStatus) => {
    const prev = current;
    setCurrent(next);
    setFailed(false);
    patch.mutate(
      { id: scanId, body: { status: next } },
      {
        onError: () => {
          setCurrent(prev);
          setFailed(true);
        },
      },
    );
  };

  return (
    <span>
      <select
        aria-label={label ?? strings.history.statusFor(scanId)}
        value={current}
        onChange={(e) => change(e.target.value as AppStatus)}
        style={{ borderLeft: `4px solid var(--status-${current})`, padding: "4px 8px", borderRadius: 4 }}
      >
        {STATUSES.map((s) => (
          <option key={s} value={s}>
            {strings.history.statusLabels[s]}
          </option>
        ))}
      </select>
      {failed && (
        <span role="alert" style={{ color: "var(--color-fail)", marginLeft: 8, fontSize: 12 }}>
          {strings.history.statusError}
        </span>
      )}
    </span>
  );
}
