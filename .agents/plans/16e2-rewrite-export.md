# Plan 16e2. Exportación del CV generado (DOCX, texto, Markdown, PDF opcional)

## Objetivo
Convertir un `ResumeDraft` revisado en un archivo con una plantilla **amigable con ATS** que pasa nuestros propios checks de formato (plan 06).

## Prerrequisitos
16b2 (`render.py`), 16e (endpoint y tabla). Puede desarrollarse en paralelo con 16e contra un `ResumeDraft` de fixture.

## Dependencias (decisión)
| Formato | Biblioteca | Estado en `backend/pyproject.toml` | Decisión |
|---|---|---|---|
| DOCX | `python-docx` | ya es dependencia de ejecución | formato principal |
| TXT, Markdown | ninguna | | incluidos |
| PDF | `reportlab` | hoy solo en el extra `dev` | incluido como extra opcional (decisión del usuario): nuevo extra `pdf = ["reportlab"]`; importación perezosa. Si no está instalada → `501 pdf_export_unavailable`. El `Dockerfile` del backend instala `.[pdf]` |

Justificación: DOCX es el formato que mejor leen los ATS y no añade dependencias. `reportlab` es BSD, Python puro, sin red, y ya se usa para generar fixtures; se deja como extra para no ampliar la instalación mínima. No se usa PyMuPDF (AGPL), ni LibreOffice, ni conversión DOCX→PDF.

## Archivos
```
backend/app/rewrite/export/__init__.py   # export_draft(draft, model, fmt) -> ExportFile
backend/app/rewrite/export/layout.py     # ExportDoc: estructura neutra común a los formatos
backend/app/rewrite/export/docx.py  text.py  markdown.py  pdf.py
backend/pyproject.toml                   # (editar) extra `pdf`
backend/Dockerfile                       # (editar) instalar el extra
backend/tests/rewrite/test_export.py  test_export_roundtrip.py
```
```python
class ExportFile(BaseModel):
    filename: str; media_type: str; data: bytes
def export_draft(draft: ResumeDraft, model: ResumeModel, fmt: Literal["docx","pdf","txt","md"],
                 base_name: str) -> ExportFile: ...
```

## Plantilla (única)
- Una columna, márgenes de 2 cm, tamaño **A4** por defecto (`DEFAULT_PAGE_SIZE = "A4"` en `rewrite/config.py`; `RewriteOptions.page_size` admite `LETTER`). DOCX: `section.page_width/height` de 210 × 297 mm; PDF: `reportlab.lib.pagesizes.A4`.
- **Orden**: secciones y entradas en el orden del `ResumeDraft`, que es el del CV; la exportación no reordena nada.
- Idioma: inglés (encabezados normalizados de 16b2, meses `Jan`...`Dec`).
- Fuente: Calibri 11 pt en DOCX (cuerpo), Helvetica 10.5 pt en PDF (fuente base de PDF, sin incrustar archivos). Nombre a 16 pt, encabezados de sección a 12 pt en negrita. El implementador comprueba contra `checks/formatting.py::fonts` y `font_size` que la fuente y los tamaños elegidos dan `pass`, y ajusta la plantilla (no los checks) si no.
- **Prohibido en la salida**: tablas, cuadros de texto, imágenes, columnas, tabuladores para alinear fechas, texto en encabezado o pie de página, colores distintos de negro, texto oculto o blanco, hipervínculos con texto distinto de la URL.
- Estructura: nombre; línea de contacto (correo | teléfono | ubicación | URLs, **en el cuerpo**, no en el encabezado del documento); titular si existe; secciones con los encabezados normalizados de 16b2; cada entrada como `Título` (negrita) / `Empresa, Ubicación` / `Fechas` en líneas separadas; viñetas como párrafos con estilo de lista nativo (`List Bullet`) en DOCX y `- ` en TXT/MD.
- Fechas en formato `Mon YYYY - Mon YYYY` (uno de `GOOD_FORMATS` de `checks/dates.py`).
- Propiedades del documento: `author` y `title` vacíos (python-docx escribe valores por defecto; se limpian); sin comentarios ni revisiones. El PDF no lleva metadatos de autor.

## Reglas
1. Solo se exportan ítems `accepted`. `export_draft` vuelve a ejecutar `verify_draft` y falla (`422 rewrite_failed_verification`) ante cualquier violación: es la última barrera.
2. La exportación exige revisión completa: con cambios `pending` → `409 review_incomplete` (la UI no ofrece el botón hasta entonces).
3. Las etiquetas de la UI ("AI wording", "Implied", "Added by you") **no** aparecen en el archivo. Las implicaciones aceptadas se exportan en su forma verificada (`Spring Boot (Java)`); los datos del usuario, como texto normal.
4. Nombre de archivo: `<nombre base saneado>-tailored.<ext>`; se sanea a `[A-Za-z0-9._-]`, máximo 80 caracteres; cabecera `Content-Disposition: attachment`. No se guarda el archivo en disco salvo en `apply` (que pasa por `resume_service`).
5. Tamaño máximo de salida 2 MB; más de 4 páginas en PDF/DOCX añade la cabecera `X-ResuMatch-Warning: long_document` (el check `formatting.page_count` avisará en el re-escaneo).

## Endpoint
`POST /api/v1/rewrites/{rid}/export` con `{"format":"docx"|"pdf"|"txt"|"md"}` → `200` con el archivo. Tipos: `application/vnd.openxmlformats-officedocument.wordprocessingml.document`, `application/pdf`, `text/plain; charset=utf-8`, `text/markdown; charset=utf-8`. `POST` (no `GET`) para que pase por la comprobación de origen y el límite de frecuencia de 16e.

## Criterios de aceptación
1. **Ida y vuelta**: para cada CV golden, `parse_resume(export_docx)` y `parse_resume(export_pdf)` dan `column_count == 1`, `table_count == 0`, `image_count == 0`, `has_text_boxes == false`, `contact_in_header_footer == false`, y las mismas secciones (`kind` y orden) que el borrador.
2. `run_checks` sobre el archivo exportado: todos los checks del grupo `formatting` en `pass` (salvo `page_count` si el contenido es largo) y `searchability.section_headings`, `date_formatting`, `contact_*` en `pass` cuando el dato existe en el CV de origen.
3. El texto extraído del DOCX exportado, normalizado en espacios, es igual a `render_text(draft)`: la exportación no añade ni quita palabras.
4. Extremo a extremo de "nada inventado": los skills canónicos, números, fechas y nombres propios del archivo exportado ⊆ los del CV de origen ∪ `target` de implicaciones aceptadas ∪ contenido de `user_facts` aceptados.
7. DOCX y PDF exportados miden A4 por defecto y carta con `page_size="LETTER"` (se lee el tamaño de página del archivo).
5. Sin `reportlab` instalado (test con el import parcheado): `pdf` → 501, los demás formatos funcionan.
6. El DOCX no contiene `w:tbl`, `w:txbxContent`, `w:drawing`, `w:vanish` ni `w:color` distinto de `000000`/`auto` (test que inspecciona el XML).

## Casos de prueba
CV sin resumen ni skills; entrada sin empresa detectada (se exporta la línea original); caracteres no latinos (el PDF con Helvetica no los soporta: si el texto contiene caracteres fuera de Latin-1 se devuelve `422 pdf_charset_unsupported` y se sugiere DOCX); nombre de archivo con `../` y espacios.
