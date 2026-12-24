import Card from "../components/Card";
import TextAreaField from "../components/TextAreaField";
import { strings } from "../strings";
import css from "./ScanPage.module.css";
import SavedResumes from "./SavedResumes";
import { MIN_RESUME_CHARS } from "./scanForm";
import type { ScanForm } from "./scanForm";
import UploadTab from "./UploadTab";

type Props = {
  form: ScanForm;
  update: (p: Partial<ScanForm>) => void;
  disabled: boolean;
  maxBytes: number;
  maxChars: number;
  error: string | null;
  onError: (m: string | null) => void;
};

const TABS: { mode: ScanForm["resumeMode"]; label: string }[] = [
  { mode: "upload", label: strings.scan.tabUpload },
  { mode: "paste", label: strings.scan.tabPaste },
  { mode: "saved", label: strings.scan.tabSaved },
];

export default function ResumeCard({ form, update, disabled, maxBytes, maxChars, error, onError }: Props) {
  const switchMode = (mode: ScanForm["resumeMode"]) => {
    onError(null);
    update({ resumeMode: mode, resumeId: mode === "paste" ? null : form.resumeId });
  };
  return (
    <Card title={strings.scan.resumeCard}>
      <div role="tablist" aria-label={strings.scan.resumeTabsLabel} className={css.tabs}>
        {TABS.map((t) => (
          <button
            key={t.mode}
            type="button"
            role="tab"
            aria-selected={form.resumeMode === t.mode}
            disabled={disabled}
            className={`${css.tab} ${form.resumeMode === t.mode ? css.tabActive : ""}`}
            onClick={() => switchMode(t.mode)}
          >
            {t.label}
          </button>
        ))}
      </div>
      {form.resumeMode === "upload" && (
        <UploadTab
          maxBytes={maxBytes}
          disabled={disabled}
          resumeId={form.resumeId}
          onUploaded={(id) => update({ resumeId: id })}
          onError={onError}
        />
      )}
      {form.resumeMode === "paste" && (
        <TextAreaField
          label={strings.scan.pasteLabel}
          placeholder={strings.scan.pastePlaceholder}
          value={form.resumeText}
          onChange={(v) => {
            onError(null);
            update({ resumeText: v });
          }}
          minChars={MIN_RESUME_CHARS}
          maxChars={maxChars}
          disabled={disabled}
        />
      )}
      {form.resumeMode === "saved" && (
        <SavedResumes selectedId={form.resumeId} onSelect={(id) => update({ resumeId: id })} disabled={disabled} />
      )}
      {error && (
        <div role="alert" className={css.error}>
          {error}
        </div>
      )}
    </Card>
  );
}
