import type { CheckResult } from "../../api/types";
import StatusIcon from "../../components/StatusIcon";
import { strings } from "../../strings";
import CheckDetails from "./CheckDetails";

export default function CheckItem({ check }: { check: CheckResult }) {
  return (
    <li
      data-check-id={check.id}
      style={{ opacity: check.status === "info" ? 0.7 : 1, display: "flex", gap: "var(--space-3)", padding: "var(--space-2) 0" }}
    >
      <StatusIcon status={check.status} />
      <div style={{ flex: 1 }}>
        <div style={{ fontWeight: 600 }}>{check.title}</div>
        <div>{check.message}</div>
        <CheckDetails id={check.id} details={check.details ?? {}} />
        {check.recommendation && (
          <div
            style={{
              marginTop: 6,
              padding: "var(--space-2) var(--space-3)",
              background: "var(--color-bg)",
              borderLeft: "3px solid var(--color-primary)",
            }}
          >
            <strong>{strings.report.recommendation}: </strong>
            {check.recommendation}
          </div>
        )}
      </div>
    </li>
  );
}
