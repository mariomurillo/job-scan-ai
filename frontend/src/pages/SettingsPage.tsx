import { useState } from "react";
import { ApiError } from "../api/client";
import { useLlmProviders, useLlmSettings, useSaveLlmSettings } from "../api/hooks";
import Card from "../components/Card";
import ErrorBanner from "../components/ErrorBanner";
import Spinner from "../components/Spinner";
import ProviderForm from "../features/settings/ProviderForm";
import ProviderSelect from "../features/settings/ProviderSelect";
import SetupHelp from "../features/settings/SetupHelp";
import { errorMessage, strings } from "../strings";
import css from "./SettingsPage.module.css";

export default function SettingsPage() {
  const providers = useLlmProviders();
  const settings = useLlmSettings();
  const save = useSaveLlmSettings();
  const [picked, setPicked] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  if (providers.isLoading || settings.isLoading) {
    return (
      <div className={css.stack}>
        <h1>{strings.settings.title}</h1>
        <p role="status"><Spinner /> {strings.settings.loading}</p>
      </div>
    );
  }
  if (providers.isError || settings.isError || !providers.data || !settings.data) {
    return (
      <div className={css.stack}>
        <h1>{strings.settings.title}</h1>
        <ErrorBanner
          message={strings.settings.loadError}
          onRetry={() => {
            void providers.refetch();
            void settings.refetch();
          }}
        />
      </div>
    );
  }

  const s = settings.data;
  const selected = picked ?? s.provider;
  const info = providers.data.find((p) => p.id === selected);
  const state = s.providers.find((p) => p.id === selected);
  const activeState = s.providers.find((p) => p.id === s.provider);
  const off = s.provider === "none";

  const scanStatus = off
    ? { label: strings.settings.permScanOff, cls: css.badgeOff }
    : activeState?.usable
      ? { label: strings.settings.permScanActive, cls: css.badgeOk }
      : { label: strings.settings.permScanConsentNeeded, cls: css.badgeWarn };

  const cvStatus = off
    ? { label: strings.settings.permCvOff, cls: css.badgeOff }
    : !activeState?.is_remote
      ? { label: strings.settings.permCvLocal, cls: css.badgeOk }
      : activeState?.usable && activeState?.resume_consent
        ? { label: strings.settings.permCvAllowed, cls: css.badgeOk }
        : { label: strings.settings.permCvNeeded, cls: css.badgeWarn };

  const select = (id: string) => {
    setPicked(id);
    setError(null);
    if (id === "none" && s.provider !== "none") {
      save.mutate(
        { provider: "none" },
        {
          onSuccess: () => setPicked(null),
          onError: (e) => {
            const err = e instanceof ApiError ? e : null;
            setError(errorMessage(err?.code ?? "network_error", err?.message));
            setPicked(null);
          },
        },
      );
    }
  };

  return (
    <div className={css.stack}>
      <h1>{strings.settings.title}</h1>
      {!s.bound_local && <div role="alert" className={css.warn}>{strings.settings.notBoundLocal}</div>}
      {off && (
        <div role="note" className={css.note}>
          <p><span aria-hidden="true">{"\u24D8 "}</span><strong>{strings.settings.offBanner}</strong></p>
          <p>{strings.settings.offSteps}</p>
          <SetupHelp open info={info} />
        </div>
      )}
      {error && <ErrorBanner message={error} />}
      <Card title={strings.settings.sectionTitle}>
        <div className={css.badges} aria-label="Active AI permissions">
          <span className={`${css.badge} ${scanStatus.cls}`}>
            {strings.settings.permScanLabel}: {scanStatus.label}
          </span>
          <span className={`${css.badge} ${cvStatus.cls}`}>
            {strings.settings.permCvLabel}: {cvStatus.label}
          </span>
        </div>
        <ProviderSelect
          infos={providers.data}
          states={s.providers}
          selected={selected}
          active={s.provider}
          disabled={save.isPending}
          onSelect={select}
        />
        {info && state && selected !== "none" && (
          <>
            <ProviderForm key={selected} info={info} state={state} settings={s} />
            {!off && <SetupHelp info={info} />}
          </>
        )}
      </Card>
    </div>
  );
}
