# Plan 16c. Motor de reescritura determinista (sin LLM)

## Objetivo
Generar un `ResumeDraft` verificado a partir de `ResumeModel` + `JobAnalysis` + `SkillMatch[]` **sin LLM y sin red**. Es el motor por defecto y el único que existe con proveedor `none`. Incluye el re-escaneo del borrador con nuestro propio motor para mostrar el antes/después.

## Prerrequisitos
16b, 16b2, 16b3 y 16b4. Biblioteca pura (`backend/app/rewrite/`); recibe y devuelve modelos Pydantic.

## Archivos
```
backend/app/rewrite/engine.py        # generate_draft()
backend/app/rewrite/relevance.py     # puntuación de viñetas y skills frente al JD
backend/app/rewrite/summary.py       # compose_summary por plantillas
backend/app/rewrite/rescore.py       # estimate_scores()
backend/app/rewrite/explain.py       # textos de `reason` y mensajes de honestidad
backend/app/rewrite/config.py        # constantes de abajo
backend/tests/rewrite/test_engine.py  test_rescore.py  test_engine_golden.py
```

## Firma
```python
def generate_draft(resume: ParsedDocument, model: ResumeModel, job: JobAnalysis,
                   matches: list[SkillMatch], user_facts: list[UserFact] = [],
                   options: RewriteOptions = RewriteOptions()) -> ResumeDraft: ...
class RewriteOptions(BaseModel):
    reorder_bullets: bool = True; compose_summary: bool = True
    align_terms: bool = True; condense: bool = False; drop_irrelevant: bool = False
    surface_implied: bool = True; max_pages_hint: int = 2
    page_size: Literal["A4","LETTER"] = DEFAULT_PAGE_SIZE   # config.py: "A4"
```
`condense` y `drop_irrelevant` están **apagados por defecto**: quitar contenido es la operación con más riesgo de perjudicar al usuario; se ofrecen como casillas en la UI.

## Pasos (en este orden, cada uno produce `Change`s)
1. **Estructura y encabezados**: se conserva **el orden del CV** (decisión del usuario): las secciones salen en su orden original y las entradas de experiencia en el suyo; nada se reordena por relevancia ni por fecha. Si el CV no tiene resumen, el compuesto en el paso 6 se inserta justo después de la cabecera. Encabezados con `normalize_heading`. `unassigned` se conserva íntegro bajo `Additional Information` (nunca se pierde texto en silencio).
2. **Titular** (`surface`): si el título del JD (funciones reales de `nlp/titles.py` verificadas en 16a2) coincide `exact` o `normalized` con un `entry_title` real, ese título **tal como está en el CV** se usa como titular bajo el nombre. Si no coincide, no se escribe el título del JD: se registra el `Gap` especial `job_title` con la sugerencia "Your resume does not show this job title; we did not add it."
3. **Alineación de términos** (`rephrase`): para cada skill del JD con evidencia `direct` (`find_evidence`, 16b3) cuyo alias en el CV difiere de la forma usada en el JD (`jd_spans`), sustituir alias→forma del JD en como máximo `ALIGN_MAX_PER_TERM = 2` apariciones (la primera en `skills` y la primera en la entrada más reciente). Nunca se sustituye dentro de nombres propios, `entry_company` ni `entry_title`. Expansión de siglas: `AWS` → `Amazon Web Services (AWS)` solo si ambas formas son alias del mismo canónico.
4. **Implicaciones** (`imply`, si `surface_implied`): para cada skill B del JD con evidencia `implied`, por `importance` descendente y hasta `IMPLY_MAX = 8` por borrador: (a) si existe sección de skills, un ítem `skills_item` con B justo después del ancla A; (b) si A aparece en una viñeta, `inline_paren` `A (B)` en la primera viñeta que la contiene según el orden del CV; si no hay sección de skills ni viñeta con A, (c) `summary_paren` en el paso 6. Cada skill B genera **un** `Change` (que agrupa sus ítems) con `AppliedImplication`, `reason` por plantilla (`"Your resume shows {A}. {why}"`) y `decision="pending"`. Todos los B con evidencia `implied`, se muestren o no, van a `draft.implied`.
5. **Skills** (`reorder`): los skills del CV que el JD pide van primero, por `importance` descendente; el resto conserva su orden. No se añade ningún skill salvo los del paso 4. Los grupos con etiqueta (`Languages: ...`) conservan la etiqueta y se reordena dentro del grupo.
6. **Viñetas** (`reorder`): dentro de cada entrada, orden por `relevance(bullet)` descendente, estable. `relevance = Σ importance de los canónicos del JD con coincidencia exacta en la viñeta + 0.1 si contiene un número`. Solo se reordena si la primera viñeta cambia; si no, `keep`.
7. **Resumen** (`compose_summary`): si existe resumen, se conserva (`keep`) y se le añade como máximo una frase `Experienced with {a}, {b} and {c}.` con los 3 a 6 skills con evidencia `direct` de mayor `importance` que **no** aparezcan ya en el resumen. Si no existe, se compone con 2 o 3 frases de plantilla (16b2). Cada skill mencionado enlaza a su tramo.
8. **Condensar / omitir** (solo si las opciones lo piden y el borrador supera `max_pages_hint × 550` palabras): candidatas = viñetas con `relevance == 0` en entradas que no son las 2 más recientes, recorridas de la entrada más antigua a la más reciente, hasta entrar en el límite. Nunca se omite la última viñeta de una entrada. Cada omisión es un `Change` `drop` con `decision="pending"`.
9. **Gaps**: todo `SkillMatch` con `matched == false`, `excluded == false` y evidencia `none`, ordenado por `importance`; `related_to` se rellena con las relaciones `related` del archivo. Un skill con evidencia `implied` **no es un gap**: figura en `implied` con su cadena. Sugerencia fija por categoría; nunca texto que anime a declarar algo falso.
10. **Datos del usuario**: `facts_to_items(user_facts)` (16c2).
11. `verify_draft` (16b2). Las violaciones revierten el ítem a `keep`; el motor determinista **no debe** producir ninguna (un test lo exige).

Todos los `Change` nacen `pending` salvo `keep`, `normalize_heading` y `normalize_format`, que nacen `accepted` (son de formato y siguen siendo rechazables).

## Antes/después (`rescore.py`)
```python
class ScoreEstimate(BaseModel):
    before: int; after_all: int; after_accepted: int
    components_before: list[ScoreComponent]; components_after: list[ScoreComponent]
    gained: list[str]; gained_implied: list[str]; still_missing: list[str]; message_code: str
    after_resume_only: int        # sin datos del usuario (16c2)
def estimate_scores(draft, model, job, excluded, baseline: ScanReport) -> ScoreEstimate: ...
```
Se renderiza el borrador a texto (`render_text`), se pasa por `parse_resume(text=...)`, `match_skills`, `run_checks`, `compute_match_rate`: **mismas funciones que un escaneo real**, sin atajos. `before` es el `match_rate` del escaneo de origen recalculado con el motor actual (si difiere del guardado por cambio de `engine_version`, se muestra el recalculado y el aviso `baseline_recomputed`).

Honestidad (`message_code`, texto en `strings.ts`):
| Código | Condición | Mensaje (resumen) |
|---|---|---|
| `improved` | `after − before ≥ 5` | sube de X a Y |
| `small_gain` | 1 a 4 | la mejora es pequeña; el resto depende de skills que tu CV no demuestra (lista) |
| `no_gain` | ≤ 0 | no podemos subir la puntuación sin inventar datos; estos son los requisitos que faltan |
| `already_high` | `before ≥ 75` | tu CV ya está bien alineado |
Nunca se promete un resultado en otro ATS: "This is our own estimate, not a guarantee for any applicant tracking system."

Cada `Change` lleva `keywords` y `score_delta` aproximado (diferencia de `match_rate` al aplicar solo ese cambio sobre la base; se calcula para los ≤ 40 cambios con `keywords` no vacías).

## Criterios de aceptación
1. Con los 7 CV golden: `verify_draft` sin violaciones; `after_all ≥ before` en todos; ningún número, fecha ni empresa nuevos, y ningún skill nuevo fuera de los `target` de implicaciones presentes en `implications.json` (comprobado además con una comparación independiente de conjuntos de tokens en el test, sin usar el verificador).
2. CV sin ninguno de los skills del JD (`weak_match_career_change`): `message_code == "no_gain"`, 0 cambios de contenido, `implied` vacío, lista de gaps completa.
3. Determinismo: dos ejecuciones dan el mismo JSON byte a byte.
4. `generate_draft` + `estimate_scores` < 1.5 s para un CV de 1500 palabras.
5. CV con `Spring Boot` y `PostgreSQL`, JD que pide `Java` y `SQL`: ambos en `implied` y no en `gaps`; con todo aceptado, `after_all > before` y el texto contiene `Spring Boot (Java)`; con las implicaciones rechazadas, el texto no contiene `Java` y ambos vuelven a `gaps`.
6. El orden de secciones y de entradas del borrador es el del CV en todos los golden.
7. Con `drop_irrelevant=False`, `stems(source) ⊆ stems(render)` (no se pierde nada).
