import { useId } from "react";
import type { TextareaHTMLAttributes } from "react";
import { strings } from "../strings";

type Props = Omit<TextareaHTMLAttributes<HTMLTextAreaElement>, "onChange" | "value"> & {
  label: string;
  value: string;
  onChange: (v: string) => void;
  minChars?: number;
  maxChars?: number;
  error?: string | null;
};

export default function TextAreaField({ label, value, onChange, minChars, maxChars, error, rows = 12, ...rest }: Props) {
  const id = useId();
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
      <label htmlFor={id} style={{ fontWeight: 600 }}>{label}</label>
      <textarea
        {...rest}
        id={id}
        rows={rows}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        aria-invalid={error ? true : undefined}
        aria-describedby={`${id}-count${error ? ` ${id}-err` : ""}`}
        style={{ width: "100%", padding: 8, border: "1px solid var(--color-border)", borderRadius: "var(--radius)", resize: "vertical" }}
      />
      <small id={`${id}-count`} style={{ color: "var(--color-muted)" }}>
        {strings.scan.counter(value.length, minChars, maxChars)}
      </small>
      {error && (
        <div id={`${id}-err`} role="alert" style={{ color: "var(--color-fail)" }}>
          {error}
        </div>
      )}
    </div>
  );
}
