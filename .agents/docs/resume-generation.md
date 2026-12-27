# Resume generation (improved CV)

The generator builds a tailored version of your resume for one job description. The API defaults to local, deterministic generation. The web app preselects AI wording for a ready local provider or a remote provider with your prior resume consent. You can uncheck it before generating. This page explains what it does, what it refuses to do, what leaves your computer if you switch AI wording on, and how it is exported.

## Three commitments

1. **Nothing is invented.** Every fact in the output comes from your resume, from an implied skill you accepted, or from a fact or location you confirmed yourself. An independent fail-closed verifier (`backend/app/rewrite/checker.py` and `enforce.py`) re-checks the draft after generation, after every decision, and again right before export; structural violations discard the draft, and item-level violations revert that item. Numbers, dates, degrees, employers, titles, skills, and any word that makes a seniority, scale, or management claim (for example `senior`, `global`, `proven`, `every week`, `remote`, `led`, `managed`) must exist in the source text. Deterministic hygiene proposes reviewable fixes for closed-list technical typos and broken lead verbs (and flags suspected inverted latency/response-time metrics as `pending` changes for your explicit confirmation), while the optional AI step may only add words from a closed list of grammatical connectors and non-escalating engineering execution verbs (`backend/app/rewrite/glue.py`).
2. **Canonical ATS structure and reverse-chronological order.** Sections normalize to canonical ATS order (`Contact -> Professional Summary -> Skills / Technical Skills -> Professional Experience -> Projects -> Education -> Certifications / Certifications, Training & Awards -> Additional Information`), and dated experience entries normalize to reverse-chronological order (most recent first, with promoted jobs consolidated under the single `Professional Experience` heading and short overlapping training engagements grouped under `Certifications, Training & Awards`). Bullets inside one entry and skills inside one non-spoken category reorder by job relevance as reviewable changes, while spoken-language groups (`Languages: English, Spanish`) stay isolated from technical skill insertions.
3. **Your resume does not leave the machine without consent, and contact data never leaves.** With the default settings there is no network access at all.

What it will never do: write new experience for you, invent metrics or skills, write cover letters, or handle languages other than English (`unsupported_language`).

## Why a resume is sometimes refused

A resume is refused (`rewrite_not_trustworthy`) when its structure cannot be read reliably: no experience section, no dated entries, job history hidden inside another section, an uncertain multi-column reading order, too little text (scanned PDF), too much unassigned text, or a language other than English (`unsupported_language`). Fix it by pasting the resume as text, uploading a one-column DOCX, or uploading an English version. Tables, columns and text boxes are normalised to a single column and the change is shown to you.

## Implied skills

An implied skill is one your resume does not write but that follows from one it does (for example Spring Boot implies Spring, which implies Java). Only the curated, versioned list in [implications.md](implications.md) counts; the AI never proposes one. Each card shows the chain and the sentence from your resume it starts from. Accept it only if it is true for you: it is then written as `Spring Boot (Java)` in a bullet and as `Java` in the skills list. If you reject it, the skill moves to the "Missing skills you may have" panel, and it is absent from the export. If you add the same skill as your own fact, your fact wins and the implied proposal is dropped, so the skill is never written twice.

## Adding your own experience

For a skill the job asks for and your resume does not show, you can declare that you really used it, and say where. Which skills are offered: hard and soft skills named in the job description, including the ones the optional AI extraction found (but never loose keywords, which are listed as "Other keywords from the posting" without a button). Every declaration needs at least one experience from your resume: up to 3 for "In the skills list", exactly one for "As a new bullet in that experience". A soft skill can only be added as a bullet with a real example. If your resume has no skills section, only the bullet is offered.

The experience you pick is your evidence. It is stored and shown in the review ("Used at: ..."), but it is not printed next to the skill in the skills list: the visible place is the bullet under that experience. A bullet is one plain sentence (20 to 240 characters, English) that must name the skill and may not contain dates, degrees, contact details, another skill, or a company or product name that is not already in your resume. It is labelled "Added by you", and you must tick that it is true and that you can explain it in an interview. Adding a bullet to a draft runs locally. When you copy it into a new draft with AI wording enabled, the provider can suggest a grammar edit. The app masks detected personal details and employer names first. Reject the suggestion to restore your original sentence. Set `options.polish_user_facts=false` to exclude these statements from polishing. Other eligible resume text still goes to the provider when AI wording is enabled. Skill-list facts (`target="skills"`), `entry_ids`, `entry_fps`, attestation metadata, and experience labels never leave the machine, and application logs never record resume prose or user-fact statements at any level (only the skill's canonical name may appear). API: `POST /api/v1/rewrites/{id}/facts` takes `entry_ids` (list; the old single `entry_id` of the previous version no longer exists).

For a soft skill, select the job where you used it and describe an action you actually took. **Suggest wording with AI** uses your note or the sentence you already wrote to suggest one English bullet. You can review the suggestion, put it in the statement field and edit it. You still need to confirm that the final statement is true before adding it. If the provider is unavailable or its answer fails verification, you can finish the statement manually.

Write your note in English or Spanish. You can use the note alone or preview and include redacted excerpts from the experience you selected. The request excludes the full CV, the job description and other experiences. Remote providers require your current resume consent. The app checks that it can add the proposed bullet to your current draft before it shows the wording. The note can describe a real action missing from the original CV. You still decide whether the statement is true and save it yourself. See the [provider guide](llm-providers.md) for privacy details.

Skills that the AI extracted from the job text are confirmable only after a filter on the name (R1): it must appear literally in the job text, be at most 5 words, and contain no dates, numbers or versions (`Java 17` is refused; pasted forms such as `k8s` or `oauth2` pass), degrees, contact data, level or contract words (`senior`, `preferred`, `MBA`), company-type words (`Inc`, `Industries`), instruction-like words (`ignore`, `instructions`), the name of the company or the job title, or claim words of the fact checker (`knowledge` is one). Known limit, stated honestly: a soft skill whose phrase contains one of those words, such as `knowledge sharing`, is currently not confirmable. A company name the job does not state as its company can slip through when it has no corporate suffix; the user is the one who attests the declaration. Matching is literal against the job text, while the score uses stems, so a confirmed skill may count under a related spelling.

What happens when you regenerate: every fact is checked again. If the experience it belongs to changed (company, title or dates differ) or became ambiguous, the fact is dropped and the draft carries the `fact_dropped` notice with the count; if the entry only moved to another position with an identical fingerprint, the fact is kept and re-linked. Facts saved before experiences were required are kept and shown with `needs_entry`; they are not copied to new drafts and must be removed and added again. Duplicates and soft skills in the skills list from old drafts load and are shown but are discarded when copied. A damaged stored list never breaks the draft: invalid entries are skipped. If you exclude a skill in the scan after confirming it, the fact stays as long as the skill is still in the job text. The first limitation known: a job your resume lists under an unknown heading is not recognized as an experience, so it cannot be chosen (see plan 19).

Each draft allows 10 confirmed facts by default. The limit is stored with the draft and you can raise it from the same screen where the "You reached the limit of N facts for this draft." message appears, up to an absolute cap of 50 that cannot be changed. Raising it changes nothing else in the draft: the engine and the verifier are untouched, and the estimate still shows "From your resume only" next to what your facts add. API: `PATCH /api/v1/rewrites/{id}/facts/limit` with `{"max_facts": 10..50}` returns the draft; `facts_limit: {current, default, hard_max}` is part of every draft. Errors: `fact_limit_out_of_range` (422), `fact_limit_below_count` (422, lowering below the number of facts you already have), `rewrite_locked` (409, applied draft). `fact_limit` (422) carries `details: {current, hard_max}`. A new draft created with `copy_facts_from` inherits the source draft's limit (never above the cap).

## Jobs under a non-standard heading (promotion)

Some resumes put the current job under a heading such as `Additional Information`, `Other` or `Professional Activities`. The scan report keeps warning about that heading (the scan is not changed). The generator, on the other hand, recognises the job and treats it as work experience: it can take your declared skills, it is trimmed like any other entry, and it is consolidated under the single `Professional Experience` heading in reverse-chronological order alongside your other dated entries. Its id is `p1`, `p2`, ...; the other entries keep their ids. The review shows a notice when this happened.

A block is promoted only when ALL of this holds: it sits in a section with an unknown heading, or under a title-like line inside the last sections (Skills, Education, ...); its header has a date range and at least 3 letters of title or company (in a multi-column PDF a job-title word is also required); it has at least one bullet (a `(cid:N)` glyph bullet counts; in DOCX/PDF, where the bullet marker is lost, a sentence of 6 or more words counts); and it does not look like education, certification, award, publication, training, reference or student work. It is never promoted under volunteering, projects, education, certifications, languages, interests or references headings, never in a sidebar PDF with an uncertain reading order, and never more than 8 blocks per zone. Doubtful blocks are left where they were and the review says so (`experience_not_promoted`).

Promoted jobs always render under the single canonical `Professional Experience` heading (if the source section was mixed, any remaining non-job lines such as `Languages: ...` stay under their original heading; empty leftover headings are omitted), so the exported file never has two Experience headings. Limits: a dated `Project Lead` or a certification line with a range and bullets can look exactly like a job and be promoted (both are listed as known misses in the tests; the review always shows the notice); a DOCX/PDF job with a single bullet and no marker is ambiguous with a header line and is not promoted; a long PDF export may break the page between a job title and its dates, in which case a re-scan reads fewer entries. Drafts created under an older `MODEL_VERSION` (`< 3`) show `rewrite_outdated` once: regenerate (confirmed facts are re-validated and remapped onto v3 entries automatically). If a job still does not appear, put it under an `Experience` heading in your CV.

## Adding your location

The report warns when a resume has no address (`searchability.contact_address`). The generator cannot invent one, but you can confirm it: a city plus a two-letter state code (`Austin`, `TX`) or a country from the parser's closed list (`Bogota`, `Colombia`).

- Letters only (ASCII, plus space, dot, apostrophe and hyphen), city 2 to 40 characters. No digits, street, ZIP code, email, link or free text, so the exported file always parses back as an address.
- One location per draft, and only when the original resume shows none (`409 location_not_needed` otherwise).
- It is a draft item with `origin="user"` and `op="user_contact"`, born accepted, shown as its own change (`c_location`) and removable: rejecting it, or `DELETE`, takes it out of the file. The verifier keeps every other contact item copy-only; an address you did not give, a modified contact item, a second location or a location without your confirmation is reverted or the draft is discarded.
- It is saved only in the draft (`rewrites.user_location_json`), never copied to the resume or the scan, never sent to an AI provider (masked and excluded from every prompt), never written to logs or error messages.
- Export puts it on the contact line of the body (`mail | phone | Austin, TX`), never in a header or footer. The tailored resume's new scan then passes the address check.

`PUT /api/v1/rewrites/{id}/location` with `{"city","region","attested":true}` returns the regenerated draft (decisions kept); `DELETE` removes it (`404` if there was none). Errors: `location_not_attested`, `location_format` (field `city` or `region`), `location_not_allowed`, `location_not_needed` (409), `rewrite_locked` and `rewrite_outdated` (409), `location_rejected`. The draft shows `user_location`, `location_needed` and `location_options` (the countries for a selector).

## Length and pages

The report asks for 400 to 1,000 words and at most two pages. The generator (option `fit_length`, on by default; `condense` is an old alias) never forces this:

- Over 1,000 words: it proposes dropping bullets, each one a pending change (`c_drop_<item id>`) you can reject to get the bullet back. Only bullets that name no skill from the job posting and contain no figure can go, plus exact duplicate bullets. It never removes entries, job headers, education, certifications, projects, the summary, skills, your own facts or location, or AI-reworded bullets. It starts with the oldest entry and the last bullet, leaves the two most recent entries for a second pass, keeps at least two bullets per entry and proposes at most 40 drops. If the score estimate would fall, the drops are undone.
- `length.status`: `ok`, `fixed`, `partly_fixed`, `too_long_unfixable` or `too_short_info`. Below 400 words it only informs: add real experience with the facts form. Word counts are the same counts a re-scan computes on the preview text.
- Pages: the estimate is conservative (Helvetica widths) and always labelled as an estimate. Standard (`normal`) layout uses 10.5 pt body text (10.0 pt metadata) and 15.0 mm margins. If the estimate exceeds two pages, the first proposal is the change `c_density`, switching to `compact` layout (10.0 pt body text, 9.5 pt metadata, 12.7 mm margins; the text does not change); if that is not enough, more bullet drops follow. The ATS legibility floors are 10.0 pt body text and 12.7 mm (half-inch) margins and come from code, never from the stored draft. Accepting `c_density` makes the DOCX/PDF export and the apply step use the compact layout; otherwise the standard layout is used.
- `pages.status`: `in_range`, `fixed`, `partly_fixed`, `too_long_unfixable`. The final page count of a re-scan depends on the word processor.

## Report recommendations

Every warning or failure of the scan report appears in the draft as a report item (`report_items`, in report order, once per check). Each item says one of: `fixed` (the template or accepted changes solve it), `proposed` (pending changes would solve it, review them), `needs_input` (we need a detail from you, for example your location), `cannot_fix` (it would require inventing content; the message says what you can do in your own file) or `not_applicable`.

- Text checks (summary, section headings, job title, address, word count) are verified by running the same check as a real scan on the draft text: accepted changes give `fixed`, pending ones give `proposed`. If the check would still not pass, the item is `cannot_fix`.
- Rejecting every change of an item turns it into `cannot_fix` ("You declined this change.").
- Email, phone, LinkedIn, measurable results, dates and education are never added or changed.
- Items are computed on every view and never stored. They only quote check metadata, never your resume text.

## What cannot be fixed without inventing, and why

These report warnings stay `cannot_fix` on purpose; the only remedy is in your own file:

| Check | Why the generator does not touch it |
|---|---|
| Email, phone, LinkedIn/web presence | Contact data is copy-only. The location is the one exception: it is short and checked against a closed list. |
| Measurable results | A figure we did not read in your resume would be a made-up number. Use "Add experience" to confirm a real figure. |
| Dates, education, job level, resume tone | We never rewrite dates or degrees, and tone phrases are your own words. They are quoted (at most five) so you can change them. |
| Missing section headings or a missing summary | A section with nothing in it cannot be created; a summary is only composed from skills already in your resume. |
| Over 1,000 words or two pages with nothing safe to drop | Every remaining bullet names a job skill or a figure, or removing one would leave an entry with fewer than two bullets. We never remove a whole job. |
| Under 400 words | Only information is given: add real experience with the facts form. |

## How reliable are the statuses and the estimates

- **`fixed` is checked, not assumed.** For text checks (address, summary, headings, title, word count) the item is `fixed` only if the same check, run on the accepted draft text exactly as a re-scan would, no longer warns or fails. `proposed` is checked the same way against the text with every pending change accepted. Formatting rows (fonts, font size, tables, columns, images, header/footer) are `fixed` because the template always writes a clean file; the tests re-scan real DOCX and PDF exports (also with compact layout) and confirm it.
- **Words** are exact for the text preview and nearly so for TXT (the same counter as the scan). A re-scanned DOCX or PDF can differ by a few words (symbols, hyphenation), so the tests accept up to 2 %.
- **Pages are an estimate**, always labelled: Helvetica glyph widths, line breaking, spacing and a safety margin. Against the real PDF output on the synthetic corpus it never undercounted and is sometimes one page high (for example 3 estimated, 2 real). Word and your own fonts may differ.
- **DOCX page count gap.** A DOCX file stores no real page count (its `docProps/app.xml` says `Pages=1`), so a re-scanned DOCX always reports one page and `formatting.page_count` passes by construction. Only PDF is measured. Treat the estimate as the number to trust and open the file in your word processor to confirm.
- **Parser quirk (known, not fixed).** The scan's address check also accepts a five-digit number or a "Word, XX" pattern in the first twelve lines, so a bullet such as "for 31676 users" or "Docker, CI" near the top can be read as an address, and then no location is requested. The scan reports it the same way, so the report and the draft agree. Fixing it would change scan results and the golden snapshots, so it is left as is and pinned in `test_plan17_known_gaps.py`.
- DOCX and PDF files are reproducible (fixed archive timestamps), so an apply retry always finds the same resume.

## Reading the score

The before and after figures are our own estimate with the same engine as the scan; they say nothing about any other applicant tracking system. "From your resume only" excludes what you added yourself. The score often does not rise because the requirements that are missing are missing: the generator will not invent them (they appear in "Missing skills you may have", where you can declare the ones you really have).

## Labels

Moved, Reworded (deterministic hygiene and AI), New summary (from your resume), Implied, Added by you, Surfaced, Shortened, Removed, Heading renamed, Format fixed (including canonical section and reverse-chronological entry normalization), Your location (the confirmed city, written by you) and Layout (the `c_density` change switching from standard 10.5 pt / 15.0 mm geometry to compact 10.0 pt / 12.7 mm geometry; display label strings in `explain.py`). Every label is a change you can accept or reject; export unlocks when none is pending. You are responsible for the truth of the final document.

## Optional AI wording

Off by default when using an unconsented remote provider (auto-enabled in the UI only when a local Ollama model or an already-consented remote provider is ready). When `use_llm=True`, the AI polishes editable and reordered bullets (plus redacted user-added bullet statements when `polish_user_facts=True`, default `True`), synthesizes a cohesive 3–4 line (`45–85` word) tailored `Professional Summary` grounded strictly in your resume's verified titles, skills, and deterministic years of experience, and optionally groups oversized flat technical skill lists into verified categories. Every suggestion goes through the same fail-closed verifier, is shown as a pending change, and is discarded if it invents any fact. Adding or removing confirmed facts or a location (`rebuild()`) re-verifies and preserves previously verified AI edits instead of wiping them. If the provider fails, you get the deterministic draft with the warning `llm_unavailable`.

What is sent, only with `use_llm=True` and, for a remote provider, after explicit `resume_consent` (see [llm-providers.md](llm-providers.md)):

- the redacted text of editable/reordered resume bullets, user-added bullet statements (unless `polish_user_facts=False`), summary context (existing summary sentences, verified job titles, verified skill names, and deterministic years of experience), and the masked job description (capped at 12,000 characters for bullet polishing and 8,000 characters for summary synthesis);
- with these replaced locally before sending: your name and each word of it, email, phone, URLs and address become `[NAME]`, `[EMAIL]`, `[PHONE]`, `[URL]`, `[ADDRESS]`, and each employer name becomes `[COMPANY_n]`. The mapping stays in memory and the names are restored locally. Any reply that moves, alters, or invents a marker is discarded.

Never sent: contact lines, employers (other than as `[COMPANY_n]` markers), entry dates and locations, confirmed `UserLocation`, education, certifications, spoken-language lists, skill-list `UserFact` declarations (`target="skills"`), `entry_ids`, `entry_fps`, attestation metadata, file names, database ids, and any API key. Nothing from your resume or user facts is ever written to logs.

**Residual identification risk.** Redaction is pattern based. A bullet can still carry something identifying that no pattern can detect: a client name, a project or product code name, a short form of an employer name, a city or a year written inside the sentence. Read your bullets before enabling a remote provider, or use a local model (Ollama), for which nothing leaves the computer and no consent is asked. Revoke consent in Settings at any time; changing the provider URL clears it.


A reviewed rewrite draft can be exported once every change has been accepted or rejected. The file is built from the verified draft only (accepted items plus untouched original text). Nothing is invented at export time, and the verifier runs again right before rendering.

## Endpoint

`POST /api/v1/rewrites/{id}/export?format=docx|txt|md|pdf` (default `docx`). It has the same protections as the other rewrite routes (Host and Origin checks, local client only, rate limit).

| format | content type | notes |
|---|---|---|
| `docx` | `application/vnd.openxmlformats-officedocument.wordprocessingml.document` | main format, no extra dependency |
| `txt` | `text/plain; charset=utf-8` | `- ` for bullets |
| `md` | `text/markdown; charset=utf-8` | `#` name, `##` sections |
| `pdf` | `application/pdf` | optional, needs `reportlab` |

The response is an attachment named `resume-tailored-<first 8 chars of the id>.<ext>`; the name never contains personal data. A long document (about 4 pages) adds the header `X-ResuMatch-Warning: long_document`.

Errors: `409 review_incomplete` (pending changes), `409 rewrite_outdated` (regenerate first), `422 rewrite_failed_verification`, `422 pdf_charset_unsupported` (text outside Latin-1; use DOCX), `501 pdf_unavailable`, `404`, `429`, `422` for an unknown format.

## Template (ATS friendly)

Single-column executive ATS layout on A4 by default (`DEFAULT_PAGE_SIZE`; `page_size="LETTER"` in the rewrite options selects Letter):

- **Geometry & typography:** `15.0 mm` margins with `10.5 pt` Calibri body text (`10.0 pt` metadata, `11.0 pt` bold section headings, `16.0 pt` name in DOCX / `15.5 pt` Helvetica in PDF) in `normal` density; `12.7 mm` margins with `10.0 pt` body text (`9.5 pt` metadata, `10.5 pt` headings, `15.0 pt` / `14.5 pt` name) in `compact` (`c_density`) density. Dominant body font size always stays in the `10.0–12.0 pt` ATS pass band (`formatting.font_size == "pass"`).
- **Entry & skill structure:** Single-line `Role — Company` entry headers with a right-aligned tab stop for `Location | Mon YYYY – Present` and `keep_with_next`, real Word `List Bullet` paragraphs, a muted italic `Tech Stack:` metadata line placed **after** each entry's bullets, bold `Category:` run prefixes on grouped skills, and subtle `<w:pBdr>` bottom rules (`#CBD5E1`) with `keep_with_next` on `Heading 1` section headings.
- **High-contrast ATS safety:** Closed high-contrast Navy/Slate/Charcoal/Muted palette (`#1B365D`, `#2C5282`, `#1F2937`, `#4B5563` — relative luminance `< 0.65`, zero `themeColor`, zero hidden/vanished text), `0` tables (`<w:tbl>`), `0` text boxes, `0` images/drawings, `0` Word headers or footers (contact data is always in the document body), and empty core document metadata. Sections follow canonical ATS order and experience entries follow reverse-chronological order.
- **PDF Latin-1 normalization:** Before ReportLab Latin-1 encoding, PDF export normalizes typographic punctuation (`—`, `–`, `·`, `•`, smart quotes, ellipsis) to Latin-1-safe equivalents so accented Latin-1 characters (`Quindío`, `Santander Río`, `Protección`) export cleanly without triggering `pdf_charset_unsupported`.

The exported DOCX and PDF are re-parsed in the tests with the same parser and formatting checks used for uploads.

## Optional PDF

```
pip install -e "backend[pdf]"
```

`reportlab` is imported only when a PDF is requested. Without it the endpoint answers `501 pdf_unavailable` and the other formats keep working. The backend Dockerfile installs the extra.

## Apply

`POST /api/v1/rewrites/{id}/apply` uses the same DOCX builder to create the tailored resume and a child scan linked by `parent_scan_id`.
Apply is not one database transaction (the resume and the scan commit on their own). If it is interrupted and repeated, the same deterministic DOCX deduplicates to the same resume and the existing child scan is reused, so a retry never creates a second scan. If the new scan differs from the estimate by more than 2 points the scan carries the warning `estimate_drift`.
