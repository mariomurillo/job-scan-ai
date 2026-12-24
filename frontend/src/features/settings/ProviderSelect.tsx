import { strings } from "../../strings";
import type { ProviderInfo, ProviderState } from "../../api/types";
import css from "../../pages/SettingsPage.module.css";

type Props = {
  infos: ProviderInfo[];
  states: ProviderState[];
  selected: string;
  active: string;
  disabled?: boolean;
  onSelect: (id: string) => void;
};

function keyText(s: ProviderState | undefined) {
  if (!s || s.needs_key === "no") return { icon: "\u2713", text: strings.settings.noKeyNeeded, color: "var(--color-muted)" };
  if (s.key_configured) return { icon: "\u2713", text: strings.settings.keyFound, color: "var(--color-pass)" };
  if (s.needs_key === "optional") return { icon: "\u2013", text: strings.settings.keyOptional, color: "var(--color-muted)" };
  return { icon: "\u2715", text: `${strings.settings.noKey} (${s.key_env ?? ""})`, color: "var(--color-warn)" };
}

export default function ProviderSelect({ infos, states, selected, active, disabled, onSelect }: Props) {
  return (
    <fieldset className={css.fieldset} disabled={disabled}>
      <legend>{strings.settings.providerLegend}</legend>
      {infos.map((info) => {
        const k = keyText(states.find((s) => s.id === info.id));
        const id = `provider-${info.id}`;
        return (
          <div key={info.id} className={css.option}>
            <input
              type="radio"
              id={id}
              name="llm-provider"
              value={info.id}
              checked={selected === info.id}
              aria-describedby={`${id}-key`}
              onChange={() => onSelect(info.id)}
            />
            <label htmlFor={id}>{info.label}{info.id === active && info.id !== "none" ? " \u2022" : ""}</label>
            <span id={`${id}-key`} className={css.muted}>
              <span aria-hidden="true" style={{ color: k.color }}>{k.icon} </span>
              {k.text}
            </span>
          </div>
        );
      })}
    </fieldset>
  );
}
