import { useEffect, useRef, useState } from "react";
import { ApiError } from "../../api/client";
import { useSetLocation } from "../../api/rewriteHooks";
import Button from "../../components/Button";
import { strings } from "../../strings";
import { rewriteError } from "./errors";

const STATE_CODE = "__state__";
const CITY_RE = /^[A-Z][A-Za-z .'-]*$/;
type Field = "city" | "region" | "attested" | "form";

interface Props {
  rid: string;
  options: string[];
  onClose: () => void;
}

export default function LocationForm({ rid, options, onClose }: Props) {
  const t = strings.rewrite.location;
  const set = useSetLocation(rid);
  const [city, setCity] = useState("");
  const [choice, setChoice] = useState("");
  const [code, setCode] = useState("");
  const [attested, setAttested] = useState(false);
  const [err, setErr] = useState<{ field: Field; text: string } | null>(null);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => ref.current?.querySelector<HTMLElement>("input")?.focus(), []);

  const submit = (ev: React.FormEvent) => {
    ev.preventDefault();
    const c = city.trim().replace(/\s+/g, " ");
    const region = choice === STATE_CODE ? code.trim().toUpperCase() : choice;
    if (!c) return setErr({ field: "city", text: t.fieldErrors.cityRequired });
    if (c.length < 2 || c.length > 40 || !CITY_RE.test(c)) return setErr({ field: "city", text: t.fieldErrors.cityFormat });
    if (!choice) return setErr({ field: "region", text: t.fieldErrors.regionRequired });
    if (choice === STATE_CODE && !/^[A-Z]{2}$/.test(region)) return setErr({ field: "region", text: t.fieldErrors.stateFormat });
    if (!attested) return setErr({ field: "attested", text: t.errors.location_not_attested ?? "" });
    setErr(null);
    set.mutate(
      { city: c, region, attested },
      {
        onSuccess: onClose,
        onError: (e) => {
          const api = e instanceof ApiError ? e : null;
          const text = rewriteError(e);
          if (api?.code === "location_format") setErr({ field: api.field === "region" ? "region" : "city", text: api.field === "region" ? t.fieldErrors.regionFormat : t.fieldErrors.cityFormat });
          else if (api?.code === "location_not_attested") setErr({ field: "attested", text });
          else setErr({ field: "form", text });
        },
      },
    );
  };
  const trap = (e: React.KeyboardEvent) => {
    if (e.key === "Escape") return onClose();
    if (e.key !== "Tab") return;
    const f = [...(ref.current?.querySelectorAll<HTMLElement>("input,select,button:not([disabled])") ?? [])];
    const first = f[0], last = f[f.length - 1];
    if (!first || !last) return;
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  };
  const msg = (f: Field) => err?.field === f && <div role="alert" id={`loc-err-${f}`} style={{ color: "var(--color-fail)" }}>{err.text}</div>;
  const bad = (f: Field) => err?.field === f;
  return (
    <div style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,.4)", display: "grid", placeItems: "center", zIndex: 50 }}>
      <div ref={ref} role="dialog" aria-modal="true" aria-labelledby="loc-title" onKeyDown={trap} style={{ background: "var(--color-surface)", padding: "var(--space-4)", borderRadius: "var(--radius)", width: "min(520px, 92vw)" }}>
        <h2 id="loc-title" style={{ marginTop: 0 }}>{t.title}</h2>
        <p>{t.intro}</p>
        <form onSubmit={submit} noValidate>
          <div style={{ marginBottom: 8 }}>
            <label htmlFor="loc-city">{t.cityLabel}</label>{" "}
            <input id="loc-city" value={city} maxLength={40} autoComplete="address-level2" onChange={(e) => setCity(e.target.value)} aria-invalid={bad("city")} aria-describedby={bad("city") ? "loc-err-city" : undefined} />
            {msg("city")}
          </div>
          <div style={{ marginBottom: 8 }}>
            <label htmlFor="loc-region">{t.regionLabel}</label>{" "}
            <select id="loc-region" value={choice} onChange={(e) => setChoice(e.target.value)} aria-invalid={bad("region")} aria-describedby={bad("region") ? "loc-err-region" : undefined}>
              <option value="">{t.regionPlaceholder}</option>
              <option value={STATE_CODE}>{t.stateCodeOption}</option>
              {options.map((o) => <option key={o} value={o}>{o}</option>)}
            </select>
            {choice === STATE_CODE && (
              <div style={{ marginTop: 4 }}>
                <label htmlFor="loc-code">{t.stateCodeLabel}</label>{" "}
                <input id="loc-code" value={code} maxLength={2} autoComplete="address-level1" onChange={(e) => setCode(e.target.value.toUpperCase())} aria-invalid={bad("region")} aria-describedby={bad("region") ? "loc-err-region" : undefined} style={{ width: "4ch" }} />
              </div>
            )}
            {msg("region")}
          </div>
          <label style={{ display: "block", margin: "8px 0" }}>
            <input type="checkbox" checked={attested} onChange={(e) => setAttested(e.target.checked)} aria-describedby={bad("attested") ? "loc-err-attested" : undefined} /> {t.attestLabel}
          </label>
          {msg("attested")}
          {msg("form")}
          <p style={{ color: "var(--color-muted)" }}>{t.privacy}</p>
          <div style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}>
            <Button onClick={onClose}>{t.cancel}</Button>
            <Button variant="primary" type="submit" busy={set.isPending}>{t.submit}</Button>
          </div>
        </form>
      </div>
    </div>
  );
}
