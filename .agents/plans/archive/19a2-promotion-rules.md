# Plan 19a2. Reglas de promoción y casos dudosos

Mismo agente que 19a (misma `promote.py` y mismo archivo de tests). Regla general: **nunca promover en silencio algo dudoso**; ante la duda no se promueve y se deja un código en `Promotions.skipped`.

## Constantes (`rewrite/config.py`)
```python
PROMOTE_HEADING_DENY = frozenset({
    "education", "academic", "academics", "training", "course", "courses", "coursework",
    "certification", "certifications", "certificate", "certificates", "license", "licenses",
    "project", "projects", "publication", "publications", "award", "awards", "honor", "honors",
    "volunteer", "volunteering", "community", "reference", "references", "interest", "interests",
    "hobbies", "language", "languages", "skill", "skills", "conference", "conferences", "talks",
    "patent", "patents", "membership", "memberships", "affiliation", "affiliations"})
PROMOTE_HEADER_VETO = frozenset({
    "bachelor", "bachelors", "master", "masters", "phd", "doctorate", "mba", "bsc", "msc",
    "diploma", "degree", "gpa", "thesis", "coursework", "course", "bootcamp", "certified",
    "certification", "certificate", "license", "volunteer", "scholarship", "award"})
PROMOTE_MAX_BLOCKS = 8
```
Comparación por palabra (`[A-Za-z]+`, minúsculas). `b.s.`, `m.s.`, `b.a.`, `m.a.`, `ph.d.` se detectan aparte con una expresión regular sobre el texto de cabecera (`\b[bm]\.?\s?[sa]\.?(?=\W|$)` exige al menos un punto, y `ph\.?\s?d`).

## Un bloque se promueve si cumple TODO
- **R1 rango de fechas**: `rewrite.header.find_range` devuelve rango en una línea de cabecera. Cubre `Jan 2022 - Present`, `01/2022 – 03/2024`, `2019 to 2021`, `March 2020 — Current`, `2021 - Now`. Una fecha suelta o un año (`2019`, `Issued 2020`, `Class of 2016`) NO cuenta.
- **R2 viñetas**: al menos una línea del cuerpo con `bullet_prefix > 0`. Párrafos sin viñeta no cuentan.
- **R3 texto de cabecera**: la cabecera, sin el rango, tiene al menos 3 letras (hay cargo o empresa, no solo fechas).
- **R4 sin veto**: la cabecera no contiene palabras de `PROMOTE_HEADER_VETO` ni abreviaturas de título académico. Excepción: si `rewrite.header.is_title(cabecera)` es verdadero y la única palabra vetada es `master`/`masters` dentro de `scrum master`, no hay veto.
- **R5 encabezado**: ninguna palabra del encabezado de la zona está en `PROMOTE_HEADING_DENY`.
- **R6 columnas**: si `doc.layout` tiene `column_count > 1`, además `is_title(cabecera)` debe ser verdadero (en diseños con barra lateral se exige una palabra de cargo).
- **R7 tope**: si una zona tendría más de `PROMOTE_MAX_BLOCKS` bloques válidos, no se promueve ninguno de esa zona.

Sin palabra de cargo pero con R1 a R5 (una columna): **se promueve** (regla literal del usuario). La entrada quedará sin `title` y contará para `entry_fields_unclear` (19b2). Decisión abierta D2 en el README: exigir siempre palabra de cargo.

## Códigos de `skipped` (uno por causa, sin repetir, sin texto del CV)
| código | causa |
|---|---|
| `promote_skip_no_bullets` | R1 sí, R2 no, en zona Z1 |
| `promote_skip_dates_only` | R3 no |
| `promote_skip_education_like` | R4 |
| `promote_skip_columns` | R6 |
| `promote_skip_too_many` | R7 |
R5 no deja código (el encabezado dice claramente que no es empleo). En zonas Z2 fallidas tampoco (la línea no llega a ser encabezado).

## Casos que NO deben promoverse (tests negativos obligatorios)
1. `ADDITIONAL INFORMATION` + `Languages: English (2015 - 2020 abroad)` sin viñetas.
2. `ACADEMIC FORMATION` + `B.S. Computer Science, State University` / `2012 - 2016` / `- Thesis on caching` → `promote_skip_education_like`.
3. `SIDE PROJECTS`, `OPEN SOURCE PROJECTS`, `COURSES AND TRAINING`, `COMMUNITY WORK`, `VOLUNTEER ACTIVITIES` con bloque fecha+viñetas → R5, sin código.
4. `ADDITIONAL INFORMATION` + `Certified Kubernetes Administrator | 2021 - 2024` + viñeta → `promote_skip_education_like`.
5. `OTHER` + `2019 - 2021` + viñetas (solo fechas) → `promote_skip_dates_only`.
6. `ADDITIONAL INFORMATION` + línea `Available from 2025` + viñetas → R1 no, sin código.
7. PDF de dos columnas con zona en la barra lateral y cabecera `Globex Inc | 2020 - 2022` → `promote_skip_columns`.
8. `Master of Science in Data, 2014 - 2016` + viñeta → veto; `Scrum Master, Initech | 2019 - 2021` + viñeta → se promueve.

## Casos que SÍ (tests positivos)
`ADDITIONAL INFORMATION`, `OTHER`, `PROFESSIONAL ACTIVITIES`, `CAREER HIGHLIGHTS`, `RECENT ROLE`, y sus formas en título (Z2) tras `Skills` y tras `Education`; cabecera en una línea (`Senior Software Engineer, Globex Inc | Jan 2022 - Present`), en dos (cargo+empresa / fechas) y en tres (cargo / empresa / fechas); viñetas `-`, `•`, `*`; `Research Assistant, State University | 2015 - 2016` (palabra de cargo, `university` no veta).

## Verificación
Igual que 19a. Añadir un test que recorra todo `tests/rewrite/corpus` y `tests/rewrite/samples_en.py` y afirme `find_promotions(doc).zones == ()` (ningún CV actual cambia).
