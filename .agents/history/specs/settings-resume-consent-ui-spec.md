---
status: archived
archived_at: 2026-12-27
---

# Technical Specification: GUI Permissions for Tailored CV Generation (`resume_consent`) in Settings

- **Document Path:** `docs/specs/settings-resume-consent-ui-spec.md`
- **Status:** Draft — Pending Approval
- **Scope:** `backend/app/llm/settings_store.py`, `backend/app/api/llm_settings.py`, `backend/app/api_schemas.py`, `frontend/src/features/settings/{ProviderForm,ProviderSelect,ConsentBox}.tsx`, `frontend/src/pages/SettingsPage.tsx`, `frontend/src/api/hooks.ts`, `frontend/src/strings.ts`, and Settings/Rewrite tests.

---

## 1. Problem Statement & Current Gaps

Users need to grant and revoke AI permissions for **Tailored CV Generation** (`resume_consent`) directly from the **Settings UI** without ever needing to call `PUT /api/v1/settings/llm` manually via `curl`.

Auditing the current backend + frontend code revealed **five concrete UX & behavioral gaps** that explain why users still had to fall back to the API:

1. **Env-Configured Provider Locks Out UI Consent (`settings_store.py:206-207` & `ProviderForm.tsx:73,146`):**
   - When `RESUMATCH_LLM_PROVIDER` is configured via `.env` (common in Docker setups, e.g., `RESUMATCH_LLM_PROVIDER=openrouter`), `_locked()` adds `"provider"` to `locked_fields`.
   - `ProviderForm.tsx:146` disables the `resume_consent` checkbox (`disabled={locked("provider")}`) AND `ProviderForm.tsx:73` refuses to send `resume_consent` in `PUT /api/v1/settings/llm`!
   - Meanwhile `settings_store.py:206-207` ignores DB-stored `resume_consent_at` whenever `source["provider"] == "env"`, forcing users to either edit `.env` + recreate containers OR struggle with API/env mismatch!
   - Notably, `consent` (JD) and `resume_consent` (CV) are **user privacy approvals**, NOT infrastructure settings — locking `provider` via env should prevent switching the active provider, **not** prevent the user from granting/revoking privacy consent in the GUI unless an explicit env override locks consent!
2. **Stale Local Checkbox State (`ProviderForm.tsx:30-31`):**
   - `useState(state.consent)` and `useState(state.resume_consent)` are never resynchronized when `state` updates from the server (e.g., after toggling consent on the Rewrite page or when revoking JD `consent` auto-revokes `resume_consent` in `settings_store.py:107`).
3. **Coupled Permission Dependency Not Enforced Visually (`ProviderForm.tsx:140-157`):**
   - In the backend, `resume_consent` only takes effect for CV generation when the provider is `usable` (which requires JD `consent == True` for remote providers), and revoking JD `consent` automatically revokes `resume_consent`.
   - In the UI, both checkboxes sit as plain ungrouped inputs with no clear hierarchy: a user can uncheck JD consent while CV consent stays checked visually, or enable CV consent without JD consent and still see "AI not available" on the Rewrite page.
4. **Missing Cache Invalidation Across Settings ↔ Rewrite (`frontend/src/api/hooks.ts`):**
   - Saving `resume_consent` in `SettingsPage` updates `["llm-settings"]`, but does **not** invalidate `["rewrite-eligibility"]`, so navigating back to a Rewrite tab can show stale `needs_resume_consent: true` until reload.
5. **No At-a-Glance Permission Summary in Settings:**
   - `ProviderSelect` and `SettingsPage` do not clearly display the two permission states (**Scan AI / JD** vs **Tailored CV AI / Resume**) for the active provider, nor explain clearly that local providers (Ollama) already have both permissions enabled locally with zero network egress.

---

## 2. Design Goals & Security Invariants

1. **Two Explicit, Separate Privacy Consents (Preserved):**
   - **Permission 1 — Job Description Analysis (`consent`):** Allows sending JD text to `<host>` for skill extraction during scans.
   - **Permission 2 — Tailored CV Generation (`resume_consent`):** Allows sending locally redacted resume bullets/summary (and optional redacted user-added bullets) to `<host>` for AI wording & summary synthesis. Never bundled silently into Permission 1; always requires an explicit opt-in click (unless local).
2. **GUI-First Consent Even When Provider Comes From `.env`:**
   - Setting `RESUMATCH_LLM_PROVIDER` in `.env` locks the active provider selection, **not** the user's ability to grant/revoke `consent` and `resume_consent` in Settings!
   - `RESUMATCH_LLM_REMOTE_CONSENT=true` / `RESUMATCH_LLM_RESUME_CONSENT=true` in `.env` continue to act as pre-granted env defaults (with `"consent"` / `"resume_consent"` explicitly listed in `locked_fields` **only** when those specific consent env vars are explicitly set, never merely because `RESUMATCH_LLM_PROVIDER` is set).
3. **Host-Scoped Revocation Maintained:** Changing `base_url` host continues to revoke both `consent` and `resume_consent` in both backend and UI.

---

## 3. Proposed Changes

### 3.1 Backend (`settings_store.py` & `api/llm_settings.py`)

1. **Decouple Env Provider Selection from DB Privacy Consent (`backend/app/llm/settings_store.py:194-212`):**
   ```python
   db_consent = bool(row and row.consent_at and row.consent_target == host_of(base_url))
   db_resume_consent = bool(
       row and row.resume_consent_at and row.resume_consent_target == host_of(base_url)
   )
   if not is_remote:
       consent = True
       resume_consent = True
   else:
       env_consent = source["provider"] == "env" and (
           settings.llm_remote_consent or settings.llm_allow_remote
       )
       env_resume_consent = source["provider"] == "env" and settings.llm_resume_consent
       consent = env_consent or db_consent
       resume_consent = env_resume_consent or db_resume_consent
   ```
   - Result: If a user sets `RESUMATCH_LLM_PROVIDER=openrouter` in `.env` (without setting `RESUMATCH_LLM_RESUME_CONSENT`), they can toggle `consent` and `resume_consent` freely via the Settings GUI, persisted cleanly in SQLite per `(provider, host)`!
   - Also keep `_locked()` accurate in `backend/app/api/llm_settings.py:67-75`:
     - Add `"consent"` to `locked_fields` **only** if `pid == active and settings.llm_provider and (settings.llm_remote_consent or settings.llm_allow_remote)`.
     - Add `"resume_consent"` to `locked_fields` **only** if `pid == active and settings.llm_provider and settings.llm_resume_consent`.
2. **Allow Saving `resume_consent` Without Requiring Provider Activation (`api/llm_settings.py:210-245`):**
   - Confirm `PUT /api/v1/settings/llm` with `{target: pid, resume_consent: true/false}` (and `provider` omitted or unchanged) succeeds even when `settings.llm_provider` is set in `.env` (already works when `activate.id == active`, add explicit test verifying it!).
   - If `body.resume_consent is True` and `consent` is still `False` for a remote provider, either require `consent` first (UI disables/guides) or return a clear `409 consent_required` unless `body.consent is True` in the same request — preventing confusing half-enabled states.

### 3.2 Frontend (`SettingsPage.tsx`, `ProviderForm.tsx`, `api/hooks.ts`, `strings.ts`)

1. **Dedicated "AI Permissions" Panel Inside `ProviderForm.tsx`:**
   - Replace the loosely styled checkboxes with a structured `<fieldset>` (`legend`: *"AI Data & Feature Permissions"*):
     - **Checkbox 1 — Job Description Scanning (`consent`):**
       - Label: *"Allow sending job descriptions to `<host>` for skill extraction."*
       - Disabled only if `locked("consent")`.
       - When unchecked, automatically unchecks `resumeConsent` in local state as well (mirroring backend revocation).
     - **Checkbox 2 — Tailored CV Generation (`resume_consent`):**
       - Label: *"Allow sending redacted resume text to `<host>` for AI tailored CV generation."*
       - Sub-description: clearly lists what is sent (redacted bullets, summary, optional redacted user-added bullets) and what is stripped locally (`[NAME]`, `[EMAIL]`, `[PHONE]`, `[URL]`, `[ADDRESS]`, `[COMPANY_n]`; never contact info, dates, or API keys).
       - Disabled if `locked("resume_consent")` OR (`remote && !consent`, with helper note *"Enable job description permission above first"*).
       - **Never disabled merely because `locked("provider")` is true!**
   - **State Synchronization:** Add `useEffect` syncing `consent` and `resumeConsent` whenever `state.consent` / `state.resume_consent` changes from server data.
   - **Immediate Save Support when Provider is Locked by Env:**
     - Ensure the *"Save"* button is enabled whenever `dirty` is true (including when only `resumeConsent` or `consent` changed while `locked("provider")` is true!), so users with `.env`-pinned providers can grant/revoke CV generation permission in one click!
2. **Active Permission Status Badges (`SettingsPage.tsx` / `ProviderSelect.tsx`):**
   - Show two compact status pills for the active provider:
     - `Scan AI: Active / Consent needed / Off`
     - `Tailored CV AI: Allowed / Permission required / Local (allowed) / Off`
3. **Query Cache Sync (`frontend/src/api/hooks.ts`):**
   - In `useSaveLlmSettings().onSuccess`, invalidate both `["llm-settings"]` AND `["rewrite-eligibility"]` so returning to the Rewrite screen immediately reflects the newly granted/revoked CV permission.

---

## 4. Verification Plan

- **Backend tests (`backend/tests/api/test_llm_settings_resume_consent.py`):**
  1. With `RESUMATCH_LLM_PROVIDER=openrouter` set via env (and `RESUMATCH_LLM_RESUME_CONSENT` unset), `PUT /api/v1/settings/llm` with `{target: "openrouter", consent: true, resume_consent: true}` succeeds (200), persists in DB, and `GET /api/v1/scans/{id}/rewrite/eligibility` returns `resume_consent: true, needs_resume_consent: false`.
  2. Revoking `resume_consent: false` via `PUT /api/v1/settings/llm` immediately returns `409 resume_consent_required` on `POST /api/v1/scans/{id}/rewrite` with `use_llm: true`, while `consent` (Scan AI) remains `true`.
  3. Revoking `consent: false` automatically revokes `resume_consent` too.
  4. Changing `base_url` host revokes both consents.
- **Frontend tests (`frontend/src/features/settings/__tests__/SettingsPage.test.tsx`):**
  1. Granting & revoking `resume_consent` directly in Settings UI sends `resume_consent: true/false` and invalidates `rewrite-eligibility`.
  2. When `provider` is in `locked_fields` (env-configured provider), `resume_consent` checkbox remains enabled and saveable (only disabled when `resume_consent` itself is in `locked_fields`).
  3. Unchecking JD `consent` visually clears `resume_consent` and disables it until JD consent is re-checked.
- **Manual Verification:** Open `http://127.0.0.1:5173/settings`, grant CV generation permission on OpenRouter/Gemini via GUI, navigate to a scan → Rewrite, and confirm the AI wording checkbox is auto-enabled without any `ResumeConsentBox` blocker or `curl` call.
