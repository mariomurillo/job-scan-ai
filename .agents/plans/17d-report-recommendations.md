# Plan 17d. "Report recommendations": qué hace el generador con cada aviso del reporte

## Objetivo
Que ninguna recomendación del escaneo original quede ignorada en silencio. Para cada check del reporte con `status` `warn` o `fail`, el borrador devuelve un `ReportItem` que dice una de cuatro cosas: lo arreglamos (y con qué cambio), necesitamos un dato tuyo, no se puede arreglar sin inventar, o no aplica al CV generado.

## Prerrequisitos
17a2, 17b, 17c2 (usa `user_location`, `LengthInfo`, `PagesInfo`). Puede empezarse contra esos contratos.

## Archivos
```
backend/app/rewrite/report_items.py     # (nuevo) build_report_items(), tabla RULES
backend/app/rewrite_api_schemas.py      # (editar) ReportItem; RewriteOut.report_items, length, pages
backend/app/services/rewrite_store.py   # (editar) to_out los calcula en cada vista (no se persisten)
backend/app/services/rewrite_decisions.py # (editar) refrescar words/pages *_after_accepted
backend/tests/rewrite/test_report_items.py  backend/tests/api/test_rewrite_report_items_api.py
```

## Contrato
```python
ReportItemStatus = Literal["fixed", "proposed", "needs_input", "cannot_fix", "not_applicable"]
class ReportItem(BaseModel):
    check_id: str                 # p. ej. "recruiter.word_count"
    title: str                    # CheckResult.title
    check_status: Literal["warn", "fail"]
    report_message: str           # CheckResult.message (tal cual)
    recommendation: str | None    # CheckResult.recommendation (tal cual)
    status: ReportItemStatus
    message: str                  # frase propia, de la tabla de 17d2
    change_ids: list[str] = []    # cambios que lo arreglan (para enlazar en la UI)
    action: Literal["location_form", "facts_form", "review_changes"] | None = None
```
- `proposed`: hay cambios **pendientes** que lo arreglan. `fixed`: lo arregla la plantilla, o los cambios ya están aceptados, o el dato del usuario ya está puesto. Si el usuario rechaza todos los cambios de un ítem → vuelve a `cannot_fix` con el mensaje `declined` ("You declined this change.").
- Orden: el del reporte (`REGISTRY`). Solo checks `warn`/`fail`; los `pass` e `info` no se listan.
- `RewriteOut` gana `report_items: list[ReportItem] = []`, `length: LengthInfo | None`, `pages: PagesInfo | None`.
- Fuente de los checks: `report_json` del escaneo original (`Scan`), sin recalcular. Si un `check_id` no está en `RULES` (check futuro) → `cannot_fix` con el mensaje genérico `unknown` ("The generator does not handle this recommendation yet."). Test que recorre `app.checks.REGISTRY` y falla si falta una regla: obliga a decidir al añadir un check.

## `build_report_items(checks, draft, length, pages, location, doc) -> list[ReportItem]`
Función pura. Cada regla de `RULES: dict[str, Callable]` recibe el contexto y devuelve `(status, message_key, change_ids, action)`. La tabla completa de los 21 checks y sus textos está en **17d2**.

Cómo se localizan los cambios que arreglan algo (sin ids mágicos nuevos salvo los ya definidos):
| Aviso | Cambios |
|---|---|
| `searchability.summary` | `Change.op == "compose_summary"` |
| `searchability.section_headings` | `Change.op == "normalize_heading"` |
| `searchability.job_title_match` | el cambio del titular de `headline.add_headline` |
| `searchability.contact_address` | `c_location` |
| `recruiter.word_count` | `length.drop_change_ids` |
| `formatting.page_count` | `pages.drop_change_ids` + `pages.density_change_id` |
| `formatting.tables/columns/images` | el `normalize_format` de `Builder._format_change` |

## Verificación honesta de "fixed"
Para `summary`, `section_headings`, `job_title_match`, `contact_address` y `word_count` el estado no se afirma por construcción: se re-ejecuta el check correspondiente de `app.checks` sobre `parse_resume(None, None, preview_text)` (texto con lo aceptado; y con todo aplicado para `proposed`). Solo si ese check pasa se dice `fixed`/`proposed`; si mejora pero no pasa → `proposed`/`fixed` no se usa y se devuelve `cannot_fix` con el mensaje `partial` correspondiente. Es el mismo principio que la estimación de puntuación: mismas funciones que un escaneo real. Los checks de `formatting.*` no se pueden re-ejecutar sobre texto (necesitan `layout`): se declaran arreglados por la plantilla, y hay un test de ida y vuelta (exportar DOCX → `parse_resume` → `run_checks`) que lo demuestra para `fonts`, `font_size`, `tables`, `columns`, `images`, `header_footer`.

## Criterios de aceptación
1. Para el CV de ejemplo sin dirección, >1 000 palabras y 3 páginas: `report_items` contiene `contact_address` (`needs_input`, `action="location_form"`), `word_count` (`proposed`, con ids) y `page_count` (`proposed`).
2. Tras `PUT /location` y aceptar todo: los tres pasan a `fixed`.
3. Todo check `warn`/`fail` del reporte original aparece exactamente una vez.
4. No se persiste nada nuevo: borradores antiguos devuelven `report_items` calculados al vuelo.
5. Coste: `to_out` sigue dentro del presupuesto de rendimiento existente (+ ≤ 150 ms en un CV de 1 500 palabras; test en `tests/perf`).
