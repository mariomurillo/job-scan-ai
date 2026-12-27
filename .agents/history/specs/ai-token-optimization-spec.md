---
status: archived
archived_at: 2026-12-27
---

# Technical Specification: AI Token Consumption Optimization (Scan & Tailored CV Generation)

- **Document Path:** `docs/specs/ai-token-optimization-spec.md`
- **Status:** Draft — Pending Approval
- **Scope:** `backend/app/llm/{prompt,_common,openai_compat,openai,gemini,anthropic,ollama,http,base}.py`, `backend/app/services/scan_service.py`, `backend/app/rewrite/{llm_prompt,llm_step,redact}.py`, `backend/app/api/llm_settings.py`, `backend/app/db/models.py` (optional cache table or in-memory LRU).

---

## 1. Current State & Forensic Token Audit

Auditing the live AI consumption paths reveals seven concrete sources of avoidable token burn across **Scan** and **Tailored CV Generation**:

| # | Location | Current Behavior | Token Waste Impact |
|---|---|---|---|
| 1 | `rewrite/llm_step.py` + `rewrite/llm_prompt.py` | Runs **up to 3 separate sequential LLM calls** per CV rewrite (Call A bullets, Call B summary, Call C skills), resending raw `job_description` up to `12,000 + 8,000 + 8,000 = 28,000` chars (~7,000 input tokens) per rewrite. | **Highest waste (~60–75% of total rewrite input tokens).** |
| 2 | `rewrite/llm_prompt.py:183` & `redact.py:113-143` | Call A sends **all** `payload.items`, including `locked: true` items the LLM is forbidden to edit, AND sends `role == "summary"` items in Call A even when `compose_summary=True` causes Call B to immediately overwrite them. | ~20–35% redundant input & output tokens in Call A. |
| 3 | `llm/prompt.py:11`, `_common.py:57`, `gemini.py:22`, `ollama.py:18` | Global `MAX_OUTPUT_TOKENS = 8192` is sent for **every** task (even `POST /settings/llm/test`, 45–85 word summary synthesis, and 15-skill categorization), and OpenAI/OpenRouter/Gemini do **not** cap reasoning/thinking tokens. | Reasoning models burn thousands of hidden `reasoning_tokens` (see `context.md` lesson #3) and over-reserve rate-limit quota. |
| 4 | `services/scan_service.py:194-215` | No cache/deduplication for identical `(sha256(normalized_jd), provider, model)` across scans. Re-scanning a new CV against the same JD fires a full LLM extraction every time. | 100% redundant scan LLM calls on iterative CV tailoring loops. |
| 5 | `llm/prompt.py:44` | Sends raw JD up to `12,000` chars without stripping boilerplate sections (EEO/legal disclaimers, perks/benefits, application instructions, excessive whitespace). | ~25–45% non-skill JD noise tokens on every scan. |
| 6 | `llm/_common.py:55`, `gemini.py:17`, `anthropic.py:18` | Static system instructions and dynamic JSON `DATA` are concatenated into a single `user` message, preventing automatic provider prompt-prefix caching (`system` / `systemInstruction` / `cache_control`). | Loses 50–90% cached-input discount on repeated calls. |
| 7 | `llm/_common.py`, `rewrite/llm_step.py`, `scan_service.py` | Response `usage` metadata (`prompt_tokens`, `completion_tokens`, `reasoning_tokens`, `cached_tokens`) is discarded; no telemetry or budget visibility exists. | Impossible to measure regressions or show savings. |

---

## 2. Design Goals & Non-Negotiable Invariants

1. **Zero Regression in Factual Grounding & Privacy:** Every rewrite edit still passes `redact_for_llm`, `verify_item`, and `enforce_draft(..., complete=True)`. No resume text, PII, or API keys are ever logged.
2. **Zero Regression in Extraction/Rewrite Quality:** Compact JD digests and pre-filtering MUST preserve ATS match accuracy and executive prose quality.
3. **Target Token Reduction:**
   - **Scan (first time on a JD):** ≥35% fewer input tokens and bounded output/reasoning tokens.
   - **Scan (repeat JD with same provider/model):** **100% reduction** (0 tokens via deterministic JD extraction cache).
   - **Tailored CV Rewrite:** **≥65–80% fewer total tokens** per rewrite.

---

## 3. Proposed Technical Design

### 3.1 Per-Task Output Token Budgets & Reasoning Caps (`app/llm/`)

Replace the single global `MAX_OUTPUT_TOKENS = 8192` with task-specific caps passed through `complete(..., max_tokens=...)` / `extract(...)`:

| Task | `max_tokens` (standard models) | Reasoning / Thinking Cap | Temperature |
|---|---|---|---|
| `settings_test` (`POST /settings/llm/test`) | `256` | `low` / `thinkingBudget: 0` | `0` |
| `scan_extract` (JD skills extraction) | `1024` (or `2048` if reasoning model) | `reasoning: {"effort": "low"}` (OpenRouter), `reasoning_effort: "low"` (OpenAI o-series/GPT-5+), `thinkingConfig: {"thinkingBudget": 0}` (Gemini 2.5 Flash) | `0` |
| `rewrite_edits` (Call A bullet polish) | `min(2048, 96 * len(editable_items) + 128)` | `low` / `0` | `0.2` (or `0`) |
| `summary_synthesis` (Call B summary) | `384` | `low` / `0` | `0.2` |
| `skill_categorization` (Call C skills) | `512` | `low` / `0` | `0` |

- Add `temperature: 0` (when supported by the model; omit for reasoning models that reject `temperature`) and optional `system_prompt` parameter to `BaseAdapter._request` / `chat_body` so instructions live in `role: "system"` (`systemInstruction` in Gemini, `system` in Anthropic) to unlock provider-side prefix caching.
- Keep `OpenAICompatExtractor` fallback safe: if an OpenRouter/OpenAI-compat model rejects `reasoning` or `temperature` with HTTP 400 (`bad_request`), strip optional tuning fields on the single fallback retry.

### 3.2 Scan Path Optimization (`app/llm/prompt.py`, `app/services/scan_service.py`)

1. **Deterministic JD Pre-Trimming (`trim_jd_for_llm(job_text, max_chars=7000)`):**
   - Collapse repeated blank lines/spaces and strip trailing boilerplate sections matching known non-skill headings (`Equal Opportunity Employer`, `EEO`, `Benefits & Perks`, `Compensation & Benefits`, `How to Apply`, `About Us` when > 600 chars and no skill keywords appear) before slicing.
   - Lower scan `MAX_JD_CHARS` default from `12_000` to `7_000` chars (~1,750 tokens), preserving Requirements / Qualifications / Responsibilities sections first when truncating.
2. **JD Extraction Cache (`llm_jd_cache`):**
   - Key: `(sha256(normalized_job_text), resolved.provider, resolved.model, PROMPT_VERSION)`.
   - Storage: lightweight SQLite table (or bounded TTL/LRU table in `jobscan.db`, max 200 rows, auto-pruned, storing **only** `{hash, provider, model, skills_json, created_at}` — zero resume data, zero API keys).
   - On cache hit in `scan_service._extract_llm`: return cached `record` with `warnings=[f"llm:{provider}"]` in < 1 ms and **0 LLM tokens**.
   - Bypass cache only on explicit `POST /settings/llm/test`.
3. **Concise Scan Prompt:** Keep the prompt tight (~85 tokens) and instruct the model to skip skills already trivially listed as duplicates and cap at `<= 40` distinct skills (`MAX_SKILLS` kept at `100` for parser compatibility).

### 3.3 Rewrite Path Optimization (`app/rewrite/redact.py`, `llm_prompt.py`, `llm_step.py`)

1. **Replace Raw 28,000-Char JD with Structured `jd_target` Digest (~150–250 tokens):**
   - Instead of sending `job_description` verbatim in Calls A, B, and C, build a compact, redacted `jd_target` object directly from `JobAnalysis`:
     ```json
     {
       "title": "Senior Backend Java Engineer",
       "required_skills": ["Java", "Spring Boot", "PostgreSQL", "Microservices", "REST APIs"],
       "preferred_skills": ["Kafka", "Docker", "Kubernetes", "AWS"],
       "domain_keywords": ["observability", "high-throughput", "distributed systems"]
     }
     ```
   - Cap to top 15 required skills, top 15 preferred skills, and top 12 `other` domain keywords (all passed through `redact_text` so candidate PII/company names never leak even if mentioned in the JD).
   - **Savings:** Drops JD payload from ~7,000 tokens across 3 calls down to ~200 tokens (~97% reduction in JD input tokens).

2. **Never Send Uneditable or Overwritten Items in Call A:**
   - **Omit `locked: true` items** from `DATA.items` in `build_rewrite_prompt` (they cannot be modified and only consume input tokens).
   - **Skip `role == "summary"` items in Call A** whenever `do_compose_summary=True` (since Call B replaces the entire summary).
   - **Smart Bullet Selection Filter (`select_bullets_for_polish`):**
     - Always include `user_fact` bullets (when `polish_user_facts=True`), bullets with first-person pronouns, weak/gerund/noun leads, grammar/typo flags, or alias-alignment opportunities against `allowed_terms`, plus bullets from the 4 most recent entries.
     - Skip already-clean, short bullets from older entries (`> 4` entries back) that already start with a strong action verb, have no hygiene flags, and have no `allowed_terms` alias upgrade.
     - Cap Call A editable batch at `MAX_EDITABLE_ITEMS = 25` (prioritizing recent roles & items needing polish).

3. **Concise System Prompts & Call Consolidation:**
   - Trim verbose prose examples in `BULLET_POLISH_INSTRUCTIONS`, `SUMMARY_SYNTHESIS_INSTRUCTIONS`, and `SKILL_GROUPS_INSTRUCTIONS` by ~35% while preserving every strict grounding rule and prompt-injection fence.
   - **Optional Single-Call Combined Mode (Phase 2 of this spec):** For providers supporting `json_schema`, allow combining Call A + Call B into a single `rewrite_bundle` schema (`{"edits": [...], "summary": "..."}`) when both are needed, eliminating a full round-trip + duplicate system prompt + duplicate `jd_target` (~35% extra savings + ~50% lower latency), while keeping graceful fallback to separate calls on `json_object` fallback or schema failure.

4. **Safe Token Usage Accounting (`LlmUsage`):**
   - Parse provider response `usage` dict (`prompt_tokens`, `completion_tokens`, `total_tokens`, `cached_tokens`, `reasoning_tokens`) in `BaseAdapter._usage(data)` (mapping Gemini `usageMetadata`, Anthropic `usage`, OpenAI/OpenRouter `usage`).
   - Log numeric-only metrics: `llm_usage op=scan|rewrite_a|rewrite_b|rewrite_c provider=... model=... in_tok=... out_tok=... reason_tok=... cache_hit=...` (never any text).
   - Expose aggregate `llm_usage` (`{input_tokens, output_tokens, calls, cache_hits}`) optionally on `RewriteOut` / `ScanReport` metadata (non-breaking optional field) so users can observe consumption.

---

## 4. Verification Plan

- **Unit tests (`backend/tests/llm/test_token_optimization.py`):**
  1. `trim_jd_for_llm` strips EEO/benefits boilerplate while keeping Requirements/Qualifications intact.
  2. JD cache hit skips `extractor.extract()` on repeat scan with same JD + provider + model, and misses when model/provider changes.
  3. `build_rewrite_prompt` excludes `locked=True` items, excludes summary items when `compose_summary=True`, and sends compact `jd_target` (< 1,500 chars) instead of raw 12,000-char JD.
  4. Per-task `max_tokens` and `system` message split are asserted for OpenAI, OpenRouter, Gemini, Anthropic, and Ollama adapters.
  5. `LlmUsage` parser handles OpenAI, OpenRouter, Gemini, Anthropic, and missing usage blocks without raising; zero PII in logs.
- **Regression:** Full `tests/security/`, `tests/rewrite/test_adversarial_llm.py`, and `tests/llm/` pass with zero weakening of privacy or grounding invariants.
