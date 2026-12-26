# Plan 19c. Motor, verificador y exportación con entradas promovidas

Depende de 19b2. Un agente.

## Problema
El motor supone que `model.experience` va del empleo más reciente al más antiguo: `length._by_relevance` recorta primero las últimas entradas y protege las `PROTECTED_RECENT_ENTRIES` primeras; `redact._recent_ids` trata las `RECENT_ENTRIES` primeras como recientes. Un empleo ACTUAL promovido desde el final del documento sería tratado como el más antiguo: se le recortarían viñetas antes que a ningún otro.

## Archivos
```
backend/app/rewrite/recency.py           # (nuevo, puro)
backend/app/rewrite/length.py            # (editar) _by_relevance
backend/app/rewrite/redact.py            # (editar) _recent_ids
backend/app/rewrite/builder.py           # (editar) base_item: encabezado
backend/tests/rewrite/test_recency.py, test_engine_promoted.py, test_export_promoted.py   # (nuevos)
```

## `recency.py`
```python
def recency_ids(model: ResumeModel) -> list[str]   # del más reciente al más antiguo
```
- Sin entradas `promoted` → `[e.id for e in model.experience]` (comportamiento actual, byte a byte).
- Con promovidas: las no promovidas conservan su orden relativo. Cada promovida, en orden del documento, se inserta delante de la primera no promovida cuyo fin sea estrictamente anterior al suyo; si ninguna lo es, al final. Fin = último índice de `checks.dates.date_ranges(texto del span dates)` (`Present/Current/Now` = hoy). Promovida o no promovida sin fecha legible: la promovida va al final; la no promovida nunca se usa como punto de inserción.
- Solo afecta a QUÉ se recorta o se protege. No cambia el orden de `model.experience`, de los ítems ni de la salida.
`length._by_relevance` y `redact._recent_ids` usan `recency_ids(model)` en lugar de la lista directa.

## Dónde se imprime el empleo promovido
**En su sitio**, bajo su encabezado original, sin moverlo junto a las demás experiencias (regla 16.2: no se reordenan secciones ni entradas). Es lo que ya sale solo: los ítems se ordenan por posición del span.
Único cambio de texto, en `Builder.base_item` para spans `heading`: si TODAS las líneas no vacías de la zona de ese encabezado pertenecen a bloques promovidos (la sección solo contiene empleos), el encabezado se normaliza a `Experience` con `op="normalize_heading"` y `REASON_HEADING`, igual que los demás encabezados estándar. Si la zona mezcla empleo y otras líneas (`Languages: ...`), el encabezado queda como en el CV (Z1: tal cual; Z2: tal cual). Para saberlo, este plan edita también `rewrite/structure.py` (añadirlo a "Archivos"): en ese caso guarda `section_overrides[heading_sid] = "experience"` (en vez de `"other"` en Z2 o de nada en Z1) y `base_item` ya lo resuelve con `STANDARD` vía `section_kind`.
Decisión abierta D3 (README): partir la sección mixta en `Experience` + encabezado original. No implementar.

## Verificador (`check_structure.py`, `checker.py`): sin cambios de código, sí de tests
- `reordered_entries`, `moved_bullet`, `merged_entries`, `missing_entry`, `unknown_entry`: operan por `entry_id` y por orden de `model.experience`; como 19b lo deja en orden del documento, siguen valiendo. Comprobar con test que un borrador que mueva `p1` delante de `e1` da `reordered_entries`.
- `reordered_sections`: usa `section_index` real; sin cambio.
- `unaccounted_span`: todos los spans nuevos (encabezado virtual, cabecera, viñetas, líneas sueltas) deben tener ítem. Test explícito.
- `forbidden_drop`: los spans `entry_title/company/dates` del promovido quedan protegidos como los demás; antes eran `skill_item`/`other_line` (se podían quitar). Es el efecto buscado.

## Exportación (`export/docx.py`, `pdf.py`, `text.py`): sin cambios de código
Se guían por `role`, no por `section`. Tests: exportar DOCX y PDF del CV sintético, re-parsear y comprobar que cargo, empresa, fechas y viñetas del promovido aparecen una sola vez, en el mismo orden relativo que en el original, y que el estimador de páginas (17c) no cambia de más de 0 páginas respecto al conteo real.

## Tests del motor (`test_engine_promoted.py`)
- Empleo actual promovido al final + 3 empleos antiguos, CV largo: los `drop` de longitud empiezan por la entrada más antigua real y el promovido conserva sus viñetas (está entre las protegidas).
- `reorder_bullets` propone reordenar viñetas dentro de `p1`; ninguna viñeta sale de su entrada.
- Dato del usuario (18c) sobre `p1` → viñeta `user_fact` insertada dentro de `p1`, verificador sin violaciones.
- Paso LLM con proveedor falso: la empresa de `p1` se redacta como `[COMPANY_n]` y `p1` cuenta como reciente.
- Zona solo con empleos → encabezado `Experience` con cambio `normalize_heading`; zona mixta → encabezado intacto.
- `test_engine_golden.py` y `test_order_preserved.py` existentes pasan sin regenerar.

## Verificación
`cd backend && .venv/bin/pytest tests/rewrite -q && .venv/bin/ruff check app && .venv/bin/mypy app`
