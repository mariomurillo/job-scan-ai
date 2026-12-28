# Plan 17d2. Tabla de correspondencia de los 21 checks y textos

Anexo normativo de 17d (mismo agente). Los textos viven en `backend/app/rewrite/report_items.py` (`MESSAGES: dict[str, str]`), en inglés. `{n}`, `{m}` son enteros.

## Searchability
| check_id | Estado y condición | `message` |
|---|---|---|
| `searchability.contact_email` | `cannot_fix` siempre | "We never add contact details. Add your email to your resume file and scan again." |
| `searchability.contact_phone` | `cannot_fix` siempre | "We never add contact details. Add your phone number to your resume file and scan again." |
| `searchability.contact_address` | sin `user_location` → `needs_input`, `action="location_form"` | "We cannot know where you live. Confirm your city and state or country and we will add it to the contact line." |
| | con `user_location` aceptada → `fixed` | "Your confirmed location is in the contact line." |
| `searchability.summary` | hay `compose_summary` y el check pasa sobre el borrador → `proposed`/`fixed` | "A summary built only from skills already in your resume." |
| | si no (sin cambio, o sigue < 20 palabras) → `cannot_fix` | "We can only build a summary from what your resume already says, and that is not enough here. Write a short summary in your resume file." |
| `searchability.section_headings` | hay `normalize_heading` y el check pasa → `proposed`/`fixed` | "Section names were changed to standard ones." |
| | falta una sección (`details.missing`) → `cannot_fix` | "Your resume has no {section} section and we do not create sections." |
| `searchability.job_title_match` | hay cambio de titular y el check pasa → `proposed`/`fixed` | "Your own matching job title is shown under your name." |
| | si no → `cannot_fix` | "The job title in the posting does not appear in your resume. We do not change or add job titles." |
| `searchability.date_formatting` | `cannot_fix` | "Dates are copied exactly as written. Fix the date format in your resume file." |
| `searchability.education_match` | `cannot_fix` | "Education is copied exactly as written. We never add or change degrees." |
| `searchability.file_type` | `fixed` (plantilla) | "The generated file is a standard DOCX with selectable text and a simple file name." |

## Recruiter tips
| check_id | Estado y condición | `message` |
|---|---|---|
| `recruiter.measurable_results` | `cannot_fix`, `action="facts_form"` | "Figures can only come from you. You can add a result you confirm in 'Add your own experience'." |
| `recruiter.word_count` | `length.status == "fixed"` → `proposed`/`fixed`, `action="review_changes"` | "Words: {n} → {m}. We propose removing bullets with no skill from the posting and no figure. Review each one." |
| | `partly_fixed` → `proposed` | "Words: {n} → {m}. That is still above 1,000: every remaining bullet mentions a posting skill or a figure, so we did not remove more." |
| | `too_long_unfixable` → `cannot_fix` | "Your resume has {n} words. Every bullet mentions a posting skill or a figure, so nothing can be removed safely. Shorten it yourself if you want." |
| | `too_short` → `cannot_fix`, `action="facts_form"` | "Your resume has {n} words. We cannot add content that is not yours. You can add experience you confirm in 'Add your own experience'." |
| `recruiter.resume_tone` | `cannot_fix` | "We keep your wording. Replace these buzzwords in your resume file: {phrases}." (`details.found`, máx. 5) |
| `recruiter.web_presence` | `cannot_fix` | "We never add links. Add your LinkedIn URL to your resume file and scan again." |
| `recruiter.job_level_match` | `cannot_fix` | "Years of experience come from your dates, which are copied exactly." |

## Formatting (solo existen si se subió un archivo)
| check_id | Estado | `message` |
|---|---|---|
| `formatting.fonts` | `fixed` | "The generated file uses one standard font." |
| `formatting.font_size` | `fixed` | "The generated file uses 10.5 to 11 pt body text." |
| `formatting.tables` | `fixed` (enlaza el `normalize_format` si existe) | "The generated file has no tables." |
| `formatting.columns` | `fixed` (ídem) | "The generated file is a single column." |
| `formatting.images` | `fixed` (ídem) | "The generated file has no images." |
| `formatting.header_footer` | `fixed` | "Everything is in the main body of the generated file; nothing is in a header, footer or text box." |
| `formatting.page_count` | `pages.status == "in_range"` → `fixed` | "Estimated pages of the generated file: {m} (your file had {n}). The simple layout is shorter." |
| | `fixed` → `proposed`/`fixed`, `action="review_changes"` | "Estimated pages: {n} → {m}, with tighter spacing and by removing the proposed bullets. This is an estimate; the final count depends on your word processor." |
| | `partly_fixed` → `proposed` | "Estimated pages: {n} → {m}. Still above two pages; we did not remove bullets that mention a posting skill or a figure." |
| | `too_long_unfixable` → `cannot_fix` | "Estimated pages: {n}. Nothing can be removed safely and we never remove whole jobs. Shorten it yourself if you want." |

## Reglas transversales
- `proposed` frente a `fixed`: `proposed` si alguno de `change_ids` está `pending`; `fixed` si todos `accepted`; si todos `rejected` → `cannot_fix` con "You declined this change."
- `not_applicable`: reservado para checks cuyo aviso depende solo del archivo original y no tiene sentido en el generado; hoy ninguno lo usa (los de formato se declaran `fixed` porque la plantilla los resuelve de verdad). Se conserva en el tipo para checks futuros.
- Para `page_count`, `{n}` es `pages.estimated_before` salvo en el mensaje `in_range`, donde `{n}` es `source_pages`.
- Ningún mensaje contiene texto del CV salvo `{phrases}` y `{section}`, que salen de `CheckResult.details`.

## Tests de la tabla
Un test parametrizado por fila (check sintético + contexto mínimo → estado, `action`, prefijo del mensaje). Test de exhaustividad contra `app.checks.REGISTRY` (los 21 ids). Test de que ningún mensaje promete algo que el motor no hace: para cada fila `fixed`/`proposed` verificable, el check re-ejecutado sobre el borrador pasa.
