import type { EntryOption } from "../../api/rewriteTypes";
import { strings } from "../../strings";

export const MAX_ENTRIES = 3;

interface Props {
  entries: EntryOption[];
  selected: string[];
  single: boolean;
  error?: string;
  onChange: (ids: string[]) => void;
}

/** Evidence picker: up to 3 experiences (checkboxes), exactly one for a bullet (radios). */
export default function EntryPicker({ entries, selected, single, error, onChange }: Props) {
  const t = strings.rewrite.facts;
  const full = !single && selected.length >= MAX_ENTRIES;
  const toggle = (id: string) => {
    if (single) return onChange([id]);
    onChange(selected.includes(id) ? selected.filter((x) => x !== id) : [...selected, id]);
  };
  return (
    <fieldset aria-describedby={error ? "err-entry" : undefined} style={{ border: 0, padding: 0 }}>
      <legend>{t.entryLegend} *</legend>
      <small>{single ? t.entryHintBullet : t.entryHint}</small>
      {entries.map((e) => {
        const on = selected.includes(e.id);
        return (
          <div key={e.id}>
            <label>
              <input
                type={single ? "radio" : "checkbox"}
                name="entry"
                value={e.id}
                checked={on}
                disabled={full && !on}
                onChange={() => toggle(e.id)}
              />{" "}
              {e.label}
            </label>
          </div>
        );
      })}
      <p><small>{strings.rewrite.missing.jobNotListed}</small></p>
      {error && <div role="alert" id="err-entry" style={{ color: "var(--color-fail)" }}>{error}</div>}
    </fieldset>
  );
}
