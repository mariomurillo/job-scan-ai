import { useId } from "react";
import { strings } from "../../strings";
import css from "../../pages/SettingsPage.module.css";

type Props = { host: string; checked: boolean; disabled?: boolean; onChange: (v: boolean) => void };

export default function ConsentBox({ host, checked, disabled, onChange }: Props) {
  const id = useId();
  return (
    <div className={css.consent}>
      <input id={id} type="checkbox" checked={checked} disabled={disabled} onChange={(e) => onChange(e.target.checked)} />
      <label htmlFor={id}>{strings.settings.consentText(host || strings.settings.consentHostFallback)}</label>
    </div>
  );
}
