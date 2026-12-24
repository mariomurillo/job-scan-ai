import { useId } from "react";
import { useSaveLlmSettings } from "../../api/hooks";
import { useQueryClient } from "@tanstack/react-query";
import { strings } from "../../strings";

type Props = { provider: string; checked: boolean; scanId: string };

/** Separate consent to send the resume text to a remote provider (distinct from the JD consent). */
export default function ResumeConsentBox({ provider, checked, scanId }: Props) {
  const t = strings.rewrite.ai;
  const id = useId();
  const qc = useQueryClient();
  const save = useSaveLlmSettings();
  const change = (v: boolean) =>
    save.mutate(
      { target: provider, resume_consent: v },
      { onSuccess: () => void qc.invalidateQueries({ queryKey: ["rewrite-eligibility", scanId] }) },
    );
  return (
    <div style={{ margin: "8px 0" }}>
      <p><strong>{t.sendsTitle}.</strong> {t.sends}</p>
      <p style={{ color: "var(--color-muted)" }}>{t.risk}</p>
      <input id={id} type="checkbox" checked={checked} disabled={save.isPending} onChange={(e) => change(e.target.checked)} />{" "}
      <label htmlFor={id}>{t.consent(provider)}</label>
      {save.isError && <p role="alert">{t.consentNeeded}</p>}
    </div>
  );
}
