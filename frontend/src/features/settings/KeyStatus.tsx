import { useState } from "react";
import Button from "../../components/Button";
import { strings } from "../../strings";
import type { ProviderInfo, ProviderState } from "../../api/types";
import css from "../../pages/SettingsPage.module.css";

type Props = { info: ProviderInfo; state: ProviderState; descId: string };

/** Shows whether the provider key is configured. Never contains an input: keys live only in the environment. */
export default function KeyStatus({ info, state, descId }: Props) {
  const [copied, setCopied] = useState(false);
  if (state.needs_key === "no") return null;
  const name = state.key_env ?? info.key_env ?? "";
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(name);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  };
  return (
    <div className={css.field}>
      <span className={css.label}>{strings.settings.keyLabel}</span>
      {state.key_configured ? (
        <p id={descId} className={css.row}>
          <span aria-hidden="true" style={{ color: "var(--color-pass)" }}>{"\u2713"}</span>
          <span>
            {strings.settings.keyFoundInEnv}
            {state.key_hint ? ` (${state.key_hint})` : ""}
          </span>
        </p>
      ) : (
        <div id={descId}>
          <p className={css.row}>
            <span aria-hidden="true" style={{ color: "var(--color-warn)" }}>{"\u2715"}</span>
            <span>{strings.settings.keyNotSet}</span>
            <span>{strings.settings.keySetVariable("")}</span>
            <code>{name}</code>
            <Button onClick={() => void copy()} aria-label={`${strings.settings.copyName}: ${name}`}>
              {copied ? strings.settings.copied : strings.settings.copyName}
            </Button>
          </p>
        </div>
      )}
      <small className={css.muted}>{strings.settings.restartNote}</small>
    </div>
  );
}
