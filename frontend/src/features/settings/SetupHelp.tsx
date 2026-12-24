import { strings } from "../../strings";
import type { ProviderInfo } from "../../api/types";
import css from "../../pages/SettingsPage.module.css";

type Props = { open?: boolean; info?: ProviderInfo | null };

export default function SetupHelp({ open, info }: Props) {
  const v = info?.key_env ?? "RESUMATCH_<PROVIDER>_API_KEY";
  const s = strings.settings;
  return (
    <details open={open} className={css.help}>
      <summary>{s.setupSummary}</summary>
      <p>{s.setupCli}</p>
      <pre><code>{s.setupCliCode}</code></pre>
      <p>{s.setupEnv}</p>
      <pre><code>{s.setupEnvCode(v)}</code></pre>
      <p>{s.setupDocker}</p>
      <pre><code>{s.setupDockerCode}</code></pre>
      <p className={css.muted}>{s.subscriptionNote}</p>
      <p>
        <span>{s.docsLink}</span>
        {info?.key_help_url && (
          <>
            {" \u00B7 "}
            <a href={info.key_help_url} target="_blank" rel="noopener noreferrer">{s.getKeyLink}</a>
          </>
        )}
      </p>
    </details>
  );
}
