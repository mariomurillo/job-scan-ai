import { useEffect, useId, useRef, useState } from "react";
import { ApiError } from "../../api/client";
import { useSaveLlmSettings } from "../../api/hooks";
import type { LlmSettings, ProviderInfo, ProviderState } from "../../api/types";
import Button from "../../components/Button";
import { errorMessage, strings } from "../../strings";
import css from "../../pages/SettingsPage.module.css";
import ConsentBox from "./ConsentBox";
import KeyStatus from "./KeyStatus";
import ModelSelect from "./ModelSelect";
import TestConnection from "./TestConnection";

type Props = { info: ProviderInfo; state: ProviderState; settings: LlmSettings };

const LOCAL = /^(localhost|127\.\d+\.\d+\.\d+|\[?::1\]?|host\.docker\.internal)$/i;

export function hostOf(url: string): string {
  try {
    return new URL(url).hostname;
  } catch {
    return "";
  }
}

export default function ProviderForm({ info, state, settings }: Props) {
  const save = useSaveLlmSettings();
  const ids = useId();
  const [model, setModel] = useState(state.model ?? info.default_model ?? "");
  const [baseUrl, setBaseUrl] = useState(state.base_url ?? info.default_base_url ?? "");
  const [apiVersion, setApiVersion] = useState(state.extra?.api_version ?? "");
  const [consent, setConsent] = useState(state.consent);
  const [resumeConsent, setResumeConsent] = useState(state.resume_consent);
  const [urlError, setUrlError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [okMsg, setOkMsg] = useState<string | null>(null);
  const statusRef = useRef<HTMLDivElement>(null);

  const locked = (f: string) => state.locked_fields.includes(f);
  const host = hostOf(baseUrl);
  const remote = info.locality === "remote" || (info.locality === "by_host" && !!host && !LOCAL.test(host));
  const isAzure = info.extra_fields.includes("api_version");
  const savedModel = state.model ?? info.default_model ?? "";
  const savedUrl = state.base_url ?? info.default_base_url ?? "";
  const dirty =
    model !== savedModel || baseUrl !== savedUrl || apiVersion !== (state.extra?.api_version ?? "") ||
    consent !== state.consent || (remote && resumeConsent !== state.resume_consent);
  const keyMissing = state.needs_key === "required" && !state.key_configured;
  const modelMissing = !info.default_model && !model.trim();
  const consentMissing = remote && !consent;
  const active = settings.provider === info.id;

  useEffect(() => {
    setConsent(state.consent);
  }, [state.consent]);

  useEffect(() => {
    setResumeConsent(state.resume_consent);
  }, [state.resume_consent]);

  useEffect(() => {
    if (okMsg || formError) statusRef.current?.focus();
  }, [okMsg, formError]);

  const onConsent = (checked: boolean) => {
    setConsent(checked);
    if (!checked) setResumeConsent(false);
  };

  const onBaseUrl = (v: string) => {
    setBaseUrl(v);
    setUrlError(null);
    setConsent(false);
    setResumeConsent(false);
  };

  const submit = (activate: boolean) => {
    setUrlError(null);
    setFormError(null);
    setOkMsg(null);
    save.mutate(
      {
        provider: activate ? info.id : undefined,
        target: info.id,
        model: locked("model") ? undefined : model.trim() || null,
        base_url: info.base_url_editable && !locked("base_url") ? baseUrl.trim() || null : undefined,
        extra: isAzure ? { api_version: apiVersion.trim() } : undefined,
        consent: remote && !locked("consent") ? consent : undefined,
        resume_consent:
          remote && !locked("resume_consent") && resumeConsent !== state.resume_consent
            ? resumeConsent
            : undefined,
      },
      {
        onSuccess: () => setOkMsg(activate ? strings.settings.enabledSaved(info.label) : strings.settings.saved),
        onError: (e) => {
          const err = e instanceof ApiError ? e : null;
          const msg = errorMessage(err?.code ?? "network_error", err?.message);
          if (err?.code === "blocked_url" || err?.field === "base_url") setUrlError(msg);
          else setFormError(msg || strings.settings.saveError);
        },
      },
    );
  };

  const testBlock = dirty
    ? strings.settings.testNeedsSave
    : keyMissing
      ? strings.settings.testNeedsKey
      : null;
  const canSave = !modelMissing;
  const canEnable = canSave && !keyMissing && !consentMissing && !locked("provider");
  const urlLabel = isAzure ? strings.settings.endpointLabel : strings.settings.baseUrlLabel;
  const modelLabel = isAzure ? strings.settings.deploymentLabel : strings.settings.modelLabel;
  const keyDesc = `${ids}-key`;

  return (
    <div className={css.form}>
      {info.privacy_note && <p className={css.muted}>{info.privacy_note}</p>}
      <KeyStatus info={info} state={state} descId={keyDesc} />
      <div className={css.field}>
        <label htmlFor={`${ids}-model`}>{modelLabel}</label>
        <ModelSelect
          id={`${ids}-model`}
          providerId={info.id}
          value={model}
          defaultModel={info.default_model}
          disabled={locked("model")}
          describedBy={locked("model") ? `${ids}-lock` : undefined}
          onChange={setModel}
        />
      </div>
      {info.base_url_editable && (
        <div className={css.field}>
          <label htmlFor={`${ids}-url`}>{urlLabel}</label>
          <input
            id={`${ids}-url`}
            value={baseUrl}
            disabled={locked("base_url")}
            aria-invalid={urlError ? true : undefined}
            aria-describedby={urlError ? `${ids}-urlerr` : locked("base_url") ? `${ids}-lock` : undefined}
            onChange={(e) => onBaseUrl(e.target.value)}
          />
          {urlError && <small id={`${ids}-urlerr`} role="alert" style={{ color: "var(--color-fail)" }}>{urlError}</small>}
        </div>
      )}
      {isAzure && (
        <div className={css.field}>
          <label htmlFor={`${ids}-ver`}>{strings.settings.apiVersionLabel}</label>
          <input id={`${ids}-ver`} value={apiVersion} onChange={(e) => setApiVersion(e.target.value)} />
        </div>
      )}
      {(locked("model") || locked("base_url") || locked("consent") || locked("resume_consent")) && (
        <small id={`${ids}-lock`} className={css.muted}>{strings.settings.lockedNote}</small>
      )}
      {remote ? (
        <fieldset className={css.permissions}>
          <legend>{strings.settings.permissionsLegend}</legend>
          <ConsentBox
            host={host || info.label}
            checked={consent}
            disabled={locked("consent")}
            onChange={onConsent}
          />
          <div className={css.consent}>
            <input
              id={`${ids}-resume-consent`}
              type="checkbox"
              checked={resumeConsent}
              disabled={locked("resume_consent") || !consent}
              aria-describedby={`${ids}-resume-consent-note`}
              onChange={(e) => setResumeConsent(e.target.checked)}
            />
            <div>
              <label htmlFor={`${ids}-resume-consent`}>{strings.settings.resumeConsent(host || info.label)}</label>
              <br />
              <small id={`${ids}-resume-consent-note`}>
                {strings.settings.resumeConsentDetails}
                {!consent && !locked("resume_consent") && ` ${strings.settings.resumeConsentNeedsJd}`}
                {locked("resume_consent") && ` ${strings.settings.lockedNote}`}
              </small>
            </div>
          </div>
        </fieldset>
      ) : (
        info.id !== "none" && <p className={css.muted}>{strings.settings.localNote}</p>
      )}
      <TestConnection provider={info.id} disabledReason={testBlock} />
      {remote && <small className={css.muted}>{strings.settings.budgetNote}</small>}
      <div className={css.row}>
        <Button variant="primary" disabled={!canEnable || (active && !dirty)} busy={save.isPending} onClick={() => submit(true)}>
          {strings.settings.saveEnable}
        </Button>
        <Button disabled={!canSave || !dirty} busy={save.isPending} onClick={() => submit(false)}>
          {strings.settings.save}
        </Button>
      </div>
      <div ref={statusRef} tabIndex={-1} role={formError ? "alert" : "status"} aria-live="polite">
        {formError ?? okMsg}
      </div>
    </div>
  );
}
