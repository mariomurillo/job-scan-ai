import { ApiError } from "../../api/client";
import { strings } from "../../strings";

/** User-facing text for any API error of the rewrite flow (no raw server text is shown). */
export function rewriteError(err: unknown): string {
  const t = strings.rewrite;
  if (!(err instanceof ApiError)) return t.export.generic;
  const code = err.code === "network_error" && err.status >= 500 ? "server_error" : err.code;
  const msg = t.export.errors[code] ?? t.facts.errors[code] ?? t.location.errors[code];
  if (!msg) return t.export.generic;
  const cur = err.details?.current;
  if (err.code === "fact_limit" && typeof cur === "number") return t.facts.limit.reached(cur);
  const blockers = err.details?.blockers;
  if (err.code === "rewrite_not_trustworthy" && Array.isArray(blockers)) {
    const parts = blockers.map((b) => t.blockerCodes[String(b)] ?? "").filter(Boolean);
    return parts.length ? `${msg} ${parts.join(" ")}` : msg;
  }
  return msg;
}

export function isCode(err: unknown, code: string): boolean {
  return err instanceof ApiError && err.code === code;
}
