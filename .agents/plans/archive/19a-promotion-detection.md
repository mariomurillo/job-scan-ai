# Plan 19a. Detectar empleos bajo un encabezado desconocido (función pura)

Estado: listo para implementar (Sonnet). Fuente de intención: `19-parser-experience-in-other-sections.md`. Decisión cerrada del usuario (README, plan 18, punto 5): un bloque con forma de empleo (rango de fechas y al menos una viñeta) bajo un encabezado desconocido pasa a experiencia automáticamente.

## Decisión de arquitectura (vale para 19a a 19d)
La promoción vive **solo en el modelo del generador** (`backend/app/rewrite/`). NO se toca `backend/app/parsing/`, `app/checks/`, `ParsedDocument.sections`, `ENGINE_VERSION` ni los goldens del escaneo: el reporte sigue diciendo la verdad sobre cómo lee un ATS el CV original (encabezado no estándar). Variante alternativa (no implementar salvo orden del usuario): `19e`.

## Hechos comprobados en el código (no rediscutir)
- `parsing/sections.py`: un encabezado fuera de `headings.json` solo se reconoce si va en MAYÚSCULAS o en letra grande (→ sección `other`). En minúsculas/título ("Additional Information") NO es encabezado: el empleo cae dentro de la sección anterior (p. ej. sus líneas acaban como `skill_item`).
- `rewrite/entries.py::build_entries` numera `e1..` por sección: con dos secciones `experience` ("Experience" + "Volunteering") hay ids repetidos (`e1`, `e1`). Se arregla en 19b.

## Archivos
```
backend/app/rewrite/promote.py              # (nuevo, puro)
backend/app/rewrite/config.py               # (editar) constantes PROMOTE_*
backend/tests/rewrite/test_promote.py       # (nuevo)
```

## API
```python
@dataclass(frozen=True)
class Block:      # un empleo candidato
    header: tuple[tuple[int, int], ...]   # líneas de cabecera (offsets absolutos)
    body: tuple[tuple[int, int], ...]     # líneas del cuerpo (viñetas y continuaciones)
@dataclass(frozen=True)
class Zone:
    section_index: int
    heading: tuple[int, int] | None  # línea de encabezado virtual (Z2); None si es el de la sección (Z1)
    start: int; end: int             # cuerpo de la zona
    blocks: tuple[Block, ...]        # solo los promovidos, en orden del documento
@dataclass(frozen=True)
class Promotions:
    zones: tuple[Zone, ...]
    skipped: tuple[str, ...]         # códigos de 19a2, ordenados, sin repetir

def find_promotions(doc: ParsedDocument) -> Promotions
```
Sin efectos, determinista, nunca lanza (entrada rara → `Promotions((), ())`). No registra texto del CV en logs.

## Zonas candidatas
Compuerta global: si `"column_order_uncertain"` está en `doc.warnings` → sin zonas (ya es bloqueo).
- **Z1**: sección `kind == "other"` con `heading` no nulo cuyo texto normalizado (mismo normalizado que `parsing.sections._classify`: sin bordes de puntuación, minúsculas, espacios colapsados) NO está en `headings.json`. Zona = cuerpo de la sección.
- **Z2**: dentro de una sección `skills`, `education`, `certifications`, `projects`, `summary` u `other` conocida, una línea es **encabezado virtual** si cumple todo: línea anterior en blanco; 1 a 5 palabras; sin dígitos, `@`, `,` ni `:`; no termina en `.`; no es viñeta (`bullet_prefix == 0`); cada palabra de más de 3 letras empieza en mayúscula; `find_range` es `None`; no está en `headings.json`. Zona = desde la línea siguiente hasta el fin de la sección. Solo se acepta si contiene al menos un bloque promovido (si no, la línea queda como hoy). Nunca dentro de `contact` ni `experience`.
- En ambos casos el encabezado pasa por la lista de exclusión de 19a2; si está excluido, la zona se descarta entera.
- Una zona nunca cruza el fin de su sección. Varias zonas Z2 en una sección: cada una termina donde empieza el siguiente encabezado virtual aceptado.

## Bloques dentro de una zona
1. `lines` = líneas no vacías de la zona; cabeceras = `rewrite.entries._headers(text, lines)` (reutilizar, no copiar).
2. Cuerpo de un bloque = líneas tras la cabecera hasta lo primero que ocurra: siguiente cabecera; línea no viñeta precedida de línea en blanco; línea no viñeta que casa `^[A-Za-z][\w &/+-]{0,40}:\s` (etiqueta tipo `Languages: ...`); fin de zona. Una línea no viñeta pegada (sin blanco) a una viñeta es continuación.
3. El bloque se promueve solo si pasa todas las reglas de 19a2.
Las líneas de la zona que no pertenecen a un bloque promovido se quedan como están hoy (19b).

## Tests (`test_promote.py`, texto plano sintético vía `parse_resume(None, None, text)`)
- Z1 `ADDITIONAL INFORMATION` con empleo actual → 1 zona, 1 bloque, offsets exactos de cabecera y cuerpo.
- Z2 `Additional Information` tras `Skills` → 1 zona con `heading` no nulo; la línea `Languages: English, Spanish` final queda fuera del cuerpo.
- Dos empleos en la misma zona; empleo + líneas sueltas antes y después.
- Sin encabezado virtual (bloque con fechas y viñetas directamente en `Education`) → sin zonas.
- `column_order_uncertain` → sin zonas. Texto vacío de secciones, zona sin líneas → sin zonas, sin excepción.
- Propiedad (hypothesis, 200 casos): para cualquier texto, los bloques no se solapan, están dentro de su zona y en orden creciente.

## Verificación
`cd backend && .venv/bin/pytest tests/rewrite/test_promote.py -q && .venv/bin/ruff check app/rewrite/promote.py && .venv/bin/mypy app/rewrite/promote.py`
