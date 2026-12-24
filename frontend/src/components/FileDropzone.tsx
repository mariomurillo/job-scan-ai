import { useRef, useState } from "react";
import type { DragEvent, KeyboardEvent } from "react";
import { strings } from "../strings";

type Props = {
  onFile: (file: File) => void;
  disabled?: boolean;
  busy?: boolean;
};

export default function FileDropzone({ onFile, disabled, busy }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);

  const open = () => {
    if (!disabled) input.current?.click();
  };
  const onKey = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      open();
    }
  };
  const onDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setOver(false);
    if (disabled) return;
    const f = e.dataTransfer.files[0];
    if (f) onFile(f);
  };

  return (
    <div
      role="button"
      tabIndex={disabled ? -1 : 0}
      aria-label={strings.scan.dropzoneLabel}
      aria-disabled={disabled || undefined}
      aria-busy={busy || undefined}
      onClick={open}
      onKeyDown={onKey}
      onDragOver={(e) => {
        e.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={onDrop}
      style={{
        border: `2px dashed ${over ? "var(--color-primary)" : "var(--color-border)"}`,
        borderRadius: "var(--radius)",
        padding: "var(--space-8)",
        textAlign: "center",
        cursor: disabled ? "not-allowed" : "pointer",
        color: "var(--color-muted)",
      }}
    >
      <div>{busy ? strings.scan.uploading : strings.scan.dropzonePrompt}</div>
      <small>{strings.scan.dropzoneHint}</small>
      <input
        ref={input}
        type="file"
        accept=".pdf,.docx"
        hidden
        data-testid="file-input"
        tabIndex={-1}
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f) onFile(f);
          e.target.value = "";
        }}
      />
    </div>
  );
}
