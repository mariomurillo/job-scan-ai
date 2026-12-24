# Plan 11 (opcional). Hook enchufable para LLM

## Objetivo
Dejar un punto de extensión para que un LLM mejore la extracción de skills del JD, **desactivado por defecto**. El motor debe seguir funcionando igual sin él. Este plan no integra ningún proveedor de pago.

## Prerrequisitos
Planes 04 y 05. No bloquea a ningún otro plan.

## Archivos
```
backend/app/llm/
├── __init__.py        # get_extractor() según settings.llm_provider
├── base.py            # Protocol SkillExtractor, ExtractedSkill
├── none.py            # NullExtractor (por defecto)
├── ollama.py          # proveedor local de ejemplo (HTTP a localhost)
└── merge.py           # merge_llm_skills(job, extracted)
backend/tests/llm/
```

## Interfaz
```python
class ExtractedSkill(BaseModel):
    name: str                                  # tal como aparece en el JD
    category: Literal["hard", "soft"]

class SkillExtractor(Protocol):
    name: str
    def extract(self, job_text: str, timeout_s: float = 8.0) -> list[ExtractedSkill]: ...
```
Configuración (`config.py`, ya previsto en el plan 01): `RESUMATCH_LLM_PROVIDER` = `none` (por defecto) u `ollama`; `RESUMATCH_LLM_URL` (por defecto `http://127.0.0.1:11434`); `RESUMATCH_LLM_MODEL`.

## Punto de integración
En `scan_service._build_report`, después de `analyze_job`:
```python
extractor = get_extractor()
if extractor.name != "none":
    try:
        job = merge_llm_skills(job, extractor.extract(job.text))
    except Exception:
        job.warnings.append("llm_unavailable")     # nunca falla el escaneo
```

## merge_llm_skills
1. Descartar un elemento si `name` no aparece literalmente en `job.text` (sin distinguir mayúsculas). Así se evitan invenciones del modelo.
2. Si el Matcher de la taxonomía ya lo reconoce (mismo canónico), ignorarlo.
3. Si coincide con un skill `other` existente, promoverlo a la categoría indicada conservando spans y conteos.
4. Si es nuevo: crear `JobSkill` con `canonical = name.lower()`, `display = name`, `aliases = [name.lower()]`, `jd_spans` por búsqueda literal con límites de palabra e `importance` con la fórmula del plan 04.
5. Máximo 30 skills añadidos; longitud de `name` de 2 a 40 caracteres.
6. Reordenar según el contrato. Añadir a `score_breakdown` no hace falta; se añade `"llm:<provider>"` a `ScanReport.warnings` para que el reporte indique que no es puramente determinista.

## Proveedor de ejemplo (`ollama.py`)
`POST {url}/api/generate` con `stream: false`, `format: "json"`, y un prompt que pide únicamente `{"skills":[{"name":"...","category":"hard|soft"}]}`. Respuesta inválida, tiempo agotado o conexión rechazada → excepción que el punto de integración convierte en aviso. Solo se permiten URLs con host `127.0.0.1` o `localhost`, salvo que `RESUMATCH_LLM_ALLOW_REMOTE=1`.

## Criterios de aceptación
1. Con `llm_provider="none"`, los reportes son idénticos byte a byte a los de antes de este plan (los casos golden del plan 10 no cambian).
2. Con un extractor falso en los tests, los skills nuevos aparecen en `job.skills` y en las tablas del reporte.
3. Un extractor que lanza o tarda más que el límite no rompe el escaneo y añade `llm_unavailable`.
4. Los tests no hacen ninguna llamada de red (transporte HTTP simulado).

## Casos de prueba
- `merge`: nombre que no está en el JD → descartado.
- `merge`: "dbt" (no está en la taxonomía, sí en el JD 2 veces) → nuevo skill `hard` con `jd_count == 2`.
- `merge`: término ya presente como `other` → cambia de categoría y no se duplica.
- `merge`: 50 elementos válidos → solo 30 añadidos.
- `get_extractor`: valor desconocido en la configuración → `NullExtractor` y aviso en el log.
- `ollama`: respuesta que no es JSON → excepción controlada; URL remota sin el permiso → `ValueError`.
