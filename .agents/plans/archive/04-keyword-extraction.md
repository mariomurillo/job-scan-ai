# Plan 04. Taxonomía y análisis del JD

## Objetivo
Implementar `normalize_text`, `analyze_job` y `count_term` (`specs/01-contracts.md` secciones 3 y 7) y los diccionarios locales. Sin LLM ni red.

## Prerrequisitos
Plan 01. Biblioteca pura.

## Archivos
```
backend/app/nlp/
├── __init__.py          # API pública (reemplaza el stub)
├── tokenize.py          # tokenize(), Token
├── stem.py              # stem(word) con snowballstemmer("english") + lru_cache
├── taxonomy.py          # load_taxonomy(), Matcher
├── job.py               # analyze_job
├── keywords.py          # extract_other_keywords
├── education.py         # detect_education(text)
├── seniority.py         # detect_seniority(text, job_title)
└── data/
    ├── VERSION               # "2026.01"
    ├── hard_skills.json
    ├── soft_skills.json
    ├── stopwords.json        # stopwords inglesas + ruido de JD
    ├── job_titles.json       # títulos base y modificadores de nivel
    └── degrees.json
backend/tests/nlp/
```

## Formato de datos
```json
// hard_skills.json / soft_skills.json (lista)
{"canonical": "javascript", "display": "JavaScript",
 "aliases": ["javascript", "js", "ecmascript"], "case_sensitive_aliases": [], "group": "programming"}
{"canonical": "go", "display": "Go", "aliases": ["golang"], "case_sensitive_aliases": ["Go"], "group": "programming"}
```
- `canonical`: minúsculas, único entre ambos archivos.
- `case_sensitive_aliases`: alias ambiguos que solo cuentan con esa grafía exacta (`Go`, `R`, `C`, `SAP`, `AWS` no hace falta).
- Cobertura mínima: 600 hard skills (programación, datos, cloud, devops, diseño, marketing, finanzas, ventas, RR. HH., salud, gestión de proyectos, ofimática) y 80 soft skills. Redactar la lista a mano; no copiar listas propietarias.
- `stopwords.json` incluye ruido típico de JD: `experience, team, work, company, role, ability, strong, including, requirements, responsibilities, preferred, plus, etc, years, benefits, opportunity, candidate, position, equal, employer`.

## Algoritmos

### normalize_text
NFKC, comillas rectas, viñetas a `"- "`, colapsar espacios y más de 2 saltos de línea, `strip`. No cambia mayúsculas. Los spans de `JobAnalysis` se refieren a este texto.

### tokenize
Regex `[A-Za-z][A-Za-z0-9]*(?:[+#]+|(?:[.'/&-][A-Za-z0-9]+)*)|\d+(?:\.\d+)?`. Conserva `c++`, `c#`, `node.js`, `ci/cd`, `r&d`, `.net` (caso especial: `\.net\b` precedido de espacio o inicio). `Token = (text, lower, start, end)`.

### Matcher (coincidencia de skills)
1. Al cargar, cada alias se tokeniza y se indexa en un trie por tokens en minúscula. Segundo trie con tokens *stemmed*, solo para alias cuyo conjunto de tokens tenga al menos un token de 4+ caracteres y que no sean `case_sensitive`.
2. Recorrer los tokens del texto; en cada posición buscar la coincidencia **más larga** en el trie exacto; si no hay, en el trie de raíces. Las coincidencias no se solapan (gana la más larga; a igual longitud, la primera).
3. Los separadores `-` y `/` dentro de un token se prueban también divididos: `problem-solving` coincide con el alias `problem solving`.
4. Alias `case_sensitive`: se compara el texto original.
5. Resultado: `canonical → list[(start, end, match_type)]`.

`count_term(text, skill)` usa el mismo procedimiento restringido a los alias de `skill`; para `category == "other"` busca la secuencia de raíces del término.

### analyze_job
1. `text = normalize_text(text)`. Si `len < min_job_text_chars`, lanzar `AppError("job_text_too_short", field="job_text")`.
2. **Secciones del JD**: una línea es encabezado si tiene <= 6 palabras y coincide (sin distinguir mayúsculas) con: *required* = `requirements|qualifications|required|must have|what you('ll)? need|basic qualifications|minimum qualifications|skills`; *preferred* = `preferred|nice to have|bonus|plus`; *ignorar* = `benefits|perks|about us|about the company|equal opportunity|compensation|salary`. El texto bajo "ignorar" no aporta skills ni keywords.
3. **Skills**: ejecutar el Matcher. Para cada canónico: `jd_count`, `jd_spans`, `in_required_section` (algún span en sección *required*).
4. **Importancia** (por categoría, `max_count` = mayor `jd_count` de la categoría):
   `importance = 0.5 + 0.3 * min(jd_count, 4)/4 + 0.2 * b`, con `b = 1` si `in_required_section` o si el span aparece en el título del puesto; `b = 0.5` si no hay secciones detectadas en el JD; `b = 0` en otro caso. Redondear a 2 decimales. Rango resultante `[0.5, 1.0]`.
5. **Título**: si viene del usuario, `job_title_source="user"`. Si no, tomar la primera línea no vacía con <= 8 palabras que contenga una palabra de `job_titles.json.base` (`engineer, developer, analyst, manager, designer, ...`) → `"detected"`; quitar sufijos tras ` - `, ` | `, `(`. Si no hay, `null`/`"none"`.
6. **Other keywords** (`keywords.py`): candidatos = unigramas y bigramas de tokens no stopword, sin dígitos, de 3+ caracteres, que no se solapan con spans de skills ni con el título. Agrupar por raíz. Puntuación `= count * (1.5 si bigrama) * (1.2 si aparece en sección required)`. Conservar los que tengan `count >= 2`, descartar un unigrama si todas sus apariciones están dentro de un bigrama conservado, y quedarse con los 15 mejores. `display` = forma más frecuente; `canonical` = raíces unidas por espacio; `aliases = [display.lower()]`; `category = "other"`; importancia con la fórmula del paso 4.
7. **Educación** (`degrees.json`): patrones por nivel: doctorate `ph\.?d|doctorate|doctoral`; master `master'?s?|m\.?s\.?c?\b|mba|m\.?eng`; bachelor `bachelor'?s?|b\.?s\.?c?\b|b\.?a\.?\b|undergraduate degree|college degree`; associate `associate'?s? degree`. Las siglas cortas (`MS`, `BA`, `BS`) exigen grafía en mayúsculas y la palabra `degree` o `in` en los 5 tokens siguientes. Si aparecen varios niveles unidos por `or` (p. ej. "Bachelor's or Master's"), `required_level` = el **menor**. `evidence` = frase que contiene la coincidencia (máx. 160 caracteres). `fields` = palabras tras `in`/`of` hasta coma o punto, en minúscula, cruzadas con una lista de 40 campos.
8. **Seniority**: `min_years` = menor número capturado por `(\d{1,2})\s*\+?\s*(?:-\s*\d{1,2}\s*)?(?:years?|yrs?)` (entre 1 y 30). `level` por palabras en el título, en este orden: `intern`, `junior|entry`, `senior|sr\.?`, `lead|principal|staff`, `manager|head`, `director`, `vp|chief|c[eto]o`. Si el título no lo indica: por años (0-1 junior, 2-4 mid, 5-7 senior, 8+ lead); sin datos `unknown`.
9. **Idioma**: si menos del 20 % de los tokens son stopwords inglesas → warning `language_not_supported`.
10. Si no se detecta ningún skill hard ni soft → warning `no_skills_detected`.
11. Ordenar `skills` como indica el contrato.

## Criterios de aceptación
1. Determinismo: dos llamadas con la misma entrada producen JSON idéntico.
2. Un JD de 6 000 caracteres se analiza en menos de 150 ms (taxonomía ya cargada).
3. Todos los spans cumplen `text[start:end]` no vacío y sin espacios en los extremos.
4. Test de integridad de la taxonomía: canónicos únicos, alias únicos entre skills, sin alias que sea stopword, tamaños mínimos cumplidos.

## Casos de prueba
- `"Experience with JS, Node.js and CI/CD"` → `javascript`, `node.js`, `ci/cd`.
- `"We are going to Go big"` no detecta `go`; `"Go and Rust"` sí.
- `"managing projects"` coincide por raíz con `project management` solo si ese alias está declarado; `"managed"` solo no coincide con `management` (trie de raíces exige todos los tokens del alias).
- `"problem-solving"` y `"problem solving"` → mismo canónico, 2 apariciones.
- Alias más largo gana: `"machine learning engineer"` cuenta `machine learning`, no `learning`.
- Importancia: skill con `jd_count=4` en sección required → `1.0`; `jd_count=2` fuera → `0.65` (con secciones detectadas); `jd_count=2` en un JD sin secciones → `0.75`.
- Educación: `"Bachelor's or Master's degree in Computer Science"` → `bachelor`; `"PhD preferred"` → `doctorate`; `"MS Office"` no es máster.
- Seniority: `"5+ years"` → `min_years=5`; título `"Sr. Data Analyst"` → `senior`; `"3-5 years"` → `3`.
- Skills bajo `"Benefits"` (p. ej. "health insurance, Python classes") no se extraen.
- JD en español → `language_not_supported`.
- Other keywords: "stakeholder" repetido 3 veces aparece; una palabra con una sola aparición no.
