# Plan 19d. Corpus sintético, no regresión y documentación

Depende de 19c. Un agente. Solo datos sintéticos: prohibido leer `data/` o copiar texto de un CV real.

## Archivos
```
backend/tests/rewrite/corpus/resumes_promoted.py     # (nuevo) textos
backend/tests/rewrite/test_promoted_corpus.py        # (nuevo)
backend/tests/rewrite/test_promoted_no_scan_change.py # (nuevo)
backend/tests/api/test_rewrite_promoted_e2e.py       # (nuevo)
docs/ (la página del generador que ya exista) + README raíz: un párrafo
.agents/README.md                                    # nota final del plan 19 (edición pequeña)
```

## Corpus (`resumes_promoted.py`), personas inventadas (`Jane Roe`, `Globex Inc`, `example.com`)
Positivos (cada uno ≥ 200 palabras para pasar `MIN_WORDS`, con Summary, Experience con 2 empleos antiguos, Education, Skills):
| id | forma |
|---|---|
| `P_ADDL_UPPER` | `ADDITIONAL INFORMATION` al final con el empleo actual (`Jan 2022 - Present`) + línea `Languages: ...` |
| `P_ADDL_TITLE` | igual con `Additional Information` (Z2, tras `Skills`) |
| `P_OTHER_AFTER_EDU` | `Other` tras `Education`, cabecera en tres líneas |
| `P_PROF_ACTIVITIES` | `PROFESSIONAL ACTIVITIES` entre Summary y Experience (promovido ANTES de `e1`) |
| `P_TWO_JOBS` | `CAREER HIGHLIGHTS` con dos empleos y nada más (encabezado → `Experience`) |
| `P_ONLY_PROMOTED` | sin sección Experience; todo bajo `RECENT ROLES` |
| `P_NO_TITLE_WORD` | cabecera `Globex Inc | 2020 - 2022` sin palabra de cargo, una columna |
| `P_MMYYYY` | fechas `01/2022 – Current`, viñetas `•` |
Cada positivo también como DOCX (`builders.docx_plain`) y PDF (`builders.pdf_single`); `P_ADDL_UPPER` además con `builders.pdf_sidebar`.
Negativos: los 8 de 19a2, más `N_EDU_BULLETS` (educación estándar con fechas y viñetas), `N_PROJECTS_DATED` (sección `Projects` con rangos y viñetas), `N_YEAR_LINE` (`Additional Information` con `Driving licence since 2015`).

## Tests
`test_promoted_corpus.py` (parametrizado por caso y formato):
- Positivos: ids esperados, `promoted` correcto, cargo/empresa/fechas esperados, nº de viñetas; `trust.ok`; aviso `experience_promoted`; generar con el motor determinista → verificador sin violaciones; ningún token del borrador ausente del original (reutilizar `noinv_helpers`); orden de entradas en la salida = orden en el documento.
- Negativos: `model.experience` sin `p*`; modelo idéntico al de antes del plan salvo `model_version` y `promotion_skipped`; código `skipped` esperado.
- Sidebar: con `column_order_uncertain` nada se promueve; sin él y con palabra de cargo, sí.
`test_promoted_no_scan_change.py`: para todo el corpus nuevo y el existente, `run_scan` (o la función de escaneo pura que usan los goldens) da un `ScanReport` idéntico antes y después. Como 19 no toca parsing/checks, basta afirmar por `git diff --stat` en la revisión y con este test: `backend/app/parsing`, `app/checks`, `app/scoring`, `app/nlp` sin cambios; `ENGINE_VERSION == "1.1.0"`; `pytest tests/golden` verde sin `--update`.
`test_rewrite_promoted_e2e.py` (proveedor `none` y proveedor falso): subir `P_ADDL_TITLE` → escanear → crear borrador → `entry_options` contiene el empleo actual → confirmar un skill sobre él → exportar DOCX/PDF → re-escanear el exportado: el skill cuenta y el empleo aparece. Fuzz: 300 textos aleatorios con encabezados y rangos barajados → nunca 500, nunca excepción.
Propiedades (hypothesis): quitar el bloque promovido del texto no cambia las huellas de las demás entradas; añadir un negativo a un CV del corpus no cambia `model.experience`.

## Goldens
- Escaneo (`tests/golden/cases`, 6 casos): NO se regeneran. Si algún caso cambia, es un fallo del implementador (tocó algo fuera de `rewrite/`): parar y avisar.
- Motor (`test_engine_golden.py`): no deberían cambiar (el corpus actual no tiene zonas). Si alguno cambia, revisar caso por caso: mostrar al usuario el diff de ítems, aceptar solo diferencias explicadas por una entrada `p*` o por ids `e*` de una segunda sección experience; nunca regenerar en bloque.

## Pasada adversaria (el mismo agente, al final)
Buscar al menos 10 textos que engañen a las reglas (educación con palabra de cargo, proyecto con `Lead`, premios con rango, encabezado virtual falso dentro de un párrafo). Cada hallazgo: test `xfail(strict=True)` documentado o ajuste de `PROMOTE_*` con su negativo. Informar de los que queden.

## Documentación
Un párrafo en la guía del generador: qué es un empleo "reconocido bajo un encabezado no estándar", que el reporte del escaneo no cambia, que el borrador antiguo pide regenerar una vez, y cómo actuar si el empleo sigue sin aparecer (usar el encabezado `Experience` en el CV).

## Verificación final
`make test` (o `cd backend && .venv/bin/pytest -q` y `cd frontend && npm test -- --run`), cobertura de `rewrite/promote.py` y `recency.py` ≥ 95 %.
