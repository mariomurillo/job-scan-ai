import { http, HttpResponse } from "msw";
import type { PatchBody, Rewrite, UserFactIn, UserLocationIn } from "../api/rewriteTypes";
import { sampleEligibility, sampleRewrite } from "./rewriteFixtures";

const B = "/api/v1";
const err = (status: number, code: string, message: string, details?: Record<string, unknown>) =>
  HttpResponse.json({ error: { code, message, ...(details ? { details } : {}) } }, { status });

let store: Rewrite | null = null;

export function resetRewriteMock() {
  store = null;
}

/** Tests seed the in-memory draft (e.g. the user case with report_items). */
export function seedRewriteMock(rw: Rewrite) {
  store = rw;
}

function recompute(rw: Rewrite): Rewrite {
  const acc = rw.changes.filter((c) => c.decision === "accepted").length;
  const out = { ...rw, estimate: { ...rw.estimate, after_accepted: rw.estimate.before + acc * 6 } };
  out.implied = out.implied.map((i) => {
    const c = out.changes.find((x) => x.id === i.change_id);
    return c && c.decision !== "pending" ? { ...i, status: c.decision as "accepted" | "rejected" } : i;
  });
  return out;
}

const current = () => (store ??= sampleRewrite());

export const rewriteHandlers = [
  http.get(`${B}/scans/:id/rewrite/eligibility`, () => HttpResponse.json(sampleEligibility)),
  http.get(`${B}/scans/:id/rewrites`, () =>
    HttpResponse.json({
      items: store
        ? [{ id: store.id, scan_id: store.scan_id, status: store.status, engine: store.engine, created_at: store.created_at, updated_at: store.updated_at, before: 35, after_accepted: 35, after_all: 52, pending: store.changes.filter((c) => c.decision === "pending").length, applied_scan_id: null }]
        : [],
    }),
  ),
  http.post(`${B}/scans/:id/rewrite`, () => {
    store = sampleRewrite();
    return HttpResponse.json(store, { status: 201 });
  }),
  http.get(`${B}/rewrites/:rid`, () => HttpResponse.json(current())),
  http.patch(`${B}/rewrites/:rid`, async ({ request }) => {
    const body = (await request.json()) as PatchBody;
    const rw = current();
    const want = new Map((body.decisions ?? []).map((d) => [d.change_id, d.decision]));
    if ([...want.keys()].some((id) => !rw.changes.some((c) => c.id === id))) return err(422, "unknown_change", "Unknown change id.");
    const all = body.accept_all ? "accepted" : body.reject_all ? "rejected" : null;
    store = recompute({
      ...rw,
      changes: rw.changes.map((c) => {
        const d = want.get(c.id) ?? (all && c.decision === "pending" ? all : null);
        return d ? { ...c, decision: d } : c;
      }),
    });
    return HttpResponse.json(store);
  }),
  http.post(`${B}/rewrites/:rid/regenerate`, () => {
    store = sampleRewrite();
    return HttpResponse.json(store);
  }),
  http.post(`${B}/rewrites/:rid/apply`, () => HttpResponse.json({ scan_id: "scan-2", resume_id: "res-2", match_rate: 52 }, { status: 201 })),
  http.delete(`${B}/rewrites/:rid`, () => {
    store = null;
    return new HttpResponse(null, { status: 204 });
  }),
  http.post(`${B}/rewrites/:rid/export`, ({ request }) => {
    const f = new URL(request.url).searchParams.get("format") ?? "docx";
    if (f === "pdf") return err(501, "pdf_unavailable", "PDF export needs reportlab.");
    return new HttpResponse("synthetic resume", {
      headers: { "Content-Type": "text/plain", "Content-Disposition": `attachment; filename="resume-tailored-rw1.${f}"` },
    });
  }),
  // Plan 16c2 (assumed contract).
  http.post(`${B}/rewrites/:rid/facts`, async ({ request }) => {
    const body = (await request.json()) as UserFactIn;
    const rw = current();
    const bad = (code: string, field: string, details?: Record<string, unknown>) =>
      HttpResponse.json({ error: { code, message: "m", field, details } }, { status: 422 });
    const gap = rw.gaps.find((g) => g.canonical === body.canonical);
    const ids = body.entry_ids ?? [];
    if (!body.attested) return bad("fact_not_attested", "attested");
    if (rw.user_facts.some((f) => f.canonical === body.canonical)) return err(409, "fact_duplicate", "Duplicate.");
    if (!gap || gap.allowed_targets.length === 0) return bad("fact_unknown_skill", "canonical");
    if (!gap.allowed_targets.includes(body.target)) return bad(body.target === "skills" && gap.category !== "soft" ? "fact_no_skills_section" : "fact_target_not_allowed", "target", { allowed: gap.allowed_targets });
    if (ids.length === 0) return bad("fact_entry_required", "entry_ids");
    if (ids.length > 3 || new Set(ids).size !== ids.length || (body.target === "bullet" && ids.length > 1)) return bad("fact_entry_count", "entry_ids", { max: body.target === "bullet" ? 1 : 3 });
    const unknown = ids.find((i) => !rw.entry_options.some((o) => o.id === i));
    if (unknown) return HttpResponse.json({ error: { code: "entry_not_found", message: "m", field: "entry_ids", details: { entry_id: unknown } } }, { status: 404 });
    if (body.target === "bullet" && !body.statement?.toLowerCase().includes(body.canonical)) return bad("fact_without_keyword", "statement");
    if (rw.user_facts.length >= rw.facts_limit.current) return err(422, "fact_limit", "Limit.", { current: rw.facts_limit.current, hard_max: rw.facts_limit.hard_max });
    store = {
      ...rw,
      gaps: rw.gaps.filter((g) => g.canonical !== body.canonical),
      user_facts: [...rw.user_facts, { ...body, id: `u${rw.user_facts.length + 1}`, created_at: rw.created_at, has_number: /\d/.test(body.statement ?? ""), display: gap.display, needs_entry: false }],
    };
    return HttpResponse.json(store, { status: 201 });
  }),
  http.patch(`${B}/rewrites/:rid/facts/limit`, async ({ request }) => {
    const { max_facts: n } = (await request.json()) as { max_facts: number };
    const rw = current();
    if (n < rw.facts_limit.default || n > rw.facts_limit.hard_max) return err(422, "fact_limit_out_of_range", "Range.");
    if (n < rw.user_facts.length) return err(422, "fact_limit_below_count", "Below.");
    store = { ...rw, facts_limit: { ...rw.facts_limit, current: n } };
    return HttpResponse.json(store);
  }),
  http.delete(`${B}/rewrites/:rid/facts/:fid`, ({ params }) => {
    const rw = current();
    store = { ...rw, user_facts: rw.user_facts.filter((f) => f.id !== params.fid) };
    return HttpResponse.json(store);
  }),
  // Plan 17a2 (contract read from the backend).
  http.put(`${B}/rewrites/:rid/location`, async ({ request }) => {
    const body = (await request.json()) as UserLocationIn;
    const rw = current();
    const bad = (code: string, field: string) => HttpResponse.json({ error: { code, message: "m", field } }, { status: 422 });
    if (rw.status === "applied") return err(409, "rewrite_locked", "Locked.");
    if (!rw.location_needed && !rw.user_location) return err(409, "location_not_needed", "Has one.");
    if (body.attested !== true) return bad("location_not_attested", "attested");
    if (!/^[A-Z][A-Za-z .'-]{1,39}$/.test(body.city)) return bad("location_format", "city");
    if (!/^[A-Z]{2}$/.test(body.region) && !rw.location_options.includes(body.region)) return bad("location_format", "region");
    store = {
      ...rw,
      user_location: { ...body, created_at: rw.created_at },
      location_needed: false,
      report_items: rw.report_items.map((i) => (i.check_id === "searchability.contact_address" ? { ...i, status: "fixed", message: "Your confirmed location is in the contact line.", action: null } : i)),
    };
    return HttpResponse.json(store);
  }),
  http.delete(`${B}/rewrites/:rid/location`, () => {
    const rw = current();
    if (!rw.user_location) return err(404, "not_found", "Location not found.");
    store = { ...rw, user_location: null, location_needed: true };
    return HttpResponse.json(store);
  }),
];
