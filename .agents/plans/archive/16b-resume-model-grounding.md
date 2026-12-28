# Plan 16b. Modelo estructurado del CV, procedencia y puerta de confianza

## Objetivo
Convertir un `ParsedDocument` en un modelo estructurado por secciones (`ResumeModel`) donde **cada dato tiene un tramo de origen** en `ParsedDocument.text`, y definir el modelo del borrador (`ResumeDraft`) cuyas piezas llevan siempre procedencia. Es la base de la regla dura del usuario: **nada inventado; todo trazable al CV adjunto**, ya sea de forma literal o mediante una implicación curada y visible (`16b3-implications-model.md`). El verificador vive en `16b2-grounding-checker.md`. El CV generado es **solo en inglés**.

## Prerrequisitos
16a y 16a2 verificados (el extractor asume texto en orden de lectura y secciones correctas). Biblioteca pura: sin FastAPI, sin DB, sin red.

## Archivos
```
backend/app/schemas/rewrite.py        # modelos de abajo (exportar en schemas/__init__.py)
backend/app/rewrite/__init__.py       # build_resume_model, assess_trust
backend/app/rewrite/structure.py      # extracción de entradas, viñetas, skills
backend/app/rewrite/facts.py          # extract_facts(): números, fechas, entidades
backend/app/rewrite/trust.py          # puerta de confianza
backend/app/rewrite/language.py       # is_english(): heurística sin dependencias
backend/app/rewrite/data/stopwords_lang.json   # listas cortas en, es, pt, fr, de, it
backend/tests/rewrite/test_structure.py  test_trust.py  test_facts.py  test_language.py
.agents/specs/01-contracts.md         # (editar) sección 9 "Rewrite"
```
Excepción acordada a la regla de propiedad del plan 01: este plan añade `schemas/rewrite.py`.

## Modelo de origen
```python
SpanId = str   # "s12": estable dentro de un ResumeModel, asignado en orden de aparición

class SourceSpan(BaseModel):
    id: SpanId
    start: int; end: int            # [start, end) sobre ParsedDocument.text
    kind: Literal["name","headline","contact","summary_sentence","entry_title","entry_company",
                  "entry_dates","entry_location","bullet","skill_item","education_line",
                  "cert_line","project_line","other_line","heading"]
    section_index: int              # índice en ParsedDocument.sections
    entry_id: str | None            # "e3" si pertenece a una entrada de experiencia
    text: str                       # == resume.text[start:end] (invariante comprobado)

class ExperienceEntry(BaseModel):
    id: str                         # "e1"...
    title: SpanId | None; company: SpanId | None
    dates: SpanId | None; location: SpanId | None
    bullets: list[SpanId]           # incluye párrafos de descripción (una frase = un tramo)

class ResumeModel(BaseModel):
    source_sha256: str              # de ParsedDocument.text
    spans: dict[SpanId, SourceSpan]
    header: list[SpanId]            # name, headline, contact
    summary: list[SpanId]
    experience: list[ExperienceEntry]
    skills: list[SpanId]            # un tramo por skill listado
    education: list[SpanId]; certifications: list[SpanId]; projects: list[SpanId]
    other: list[tuple[str, list[SpanId]]]   # (encabezado original, líneas)
    unassigned: list[SpanId]        # texto que no encajó en ninguna estructura
    facts: SourceFacts
```
`SourceFacts` (de `facts.py`, conjuntos normalizados extraídos de **todo** el texto): `numbers` (cada número con su unidad adyacente: `35%`, `$2m`, `10k`, `3 years`; forma canónica sin separadores), `dates` (de `checks/dates.py::find_dates`, canónicas `YYYY-MM` o `YYYY`, más `present`), `skills` (canónicos de `load_taxonomy().matcher.find(text)` con `match_type == "exact"`, cada uno con los `SpanId` donde aparece: `dict[str, list[SpanId]]`; es la entrada de la evidencia directa y de las implicaciones de 16b3), `proper_nouns` (secuencias de tokens con mayúscula inicial o todo mayúsculas que no empiezan frase, más URLs y correos), `degrees` (de `nlp/education.py` y `degrees.json`), `tokens` (conjunto de raíces de todas las palabras no vacías).

## Extracción (`structure.py`)
- Sección `experience` → entradas. Una entrada empieza en una línea que contiene un rango de fechas (`find_dates` con dos fechas o fecha + `present`/`current`) o en la línea anterior si esta no es viñeta y tiene ≤ 12 palabras. Dentro de la cabecera (1 a 3 líneas): `dates` = tramo de fechas; `title` = fragmento que coincide con `job_titles.json` o contiene una palabra de rol (`engineer, developer, manager, analyst, ...` de esa taxonomía); `company` = el fragmento restante más largo; separadores `|`, `·`, `,`, ` at `, ` @ `, ` - `. Si título y empresa no se distinguen, ambos quedan `None` y la línea entera va como `other_line` de la entrada (no se adivina).
- Viñetas: líneas que empiezan por un carácter de viñeta, o líneas de continuación unidas a la anterior. Un párrafo sin viñetas se parte en frases.
- `skills`: partir por `,`, `;`, `|`, `•`, saltos de línea y `Etiqueta:` (la etiqueta se guarda como `other_line`).
- `summary`: una frase por tramo. `header`: la primera línea no vacía es `name` si no contiene `@`, dígitos ni URL; los datos de `ParsedDocument.contact` se localizan en el texto como tramos `contact`.
- Cobertura: `coverage = caracteres no blancos cubiertos por tramos asignados / total`. Lo no cubierto va a `unassigned`.

## Puerta de confianza (`trust.py`)
```python
class TrustReport(BaseModel):
    ok: bool
    blockers: list[TrustIssue]      # code, message (inglés, sin PII)
    warnings: list[TrustIssue]
    coverage: float
def assess_trust(resume: ParsedDocument, model: ResumeModel) -> TrustReport: ...
```
| Código | Condición | Tipo |
|---|---|---|
| `no_experience_section` | sin sección `experience` o sin entradas | bloqueo |
| `no_dated_entries` | ninguna entrada con `dates` | bloqueo |
| `experience_in_wrong_section` | una sección que no es `experience` contiene ≥ 2 rangos de fechas y > 40 % del texto | bloqueo |
| `column_order_uncertain` | ese `warning` en el documento | bloqueo |
| `low_coverage` | `coverage < 0.85` | bloqueo |
| `scanned_or_low_text` | `low_text_density`, `truncated_pages` | bloqueo |
| `entry_fields_unclear` | > 50 % de entradas sin `title` o `company` | aviso |
| `no_skills_section`, `no_summary`, `no_education` | sección ausente | aviso |
| `resume_too_short` | < 120 palabras | bloqueo |
| `unsupported_language` | `is_english(text)` es falso | bloqueo |

Con `ok == false` el generador **no se ejecuta**. Mensaje de API (16e): `"We could not read the structure of this resume reliably, so we will not generate a new version from it."` más la lista de códigos; la UI (16f) ofrece pegar el CV como texto o subir un DOCX de una columna. Para `unsupported_language` el mensaje es `"Tailored resumes are only available for resumes written in English."` y la única acción es subir una versión en inglés. Motivo: un borrador construido sobre texto intercalado atribuiría viñetas a la empresa equivocada, que es justo el tipo de dato falso que el usuario prohíbe.

## Idioma (`language.py`)
`is_english(text) -> LanguageVerdict(ok, en_ratio, other_ratio, non_latin_ratio)`. Barata, determinista, sin dependencias ni red:
1. Tokens alfabéticos de ≥ 2 letras en minúsculas. Con < 80 tokens no decide (`ok=True`; ya actúa `resume_too_short`).
2. `non_latin_ratio` = letras fuera de Basic Latin y Latin-1 / letras totales. Si > 0.20 → no es inglés.
3. `en_ratio` = tokens presentes en la lista inglesa (~60 palabras funcionales: `the, and, of, to, in, for, with, on, at, by, from, as, is, are, was, were, that, this, an, or, which, using, across, while, their, our, including, ...`) / tokens. `other_ratio` = lo mismo con la unión de las listas `es, pt, fr, de, it` (~25 palabras por idioma, sin las que colisionan con el inglés: `a`, `in`, `me`, `no`, `on`, `an`, `as`, `do`, `die`).
4. Es inglés si `en_ratio ≥ 0.06` y `en_ratio ≥ 2 × other_ratio`. Constantes en `rewrite/config.py`.
Los nombres de tecnologías no están en ninguna lista, así que un CV en español lleno de términos técnicos en inglés sigue saliendo como no inglés por sus `de, la, en, con, para`. La heurística solo protege al generador: el escaneo normal no cambia.

## Orden de las entradas
`ResumeModel.experience` conserva **el orden en que las entradas aparecen en el CV**. Ningún plan posterior las reordena (decisión del usuario): ni por relevancia ni por fecha.

## Criterios de aceptación
1. Invariante: para todo tramo, `resume.text[start:end] == span.text`; los tramos no se solapan.
2. Los 6 CV golden existentes más `pdf_sidebar_right` producen `TrustReport.ok == true` con `coverage ≥ 0.9` y las entradas esperadas (empresa, título, fechas) fijadas en un snapshot.
3. El `ParsedDocument` del caso real antes de 16a (fixture JSON sintético que reproduce "skills de 7000 caracteres, sin experience") → `ok == false` con `no_experience_section` y `experience_in_wrong_section`.
5. Idioma: los CV golden (inglés) → `ok`; fixtures sintéticos en español, portugués, francés y alemán, y uno español con 40 % de términos técnicos en inglés → `unsupported_language`; un CV inglés que es casi solo una lista de skills (pocas palabras funcionales) → no se bloquea por idioma si `en_ratio ≥ 0.06`, y el umbral se ajusta con ese fixture.
4. `build_resume_model` es determinista y tarda < 200 ms en un CV de 1500 palabras.
