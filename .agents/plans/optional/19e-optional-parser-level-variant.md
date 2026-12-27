# Plan 19e (opcional, NO implementar sin orden expresa del usuario). Promoción también en el escaneo

Decisión abierta D1 del plan 19. Por defecto (19a a 19d) la promoción vive solo en el generador y el escaneo no cambia. Esta variante la lleva además al escaneo.

## Qué cambiaría
`parsing/__init__.py::parse_resume` llamaría a `find_promotions` (movida a `app/parsing/`) y partiría las secciones: cada bloque promovido pasa a ser una `Section(kind="experience", heading=None)` en su sitio; el resto de la zona sigue siendo `other`. Checks afectados:
| check | efecto |
|---|---|
| `searchability.section_headings` | puede pasar de `fail`/`warn` a `pass` si no había sección experience |
| `search_match` fechas (`section_or_all(doc, "experience")`) | cuenta también las fechas del promovido |
| `recruiter` logros medibles y años de experiencia (`total_years`) | suben; puede cambiar `job_level_match` |
| `job_title_match`, educación, palabras, resumen | sin cambio |
La nota (match rate) puede subir en CVs con el patrón.

## Compromisos
- A favor: reporte y generador coherentes; los años de experiencia incluyen el empleo actual.
- En contra: el reporte dejaría de avisar de un problema real (un ATS de verdad no lee "Additional Information" como experiencia: el consejo correcto es cambiar el encabezado, y el CV generado ya lo arregla cuando la zona solo tiene empleos); cambia notas ya guardadas en el historial; obliga a regenerar goldens.
Recomendación del redactor: **no hacerlo**. Como mucho, añadir al reporte un consejo informativo (sin efecto en la nota) "un empleo aparece bajo un encabezado no estándar".

## Política de `ENGINE_VERSION` si se hace
Es un cambio del lector que altera resultados del escaneo → **sí se sube**: `1.1.0` → `1.2.0` (a diferencia de los cambios de taxonomía, que solo mueven `nlp/data/VERSION`). Consecuencias: todos los borradores quedan `rewrite_outdated`; los escaneos guardados conservan su `engine_version` antiguo y no se recalculan. `MODEL_VERSION` de 19b2 seguiría existiendo.

## Regeneración de goldens, caso por caso (nunca en bloque)
1. Antes de tocar código: `pytest tests/golden -q` verde y copia de `tests/golden/cases` en el scratchpad.
2. Tras el cambio, para cada uno de los 6 casos: ejecutar solo ese caso, guardar el diff del snapshot (nota, estado de cada check, secciones).
3. Clasificar cada diferencia: (a) explicada por un bloque promovido presente en ese CV; (b) cualquier otra cosa. Con los 6 casos actuales se espera **cero diferencias** (ninguno tiene el patrón); cualquier diferencia es (b) y es un fallo.
4. Añadir 2 casos golden nuevos sintéticos (uno positivo, uno negativo) con sus expectativas escritas a mano antes de generar el snapshot.
5. Presentar al usuario la tabla caso → nota antes/después → causa; regenerar solo los aprobados; un único commit con el salto de versión y los goldens.

## Archivos que tocaría
`backend/app/parsing/__init__.py`, `app/parsing/promote.py` (movido), `app/scoring/weights.py`, `tests/golden/cases/*`, `tests/golden/build_golden_files.py`, `specs/01-contracts.md`, y `rewrite/structure.py` (dejaría de necesitar `section_overrides` para Z1).
