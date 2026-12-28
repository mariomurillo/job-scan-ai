# Plan 16a. Verificación y cierre del parser (columnas, orden de lectura, secciones, resumen)

## Naturaleza del plan
Plan de **verificación y completado**, no de implementación desde cero. Otro agente ya está aplicando arreglos que se solapan con este plan (columnas, orden de lectura, secciones, detección del resumen). El implementador de 16a:
1. Lee el código real (`backend/app/parsing/`) **después** de que ese agente termine.
2. Comprueba cada ítem de la lista de abajo con un test que lo demuestre (si el test ya existe y pasa, lo anota y no toca nada).
3. Implementa **solo lo que falte**. No renombra ni reescribe lo que ya funciona: los nombres de función de este plan son orientativos; mandan los del código (hoy, por ejemplo, `nlp/titles.py` expone `title_cores` y `norm_tokens`, no `normalize_title`).
4. No cambia `ENGINE_VERSION` ni regenera snapshots golden: eso se concilia una sola vez en 16a2 (sección E).

Sin estos ítems el generador se niega a ejecutarse en los CV afectados (puerta de confianza de 16b).

## Evidencia de origen (caso real, PDF de 4 páginas con barra lateral derecha; sin datos personales)
- `parsing/pdf.py::_detect_columns` devolvía `None`: canal de ~2 % del ancho en x≈0.63, barra solo en la página 1.
- Texto intercalado entre columnas; `EXPERIENCE` fundido con texto de la barra; secciones detectadas `contact`, `skills` (7067 caracteres con toda la experiencia), `education`.
- Resumen sin encabezado (párrafo bajo el nombre) no detectado.
- Encabezado con viñeta (`● AWARDS`) no reconocido.

## Prerrequisitos
Ninguno. Va antes de 16b. Puede ir en paralelo con 16a2 (no comparten archivos: `weights.py` y `01-contracts.md` son de 16a2).

## Archivos (crear solo si no existen; editar solo si un ítem falla)
```
backend/app/parsing/pdf.py  sections.py  models.py  headings.json
backend/app/parsing/columns.py            # solo si la detección no vive ya en pdf.py
backend/tests/parsing/make_fixtures.py  test_columns.py  test_sections_layout.py
backend/tests/golden/cases/pdf_sidebar_right/  pdf_sidebar_left/
```

## Lista de verificación
| # | Ítem | Comportamiento exigido |
|---|---|---|
| A1 | Canal estrecho | Se detecta un canal entre columnas de ≥ 6 pt (no un % del ancho) con texto a ambos lados en ≥ 6 filas y banda vertical ≥ 25 % de la altura |
| A2 | Barra en una sola página | La barra lateral de la página 1 no obliga a tratar las demás páginas como de dos columnas |
| A3 | Sin intercalado | Ninguna línea de `text` mezcla palabras de dos columnas |
| A4 | Orden de lectura | `full` superior → columna principal de **todas** las páginas → barra lateral → `full` inferior, con línea en blanco entre bloques. La experiencia que continúa en la página siguiente no queda partida por la barra |
| A5 | Falsos positivos | Una columna con sangrías, viñetas o fechas alineadas a la derecha da `column_count == 1`; una tabla de 2 columnas cubierta por `find_tables` no es columna de página |
| A6 | Avisos | `warnings` incluye `multi_column_layout` cuando se reconstruyó y `column_order_uncertain` cuando el canal es dudoso (< 6 filas a algún lado o tramos que lo cruzan). 16b depende de estos dos códigos exactos |
| B1 | Encabezado con viñeta u ornamento | `● AWARDS`, `■ SKILLS`, `— EDUCATION —` se reconocen |
| B2 | Encabezado tipográfico | Línea de ≤ 5 palabras en negrita o ≥ 1.15 × el tamaño del cuerpo cuenta como encabezado aunque no esté en mayúsculas; `headings.json` decide el `kind` |
| B3 | Variantes en inglés | `awards`, `honors`, `languages`, `publications`, `volunteer experience`, `work`, `career summary`, `summary of qualifications`, `tech stack`, `tools` |
| B4 | Resumen implícito | Sin sección `summary`, un párrafo de ≥ 25 palabras con al menos una frase terminada en punto tras las líneas de contacto se separa como `Section(kind="summary", heading=None)` |
| B5 | Encabezado de línea completa | Un encabezado solo cuenta si ocupa la línea completa de su región |

**Solo inglés** (decisión del usuario): no se añaden encabezados, plantillas ni raíces en español. Un CV que no está en inglés se rechaza en la puerta de confianza (16b, código `unsupported_language`); el parser no necesita entenderlo.

## Criterios de aceptación
1. Fixture `sidebar_right.pdf` (reportlab, 4 páginas, barra derecha solo en la página 1, canal de 10 pt en x≈0.63, `EXPERIENCE` a la misma altura que texto de la barra, resumen sin encabezado, `● AWARDS`): `column_count == 2`; secciones en orden `contact, summary, experience, other(awards), education, skills`; la sección `experience` contiene las 4 páginas y ninguna palabra de la barra.
2. `sidebar_left.pdf` y `two_equal_columns.pdf`: sin intercalado. El caso golden `pdf_two_columns_table` sigue en su rango.
3. Tres PDF de una columna (sangrías, viñetas, fechas a la derecha): `column_count == 1`.
4. Parseo del fixture de 4 páginas < 1.5 s. `make test` verde.
5. El informe del implementador incluye una tabla ítem → `ya estaba` / `completado` / `implementado`, con el test que lo prueba.

## Casos de prueba
`test_columns.py`: canal de 6, 10 y 30 pt; barra en una sola página; encabezado a ancho completo sobre dos columnas; tabla de 2 columnas; página con < 10 palabras. `test_sections_layout.py`: B1 a B5.

(continúa en `16a2-prereq-title-stem-acceptance.md`)
