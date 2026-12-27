# Plan 03. Parseo de CV (PDF, DOCX, texto)

## Objetivo
Implementar `parse_resume(data, filename, text) -> ParsedDocument` (`specs/01-contracts.md` secciones 2 y 7): extraer texto, secciones, contacto y metadatos de formato.

## Prerrequisitos
Plan 01. Biblioteca pura: sin FastAPI ni DB.

## Archivos
```
backend/app/parsing/
├── __init__.py        # parse_resume (reemplaza el stub)
├── detect.py          # sniff_type(data) -> "pdf" | "docx" | None
├── pdf.py             # extract_pdf(data) -> RawDoc
├── docx.py            # extract_docx(data) -> RawDoc
├── clean.py           # clean_text(raw) -> str
├── sections.py        # split_sections(text) -> list[Section]
├── contact.py         # extract_contact(text, header_footer_text) -> ContactInfo
└── headings.json      # sinónimos de encabezados
backend/tests/parsing/  # tests + make_fixtures.py (genera PDFs/DOCX con reportlab/python-docx)
```
`RawDoc` (interno): `text`, `page_count`, `layout: LayoutInfo`, `header_footer_text: str`, `warnings`.

## Algoritmo

### 1. Detección y límites
- `sniff_type`: `data[:5] == b"%PDF-"` → pdf; ZIP (`PK\x03\x04`) que contiene `word/document.xml` → docx; otro → `ParseError("unsupported_type")`.
- `len(data) > settings.max_upload_bytes` → `file_too_large`.
- Entrada `text`: `source_type="text"`, `layout=None`, `page_count=1`.

### 2. PDF (`pdfplumber`)
- Abrir desde `BytesIO`. Si pide contraseña → `encrypted_pdf`. Cualquier otra excepción → `corrupt_file`.
- Máximo 10 páginas; si hay más, procesar las 10 primeras y añadir warning `truncated_pages`.
- Por página: `page.extract_words(extra_attrs=["fontname","size"], use_text_flow=False)`.
- **Columnas**: histograma de `x0` de las palabras en 50 cubetas sobre el ancho; hay 2 columnas si existe una franja vertical vacía de al menos 4 % del ancho situada entre el 30 % y el 70 %, con al menos 15 % de las palabras a cada lado y que abarca más del 50 % del alto con texto. `column_count` = máximo entre páginas (1 o 2).
- **Orden de lectura**: si 2 columnas, primero las líneas que cruzan la franja (cabecera), luego columna izquierda de arriba abajo, luego derecha. Si 1 columna, orden por `top` y luego `x0`. Agrupar palabras en líneas con tolerancia `|top_a - top_b| <= 3`.
- **Párrafos**: insertar línea en blanco cuando el salto vertical entre líneas supera 1.6 veces la altura mediana de línea.
- **Fuentes**: agregar caracteres por `(fontname sin prefijo de subconjunto "ABCDEF+", size redondeado a 0.5)`; `char_share` = fracción; conservar las 8 mayores.
- `table_count = sum(len(page.find_tables()))`; `image_count = sum(len(page.images))`.
- **Encabezado/pie**: palabras con `top < 6 %` o `bottom > 94 %` del alto. `has_header_footer_text` si hay alguna; su texto va a `header_footer_text`.
- `extractable_ratio` = páginas con >= 20 caracteres / páginas. Si el total de caracteres < 200 → `ParseError("scanned_pdf")`. Si `extractable_ratio < 1` → warning `low_text_density`.
- `has_text_boxes = False` en PDF (no detectable).

### 3. DOCX (`python-docx`)
- Recorrer `document.element.body` en orden: párrafos y tablas. De tablas, concatenar celdas por fila con `" | "` y filas con `\n`.
- Encabezados y pies de cada sección → `header_footer_text` (no se añaden a `text`, salvo que `text` no contenga email: en ese caso se anteponen).
- `table_count = len(document.tables)`; `image_count = len(document.inline_shapes)` + número de elementos `w:drawing` anclados.
- `has_text_boxes`: existe algún `w:txbxContent` en el XML. Su texto se añade al final de `text` y se emite warning `text_in_text_boxes`.
- `column_count`: atributo `w:num` de `w:cols` en `sectPr` (def. 1).
- Fuentes: por *run*, `run.font.name` o la del estilo o `"default"`, y tamaño en pt (`None` → estilo → 11). Ponderar por longitud del texto.
- `page_count`: leer `docProps/app.xml` `<Pages>`; si falta, `max(1, ceil(word_count / 500))`.

### 4. Limpieza (`clean_text`)
Normalizar a NFKC; reemplazar ligaduras; viñetas (`•◦▪●■–—*` al inicio de línea) por `"- "`; comillas tipográficas por rectas; quitar caracteres de control; colapsar espacios; unir palabras partidas por guion al final de línea (`foo-\nbar` → `foobar` solo si la siguiente línea empieza en minúscula); máximo 2 saltos de línea seguidos; `strip`. `word_count = len(re.findall(r"[A-Za-z0-9][\w'+#.-]*", text))`. Texto final < 200 caracteres → `empty_document`; > `max_text_chars` → `text_too_long`.

### 5. Secciones
`headings.json`: mapa `SectionKind` → lista de encabezados en minúscula. Mínimo:
- `summary`: summary, professional summary, profile, about me, objective, career objective
- `experience`: experience, work experience, professional experience, employment history, work history, career history
- `education`: education, academic background, education and training
- `skills`: skills, technical skills, core competencies, key skills, areas of expertise, technologies
- `projects`: projects, personal projects, selected projects
- `certifications`: certifications, licenses, licenses & certifications, courses

Una línea es encabezado si, tras quitar `:` final y puntuación de adorno: tiene de 1 a 5 palabras, no termina en punto, y su forma en minúscula está en el mapa. Además se marca como encabezado **no estándar** (kind `other`) una línea de 1 a 4 palabras toda en MAYÚSCULAS, sin dígitos, precedida de línea en blanco. El texto antes del primer encabezado es `contact` (`heading=null`). Cada sección va desde su encabezado hasta el siguiente.

### 6. Contacto
- Email: `[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}`.
- Teléfono: `(?:\+?\d{1,3}[\s.-]?)?(?:\(\d{2,4}\)|\d{2,4})[\s.-]?\d{3,4}[\s.-]?\d{3,4}`, con 9 a 15 dígitos en total y que no sea un rango de años.
- URL: `https?://\S+` y dominios desnudos `(?:www\.)?(linkedin\.com|github\.com|gitlab\.com)/\S+`. `linkedin_url` = primera que contenga `linkedin.com/in/`.
- Dirección (`has_address`): en las primeras 12 líneas, patrón `Ciudad, ST` (`[A-Z][a-zA-Z .'-]+,\s*[A-Z]{2}\b`), o código postal de EE. UU. (`\b\d{5}(-\d{4})?\b`), o `Ciudad, País` con país en una lista embebida de 60 países.
- Buscar en `text` y también en `header_footer_text`. `layout.contact_in_header_footer = True` si email o teléfono aparecen solo en `header_footer_text`.

## Criterios de aceptación
1. Los ejemplos de `ParsedDocument` validan; secciones ordenadas, sin solape y cubren `[0, len(text))`.
2. PDF de 2 columnas: el texto de la columna izquierda aparece completo antes que el de la derecha.
3. PDF solo-imagen → `scanned_pdf`; cifrado → `encrypted_pdf`; bytes aleatorios con cabecera `%PDF-` → `corrupt_file`.
4. Un CV típico de 2 páginas se parsea en menos de 1 s.
5. Sin acceso a red ni escritura en disco.

## Casos de prueba
Generar fixtures en `make_fixtures.py` (no usar CVs reales):
- `simple.pdf` (1 columna, Helvetica 11): `column_count == 1`, secciones summary/experience/education/skills, email y teléfono correctos.
- `two_column.pdf`: `column_count == 2`; `text.index("LEFT_MARKER_END") < text.index("RIGHT_MARKER_START")`.
- `table.pdf` y `table.docx`: `table_count >= 1`. `image.docx`: `image_count == 1`.
- `header_contact.docx` (email solo en encabezado): email extraído y `contact_in_header_footer is True`.
- `textbox.docx`: `has_text_boxes is True` y warning.
- `fonts.docx` (Calibri 11 al 80 %, Comic Sans 14 al 20 %): dos entradas con `char_share` ±0.05.
- Texto pegado: `layout is None`; encabezado "PROFESSIONAL EXPERIENCE:" → `experience`; "MY JOURNEY" → `other`.
- Limpieza: `"devel-\nopment"` → `"development"`; `"• Led"` → `"- Led"`.
- Teléfono: `"2019 - 2023"` no es teléfono; `"(555) 010-2030"` sí.
- Propiedad (hypothesis): para cualquier texto ASCII de 200+ caracteres, `parse_resume(text=...)` no lanza y las secciones cubren el texto.
