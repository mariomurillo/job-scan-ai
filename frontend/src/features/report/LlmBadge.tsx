import { Link } from "react-router-dom";
import { strings } from "../../strings";
import type { LlmInfo } from "./selectors";

export function LlmPill({ info }: { info: LlmInfo | null }) {
  if (info?.state !== "used") return null;
  const t = strings.report.llm;
  const label = t.providers[info.provider] ?? info.provider;
  return (
    <span
      title={t.pillTitle}
      aria-label={`${t.pill(label)}. ${t.pillTitle}`}
      style={{
        display: "inline-block",
        marginLeft: "var(--space-2)",
        padding: "2px var(--space-2)",
        borderRadius: 999,
        border: "1px solid var(--color-border)",
        color: "var(--color-info)",
        fontSize: 13,
        fontWeight: 500,
        verticalAlign: "middle",
      }}
    >
      {t.pill(label)}
    </span>
  );
}

/** Warning-list item for the unavailable / not-configured states. */
export function LlmNotice({ info }: { info: LlmInfo | null }) {
  const t = strings.report.llm;
  if (info?.state === "unavailable" || info?.state === "not_configured") {
    return (
      <li>
        {info.state === "unavailable" ? t.unavailable : t.notConfigured} <Link to="/settings">{t.settingsLink}</Link>
      </li>
    );
  }
  return null;
}
