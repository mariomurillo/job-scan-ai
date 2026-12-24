import { useEffect, useState } from "react";
import type { AppStatus } from "../../api/types";
import { strings } from "../../strings";
import { STATUSES } from "./StatusSelect";

interface Props {
  q: string;
  status: AppStatus | "";
  onQ: (q: string) => void;
  onStatus: (s: AppStatus | "") => void;
}

export const DEBOUNCE_MS = 300;

export default function HistoryFilters({ q, status, onQ, onStatus }: Props) {
  const [text, setText] = useState(q);
  useEffect(() => setText(q), [q]);
  useEffect(() => {
    if (text === q) return;
    const t = setTimeout(() => onQ(text), DEBOUNCE_MS);
    return () => clearTimeout(t);
  }, [text, q, onQ]);
  return (
    <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
      <input
        type="search"
        aria-label={strings.history.searchLabel}
        placeholder={strings.history.searchPlaceholder}
        value={text}
        onChange={(e) => setText(e.target.value)}
        style={{ flex: 1, minWidth: 200, padding: 8 }}
      />
      <select
        aria-label={strings.history.statusFilterLabel}
        value={status}
        onChange={(e) => onStatus(e.target.value as AppStatus | "")}
        style={{ padding: 8 }}
      >
        <option value="">{strings.history.allStatuses}</option>
        {STATUSES.map((s) => (
          <option key={s} value={s}>
            {strings.history.statusLabels[s]}
          </option>
        ))}
      </select>
    </div>
  );
}
