# Plan 17c. Estimador de páginas del documento A4

## Objetivo
DOCX no tiene paginación real (la decide Word al abrir). Para poder decir "Estimated pages: 3 → 2" hace falta un estimador **determinista, sin dependencias y conservador** (prefiere sobrestimar) calculado desde el mismo `build_layout` que usan los exportadores. Este plan solo crea el estimador y lo valida; 17c2 lo usa para ajustar el documento.

## Prerrequisitos
16e2. Independiente de 17a y 17b (paralelizable).

## Archivos
```
backend/app/rewrite/export/metrics.py   # (nuevo) LayoutSpec, SPECS, text_width(), estimate_pages()
backend/app/rewrite/export/data/helvetica_widths.json  # (nuevo) anchos AFM de Helvetica y Helvetica-Bold, ASCII 32..126
backend/app/rewrite/export/docx.py      # (editar) leer tamaños/márgenes de LayoutSpec
backend/app/rewrite/export/pdf.py       # (editar) ídem
backend/tests/rewrite/test_page_estimate.py  test_page_estimate_vs_pdf.py
```

## `LayoutSpec` (fuente única de la geometría; hoy está duplicada en docx.py y pdf.py)
```python
@dataclass(frozen=True)
class LayoutSpec:
    density: Literal["normal", "compact"]
    margin_mm: float          # normal 20, compact 15
    body_pt: float            # normal 11 (docx) / 10.5 (pdf), compact 10.5 / 10
    name_pt: float = 16
    heading_pt: float = 12
    leading: float = 1.25     # interlineado relativo usado por el estimador
    space_after_pt: float = 2
    heading_before_pt: float = 10   # compact: 6
    bullet_indent_pt: float = 12    # docx List Bullet: usar 18 en el estimador
SPECS: dict[tuple[str, str], LayoutSpec]   # (formato "docx"|"pdf", density)
```
Límites duros (ATS y legibilidad, test que los fija): `body_pt >= 10` (el check `formatting.font_size` aprueba 10 a 12), `margin_mm >= 12.7`, una sola columna, sin tablas, misma fuente. `normal` reproduce **exactamente** los valores actuales: los archivos exportados con densidad normal deben ser byte a byte iguales a los de hoy (test de regresión con `export_helpers.py`).

## Algoritmo (`estimate_pages(blocks, spec, page_size) -> PageEstimate`)
1. Ancho útil = ancho de página − 2·margen; alto útil = alto − 2·margen (A4 210×297 mm, LETTER 215.9×279.4).
2. `text_width(s, bold, pt)`: suma de anchos AFM de Helvetica (tabla JSON, unidades/1000 · pt). Carácter fuera de la tabla = ancho de `M`. Helvetica es más ancha que Calibri, así que para DOCX la estimación es una cota superior.
3. Por bloque: ajuste de línea voraz por palabras (una palabra más larga que la línea ocupa `ceil(w/ancho)` líneas) sobre el ancho útil (menos `bullet_indent_pt` en viñetas; fuente negrita en `name`, `heading`, `title`). Alto = `líneas · pt · leading + space_before + space_after`.
4. Paginación: se acumulan altos; un bloque que no cabe entero pasa a la página siguiente si es `heading` o `title` (y arrastra con él la primera línea siguiente: regla "keep with next"); los párrafos sí se parten por líneas.
5. Resultado:
```python
class PageEstimate(BaseModel):
    pages: int           # >= 1
    fill_last: float     # 0..1, ocupación de la última página
    lines: int
```
Puro, sin reloj ni E/S salvo la carga cacheada del JSON. Coste O(caracteres).

## Validación contra el PDF real
`test_page_estimate_vs_pdf.py` (se salta con `pytest.importorskip("reportlab")`): para cada CV sintético de `synth_resumes.py` y del corpus de `tests/rewrite/corpus`, más textos generados de 200 a 2 500 palabras, exportar PDF con `to_pdf`, contar páginas reales (`/Type /Page` con `pypdf` si ya es dependencia de parseo; si no, regex sobre los bytes) y exigir con `SPECS[("pdf", density)]`:
- `estimate >= real` siempre (conservador);
- `estimate - real <= 1`;
- igualdad exacta en al menos el 90 % de los casos.
Para DOCX no hay oráculo: se documenta que la cifra es una cota superior y la UI lo llama "estimate".

## Criterios de aceptación
1. Los tres umbrales anteriores se cumplen en ambas densidades y en A4 y LETTER.
2. Exportar con `density="normal"` no cambia ni un byte respecto a hoy (DOCX: comparar `document.xml`; PDF: comparar texto y número de páginas).
3. `estimate_pages` de un layout vacío devuelve `pages=1`.
4. Monótono: añadir un bloque nunca reduce `pages`; pasar a `compact` nunca lo aumenta (tests de propiedad).
5. Sin red, sin `reportlab` instalado el estimador funciona igual.

## Casos de prueba
Línea exacta al ancho; palabra sin espacios de 300 caracteres; 60 viñetas de una línea (frontera de página); encabezado al final de página (pasa a la siguiente); caracteres no ASCII; LETTER frente a A4; `compact` frente a `normal` en un CV de 2,1 páginas.
