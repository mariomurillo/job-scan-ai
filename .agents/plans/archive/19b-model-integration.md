# Plan 19b. Integrar las promociones en `ResumeModel`

Depende de 19a + 19a2. Requisito previo: 18c2 terminado (revalidación por huella).

## Archivos
```
backend/app/schemas/rewrite.py           # (editar) 3 campos con valor por defecto
backend/app/rewrite/entries.py           # (editar) build_entries: ids
backend/app/rewrite/structure.py         # (editar) _fill, build_resume_model
backend/app/rewrite/builder.py           # (editar) section_kind
backend/app/rewrite/config.py            # (editar) MODEL_VERSION = 2
backend/tests/rewrite/test_structure_promoted.py   # (nuevo)
```

## Esquema (compatibles: los `model_json` antiguos cargan con los valores por defecto)
```python
class ExperienceEntry:  promoted: bool = False
class ResumeModel:
    model_version: int = 1                      # build_resume_model escribe config.MODEL_VERSION
    section_overrides: dict[SpanId, str] = {}   # span -> "experience" | "other"
    promotion_skipped: list[str] = []           # códigos de 19a2
```
Actualizar `specs/01-contracts.md` si lista estos modelos.

## Ids de entrada (estables para borradores antiguos)
- `build_entries(b, start, end, section_index, first_n=1, prefix="e")`: el id es `f"{prefix}{first_n + n}"`.
- Entradas de secciones `experience`: `e1..eN` **continuando** entre secciones (arregla los ids repetidos con "Experience" + "Volunteering"; la primera sección no cambia de ids).
- Entradas promovidas: `p1..pK` en orden del documento, `promoted=True`. Así ninguna entrada ya existente cambia de id por culpa de una promoción.
- `model.experience` queda ordenado por **posición en el documento** (inicio del primer span de la entrada), mezclando `e*` y `p*`. Regla 16.2: no se reordena nada; la entrada promovida conserva su sitio. Ordenar al final de `build_resume_model` con sort estable.

## `structure.py`
En `build_resume_model`: `promo = find_promotions(doc)` una vez; pasar a `_fill` las zonas de cada sección. Para una sección con zonas:
1. El texto **antes** de la primera zona Z2 (y toda sección sin zona) se procesa exactamente como hoy, pero limitado a `[start, zona.heading.start)`.
2. Encabezado virtual (Z2): `b.add(..., "heading", si)` y `section_overrides[sid] = "other"`.
3. Cada bloque: cabecera con `parse_header` y cuerpo con `entries._body_items` (mismo código que `build_entries`; extraer un helper `add_entry(b, eid, header_lines, body_lines, si)` en `entries.py` y usarlo en ambos sitios). Todos sus spans → `section_overrides[sid] = "experience"`.
4. Resto de líneas de la zona → `_plain_lines(..., "other_line")`; en Z2 además `section_overrides[sid] = "other"`. Se añaden a `model.other` como `(texto del encabezado, ids)` (en Z1 ya ocurre hoy).
5. `model.promotion_skipped = list(promo.skipped)`.
Invariantes que deben seguir cumpliéndose: spans disjuntos; cada carácter no blanco cubierto como hoy (la cobertura no baja); `sp.section_index` sigue siendo el índice real en `doc.sections` (el verificador `reordered_sections` no cambia).

## `builder.py`
`section_kind(sp)`: `self.model.section_overrides.get(sp.id)` si existe; si no, lo de hoy. Con esto los ítems del empleo promovido salen con `section="experience"`, `entry_id="p1"` y en su posición original (los ítems ya se ordenan por `sp.start`); no se convierten en skills ni entran en `stuffing`/`reorder` como skills.

## Salida esperada con el CV sintético de 19d (`Skills` + `Additional Information` + empleo actual)
`model.experience` ids `["e1", "p1"]`; `p1.title`, `company`, `dates` rellenos, 2 viñetas; `model.skills` sin las líneas del empleo; `model.other == [("Additional Information", [<Languages...>])]`.

## Tests (`test_structure_promoted.py`)
- El caso anterior en Z1 y Z2; dos promovidos (`p1`, `p2`); promovido situado ANTES de la sección Experience (`["p1", "e1", "e2"]`).
- Dos secciones experience → ids `e1, e2, e3` sin repetir.
- `entry_fingerprint` de las entradas `e*` idéntico con y sin el bloque promovido en el texto.
- Modelo antiguo (JSON sin los campos nuevos) carga con `model_version == 1`.
- Para todo el corpus actual: `build_resume_model(doc)` igual que antes salvo `model_version` (comparar `model_dump(exclude={"model_version"})` contra una instantánea tomada ANTES de editar; guardarla en `/tmp`, no en el repo). Excepción permitida y documentada: ids de la segunda sección experience.
- `Builder.build_base()`: ítems del promovido con `section == "experience"`; orden de ítems igual al orden de spans.

## Verificación
`cd backend && .venv/bin/pytest tests/rewrite -q -x && .venv/bin/pytest tests/golden -q` (los goldens del escaneo deben pasar sin regenerar) `&& .venv/bin/ruff check app && .venv/bin/mypy app`
