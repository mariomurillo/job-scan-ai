# Resume generation (improved CV)

The generator builds a tailored version of your resume for one job description. It is deterministic by default, runs only on your machine and never writes experience for you. This page explains what it does, what it refuses to do, what leaves your computer if you switch AI wording on, and how it is exported.

## Three commitments

1. **Nothing is invented.** Every word of the output comes from your resume, from an implied skill you accepted, or from a fact you confirmed yourself. An independent verifier (`backend/app/rewrite/checker.py`) re-checks the draft after every decision and again at export; a draft that fails is discarded, never repaired. Numbers, dates, degrees, employers, titles, skills and any word that makes a claim (for example `senior`, `global`, `every week`, `remote`) must exist in the source text of that item. The only words that may be added by the AI step are a closed list of function words (`a`, `the`, `with`, `of`, ...).
2. **Your order is kept.** Sections and experience entries are never reordered, merged, moved or dropped. Only bullets inside one entry, and skills inside one group, may change position, and every move is a change you can reject.
3. **Your resume does not leave the machine without consent, and contact data never leaves.** With the default settings there is no network access at all.

What it will never do: write new experience for you, write cover letters, change the design, handle other languages (the resume must be in English) or reorder your jobs.

## Why a resume is sometimes refused

A resume is refused (`rewrite_not_trustworthy`) when its structure cannot be read reliably: no experience section, no dated entries, job history hidden inside another section, an uncertain multi-column reading order, too little text (scanned PDF), too much unassigned text, or a language other than English (`unsupported_language`). Fix it by pasting the resume as text, uploading a one-column DOCX, or uploading an English version. Tables, columns and text boxes are normalised to a single column and the change is shown to you.

## Implied skills

An implied skill is one your resume does not write but that follows from one it does (for example Spring Boot implies Spring, which implies Java). Only the curated, versioned list in [implications.md](implications.md) counts; the AI never proposes one. Each card shows the chain and the sentence from your resume it starts from. Accept it only if it is true for you: it is then written as `Spring Boot (Java)` in a bullet and as `Java` in the skills list. If you reject it, the skill moves to the list of requirements your resume does not show, and it is absent from the export. If you add the same skill as your own fact, your fact wins and the implied proposal is dropped, so the skill is never written twice.

## Adding your own experience

For a missing requirement you can confirm a fact: either "add to the skills list" or one plain sentence as a bullet under an existing entry (20 to 240 characters, one sentence, in English). The sentence must name the skill, and may not contain dates, degrees, contact details, another skill, or a company or product name that is not already in your resume. The text is stored and exported exactly as you wrote it, labelled "Added by you", and you must tick that it is true and that you can explain it in an interview. Facts you add are never sent to an AI provider. Only real skills can be confirmed: keywords such as a job title are listed without an add button (the API marks each gap with `fact_eligible`).

Each draft allows 10 confirmed facts by default. The limit is stored with the draft and you can raise it from the same screen where the "You reached the limit of N facts for this draft." message appears, up to an absolute cap of 50 that cannot be changed. Raising it changes nothing else in the draft: the engine and the verifier are untouched, and the estimate still shows "From your resume only" next to what your facts add. API: `PATCH /api/v1/rewrites/{id}/facts/limit` with `{"max_facts": 10..50}` returns the draft; `facts_limit: {current, default, hard_max}` is part of every draft. Errors: `fact_limit_out_of_range` (422), `fact_limit_below_count` (422, lowering below the number of facts you already have), `rewrite_locked` (409, applied draft). `fact_limit` (422) carries `details: {current, hard_max}`. A new draft created with `copy_facts_from` inherits the source draft's limit (never above the cap).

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
- Pages: the estimate is conservative (Helvetica widths) and always labelled as an estimate. If it is over two pages, the first proposal is the change `c_density` (10.5 pt text, 15 mm margins; the text does not change); if that is not enough, more bullet drops follow. The floors are 10 pt and 12.7 mm and come from code, not from the stored draft. Accepting `c_density` makes the DOCX/PDF export and the apply step use the compact layout; otherwise the layout is exactly the standard one.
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

The before and after figures are our own estimate with the same engine as the scan; they say nothing about any other applicant tracking system. "From your resume only" excludes what you added yourself. The score often does not rise because the requirements that are missing are missing: the generator will not invent them (they appear in "Requirements your resume does not show").

## Labels

Moved, Reworded (AI), New summary (from your resume), Implied, Added by you, Surfaced, Shortened, Removed, Heading renamed, Format fixed, Your location (the confirmed city, written by you) and Layout (the `c_density` change: "Standard spacing (11 pt, 20 mm margins)" next to "Compact spacing (10.5 pt, 15 mm margins)"). Every label is a change you can accept or reject; export unlocks when none is pending. You are responsible for the truth of the final document.

## Optional AI wording

Off by default. When on, the AI may only reword bullets and summary sentences you already have; every suggestion goes through the same verifier, is shown as a pending change, and is discarded (counted, not shown) if it adds anything. If the provider fails, you get the deterministic draft with the warning `llm_unavailable`.

What is sent, only with the option ticked and, for a remote provider, after you consent to sending resume text (see [llm-providers.md](llm-providers.md)):

- the text of editable bullets and summary sentences (at most 12,000 characters; if more, the four most recent entries), and the job description (12,000 characters);
- with these replaced locally before sending: your name and each word of it, email, phone, URLs and address become `[NAME]`, `[EMAIL]`, `[PHONE]`, `[URL]`, `[ADDRESS]`, and each employer name becomes `[COMPANY_n]`. The mapping stays in memory and the names are put back locally. A reply that moves, changes or invents a marker is discarded.

Never sent: contact lines, entry titles, employers (other than as markers), entry dates and locations, education, certifications, skills lists, file names, database ids, the facts you added, reordered or composed items, and any API key. Nothing about the resume is written to logs.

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

One column, 2 cm margins, A4 by default (`DEFAULT_PAGE_SIZE`; `page_size="LETTER"` in the rewrite options selects Letter). Calibri 11 pt in DOCX (name 16 pt, section headings 12 pt bold), Helvetica 10.5 pt in PDF. No tables, images, text boxes, columns, tabs for alignment, header or footer content, colors other than black, or document metadata (author and title are empty). Contact data is in the body. Bullets are real list paragraphs (`List Bullet`) in DOCX. Section and entry order is exactly the resume's.

The exported DOCX and PDF are re-parsed in the tests with the same parser and formatting checks used for uploads.

## Optional PDF

```
pip install -e "backend[pdf]"
```

`reportlab` is imported only when a PDF is requested. Without it the endpoint answers `501 pdf_unavailable` and the other formats keep working. The backend Dockerfile installs the extra.

## Apply

`POST /api/v1/rewrites/{id}/apply` uses the same DOCX builder to create the tailored resume and a child scan linked by `parent_scan_id`.
Apply is not one database transaction (the resume and the scan commit on their own). If it is interrupted and repeated, the same deterministic DOCX deduplicates to the same resume and the existing child scan is reused, so a retry never creates a second scan. If the new scan differs from the estimate by more than 2 points the scan carries the warning `estimate_drift`.
