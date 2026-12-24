import type { CheckResult } from "../../api/types";
import Card from "../../components/Card";
import { strings } from "../../strings";
import CheckItem from "./CheckItem";

export default function ChecksSection({ group, title, checks }: { group: string; title: string; checks: CheckResult[] }) {
  return (
    <div id={`section-${group}`}>
      <Card title={title}>
        {checks.length === 0 ? (
          <p style={{ color: "var(--color-muted)" }}>{strings.report.noChecks}</p>
        ) : (
          <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
            {checks.map((c) => (
              <CheckItem key={c.id} check={c} />
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
