# Plan 17c2. Ajuste a dos páginas (densidad de diseño + recorte)

## Objetivo
El reporte avisa `formatting.page_count` (1 o 2 páginas aprueban; 3 avisa; más falla). El generador intenta que el CV generado quepa en `max_pages_hint = 2` páginas A4, primero con un ajuste de **diseño** que no toca el contenido y, solo si no basta, con el recorte de viñetas de 17b. Muestra "Estimated pages: N → M" dejando claro que es una estimación.

## Prerrequisitos
17b y 17c.

## Archivos
```
backend/app/rewrite/fit_pages.py        # (nuevo) plan_pages()
backend/app/rewrite/length.py           # (editar) plan_length acepta un predicado `fits`
backend/app/rewrite/engine.py           # (editar) paso de páginas tras el de palabras
backend/app/rewrite/types.py            # (editar) PagesInfo, RewriteResult.pages
backend/app/rewrite/export/__init__.py, docx.py, pdf.py  # (editar) densidad según el cambio aceptado
backend/app/rewrite/check_structure.py  # (editar) regla del cambio de densidad
backend/tests/rewrite/test_fit_pages.py
```

## Orden de los pasos en el motor
1. Paso de palabras (17b) con objetivo `WORDS_MAX`.
2. `est_normal = estimate_pages(layout con todo aplicado, SPECS[("docx","normal")])`. Si `<= max_pages_hint`: fin.
3. `est_compact` con `SPECS[("docx","compact")]`. Si `<= max_pages_hint`: se propone **solo** el cambio de densidad.
4. Si no: se propone el cambio de densidad **y** se llama a `plan_length(b, weights, fits=lambda: estimate_pages(compact) <= max_pages_hint)` con las mismas reglas de candidatas, orden, mínimos y tope de 17b. Las bajas adicionales llevan `REASON_DROP_PAGES = "No skill from the job posting and no figure here; removing it helps the resume fit on two pages."`
5. Si aun así no cabe: no se fuerza nada más. `status="too_long_unfixable"` o `"partly_fixed"`.

## Cambio de densidad
`Change(id="c_density", op="normalize_format", item_ids=[], before="Standard spacing (11 pt, 20 mm margins)", after="Compact spacing (10.5 pt, 15 mm margins)", reason=REASON_DENSITY, decision="pending")`.
`REASON_DENSITY = "Slightly tighter spacing so the resume fits on fewer pages. The text is not changed and the font stays at 10 pt or larger."`
- Es un cambio de formato, no de contenido: no tiene ítems, no afecta a `render_text` ni a la puntuación.
- Exportación: `export_draft` y `DocxResumeExporter` usan `compact` si y solo si existe un `Change` con `id == "c_density"` y `decision == "accepted"`; en otro caso `normal`.
- Verificador: un `Change` `normalize_format` sin ítems solo puede tener `id` `c_density` o ser el de `Builder._format_change`; `c_density` con `after` distinto del literal → se rechaza el cambio (`bad_format_change`, nivel cambio, no fatal). No existe densidad por debajo de `compact`: imposible bajar de 10 pt o de 12,7 mm aunque el borrador almacenado se manipule (los valores salen de `SPECS`, no del borrador).

## Contrato
```python
class PagesInfo(BaseModel):
    source_pages: int | None      # doc.page_count del archivo original (None si texto pegado)
    estimated_before: int         # CV generado, densidad normal, sin bajas de longitud
    estimated_after_all: int      # todas las propuestas aplicadas
    estimated_after_accepted: int # según decisiones actuales (se refresca en cada vista)
    target: int = 2
    density: Literal["normal", "compact"]   # la que se usaría al exportar ahora
    status: Literal["in_range", "fixed", "partly_fixed", "too_long_unfixable"]
    is_estimate: bool = True
    drop_change_ids: list[str] = []
    density_change_id: str | None = None
```
`estimated_before` se refiere al documento generado (plantilla propia), no al original: el original puede tener 3 páginas y el generado caber en 2 solo por la plantilla; por eso se devuelven ambos (`source_pages` y `estimated_before`).

## Re-escaneo
Al aplicar, el DOCX generado se sube y se escanea. `parsing/docx.py` calcula `page_count` a su manera: puede diferir de la estimación. Se añade al `ApplyOut` nada nuevo; en su lugar la UI (17e) advierte que el recuento final depende del procesador de textos. Test de integración: para el corpus, `page_count` del escaneo hijo `<= estimated_after_accepted` (el estimador es cota superior). Si ese test no se cumple con el contador real de `parsing/docx.py`, **no** tocar el parser: registrar la diferencia como `xfail` documentado y avisar (decisión del usuario).

## Criterios de aceptación
1. CV que ya cabe en 2 páginas: sin `c_density`, sin bajas, `status="in_range"`.
2. CV de 2,2 páginas: solo `c_density` pendiente; aceptado → `estimated_after_accepted == 2`; rechazado → 3.
3. CV de 3,5 páginas con relleno: `c_density` + bajas, `estimated_after_all <= 2`.
4. CV de 4 páginas sin viñetas prescindibles: `too_long_unfixable`, ninguna entrada eliminada.
5. La estimación de puntuación es idéntica con y sin `c_density`.
6. Exportar con `c_density` aceptado: fuente del cuerpo 10,5 pt (DOCX) y márgenes 15 mm; re-escanear → `formatting.font_size = pass`.

## Casos de prueba
Los 6 criterios; borrador manipulado con `c_density.after="6 pt"` → cambio rechazado y exportación en `normal`; `page_size="LETTER"`; texto pegado (`source_pages=None`); determinismo de ids.
