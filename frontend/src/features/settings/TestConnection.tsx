import { useEffect, useRef } from "react";
import { ApiError } from "../../api/client";
import { useTestLlm } from "../../api/hooks";
import Button from "../../components/Button";
import { errorMessage, strings } from "../../strings";
import css from "../../pages/SettingsPage.module.css";

type Props = { provider: string; disabledReason: string | null };

export default function TestConnection({ provider, disabledReason }: Props) {
  const test = useTestLlm();
  const out = useRef<HTMLDivElement>(null);
  const { reset } = test;
  useEffect(() => reset(), [provider, reset]);

  let msg: string | null = null;
  let ok = false;
  if (test.data) {
    ok = test.data.ok;
    msg = test.data.ok
      ? strings.settings.testOk(test.data.latency_ms, test.data.model)
      : strings.settings.testFail(test.data.message);
  } else if (test.error) {
    const e = test.error instanceof ApiError ? test.error : null;
    msg = strings.settings.testFail(errorMessage(e?.code ?? "network_error", e?.message));
  }
  const descId = `test-${provider}-why`;
  return (
    <div className={css.field}>
      <div className={css.row}>
        <Button
          busy={test.isPending}
          disabled={!!disabledReason}
          aria-describedby={disabledReason ? descId : undefined}
          onClick={() => test.mutate(provider)}
        >
          {test.isPending ? strings.settings.testing : strings.settings.testButton}
        </Button>
        {disabledReason && <small id={descId} className={css.muted}>{disabledReason}</small>}
      </div>
      <div ref={out} tabIndex={-1} role={test.data && !ok || test.error ? "alert" : "status"} aria-live="polite">
        {msg && (
          <span style={{ color: ok ? "var(--color-pass)" : "var(--color-fail)" }}>
            <span aria-hidden="true">{ok ? "\u2713 " : "\u2715 "}</span>
            {msg}
          </span>
        )}
      </div>
      <small className={css.muted}>{strings.settings.testCost}</small>
    </div>
  );
}
