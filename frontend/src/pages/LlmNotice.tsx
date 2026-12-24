import { useState } from "react";
import { Link } from "react-router-dom";
import { useMeta } from "../api/hooks";
import { strings } from "../strings";
import css from "./SettingsPage.module.css";

export const NOTICE_KEY = "resumatch.llmNoticeDismissed";

function wasDismissed(): boolean {
  try {
    return localStorage.getItem(NOTICE_KEY) === "1";
  } catch {
    return false;
  }
}

/** Discreet one-line notice under the job description. Stores only a non-sensitive dismissal flag. */
export default function LlmNotice() {
  const llm = useMeta().data?.llm;
  const [dismissed, setDismissed] = useState(wasDismissed);
  const t = strings.scan.llmNotice;
  if (!llm) return null;
  let body: JSX.Element | null = null;
  let canDismiss = false;
  if (llm.provider === "none") {
    if (dismissed) return null;
    canDismiss = true;
    body = (
      <>
        {t.offPrefix}
        <Link className={css.link} to="/settings">{t.offLink}</Link>.
      </>
    );
  } else if (!llm.usable) {
    body = (
      <>
        {t.notReadyPrefix}
        <Link className={css.link} to="/settings">{t.notReadyLink}</Link>.
      </>
    );
  } else if (llm.is_remote) {
    body = (
      <>
        {t.remote(llm.label)}
        <Link className={css.link} to="/settings">{t.remoteLink}</Link>.
      </>
    );
  } else return null;
  return (
    <p className={css.notice}>
      <span aria-hidden="true">{"\u24D8"}</span>
      <span>{body}</span>
      {canDismiss && (
        <button
          type="button"
          onClick={() => {
            try {
              localStorage.setItem(NOTICE_KEY, "1");
            } catch {
              /* ignore */
            }
            setDismissed(true);
          }}
        >
          {t.dismiss}
        </button>
      )}
    </p>
  );
}
