import { useId } from "react";
import Card from "../components/Card";
import TextAreaField from "../components/TextAreaField";
import { strings } from "../strings";
import css from "./ScanPage.module.css";
import type { ScanForm } from "./scanForm";

type Props = {
  form: ScanForm;
  update: (p: Partial<ScanForm>) => void;
  disabled: boolean;
  minChars: number;
  maxChars: number;
  error: string | null;
};

export default function JobCard({ form, update, disabled, minChars, maxChars, error }: Props) {
  const tid = useId();
  const cid = useId();
  return (
    <Card title={strings.scan.jobCard}>
      <div className={css.stack}>
        <TextAreaField
          label={strings.scan.jobTextLabel}
          placeholder={strings.scan.jobTextPlaceholder}
          value={form.jobText}
          onChange={(v) => update({ jobText: v })}
          minChars={minChars}
          maxChars={maxChars}
          disabled={disabled}
          error={error}
        />
        <div className={css.field}>
          <label htmlFor={tid}>{strings.scan.jobTitleLabel}</label>
          <input id={tid} maxLength={120} value={form.jobTitle} disabled={disabled} onChange={(e) => update({ jobTitle: e.target.value })} />
        </div>
        <div className={css.field}>
          <label htmlFor={cid}>{strings.scan.companyLabel}</label>
          <input id={cid} maxLength={120} value={form.company} disabled={disabled} onChange={(e) => update({ company: e.target.value })} />
        </div>
      </div>
    </Card>
  );
}
