# Plan 18d. API: `allowed_targets`, `required`, `entry_options` y salida de datos

## Objetivo
Exponer por la API lo que la pantalla necesita, sin que el frontend deduzca nada: qué gaps se pueden confirmar y cómo, y qué experiencias se pueden elegir. `fact_eligible` se conserva.

## Depende de
18a a 18c2. En paralelo con 18e (que usa mocks con estas formas).

## Archivos
```
backend/app/rewrite_api_schemas.py        # (editar) GapOut, EntryOption, UserFactOut, RewriteOut, FactsOut
backend/app/services/rewrite_store.py     # (editar) to_out(ld, preview, job), entry_options
backend/app/services/rewrite_service.py   # (editar) view() pasa job a to_out (ya lo tiene, línea 305-308)
backend/app/rewrite/entry_fp.py           # (editar) cuerpo definitivo de entry_label
backend/app/services/rewrite_facts.py     # (editar) list_facts devuelve UserFactOut; logs
backend/tests/api/test_rewrite_facts_api.py, test_rewrite_facts_limit.py   # (editar)
backend/tests/api/test_rewrite_gaps_out.py, test_entry_options.py          # (nuevos)
backend/tests/integration/test_rewrite_api_fuzz.py                         # (editar)
.agents/specs/01-contracts.md             # (editar) si lista RewriteOut
```
`api/rewrites.py`: sin rutas nuevas ni cambios de firma (`POST /facts` ya recibe `UserFactIn`).

## Esquemas
```python
class GapOut(Gap):
    fact_eligible: bool = False                 # SE CONSERVA: == len(allowed_targets) > 0
    allowed_targets: list[Literal["skills", "bullet"]] = []
    required: bool = False                      # JobSkill.in_required_section; False si no hay JobSkill

class EntryOption(BaseModel):
    id: str
    label: str

class UserFactOut(BaseModel):                   # lo que ve el cliente; sin entry_fps
    id: str; canonical: str; display: str; target: Literal["skills", "bullet"]
    entry_ids: list[str]; statement: str | None; attested: bool
    has_number: bool; needs_entry: bool; created_at: str

class RewriteOut:  user_facts: list[UserFactOut];  entry_options: list[EntryOption] = []
class FactsOut:    items: list[UserFactOut]
```
`display` de `UserFactOut`: `fact.display`, o `fact.canonical` si está vacío (dato 16c2 aún no reconstruido). `entry_fps` nunca sale por la API.

## `to_out`
- Firma `to_out(ld, preview, job)`. `list_facts` y `set_limit` no llaman a `to_out` directamente con `job` propio: `set_limit` ya pasa por `svc.get` → `view`. No se añade ninguna carga extra del escaneo.
- Por cada gap: `allowed_targets(g.canonical, job, ld.draft, ld.model, confirmed)` (18b). Se pasa `ld.draft` (con datos): es equivalente al borrador base porque los confirmados se excluyen por la regla 3 y un ítem `skill` del usuario solo existe si había sección de skills.
- Se elimina el cálculo `eligible` con `load_taxonomy()` (`rewrite_store.py:110-112,123`).
- Orden de `gaps`: el del borrador (sin cambio). La agrupación es cosa de la UI.
- Borrador `applied`: mismos campos (la UI los muestra en solo lectura).

## `entry_options` y `entry_label`
Una opción por entrada de `ld.model.experience`, en el orden del CV (`id` = `e1`...). Solo experiencia: nunca educación ni proyectos.
`entry_label(model, entry_id)`:
1. `dates`, `title`, `company` = texto `squash` de sus tramos (pueden faltar).
2. Con cargo o empresa: `"{dates} · {title}, {company}"` omitiendo lo que falte y sus separadores (`"{title}, {company}"` sin fechas).
3. Sin cargo ni empresa: `'{dates} · "{extracto}"'`, donde `extracto` = primeros 60 caracteres de la primera viñeta (o del primer tramo `other`), cortando en el último espacio antes del límite, sin partir pares sustitutos (trabajar con `str` de Python ya lo garantiza; no cortar en medio de un grafema combinado: retroceder si el carácter siguiente es `Mn`), y añadiendo `…` si se cortó.
4. Sin nada utilizable: `"Entry {n}"` (n = posición 1-based).
Etiquetas iguales en dos entradas: añadir ` (2)`, ` (3)` a las repetidas.
La etiqueta es texto del CV: nunca se escribe en logs.

## Errores (resumen para el frontend; definidos en 18b2)
`fact_not_attested`, `fact_duplicate` (409), `fact_unknown_skill`, `fact_no_skills_section`, `fact_target_not_allowed`, `fact_entry_required`, `fact_entry_count`, `entry_not_found` (404), `validation_error`, `fact_without_keyword`, `fact_not_allowed`, `fact_extra_skill`, `fact_new_entity`, `fact_format`, `fact_language`, `fact_limit`, `fact_rejected`; más `rewrite_locked`/`rewrite_outdated` (409). `field` ahora puede valer `entry_ids` y `target`.

## Logs (decisión cerrada: `canonical` se mantiene)
`rewrite_id`, `fact_id`, `canonical`, `target`, `entries=<número>` y código de error. Nunca `statement`, `entry_ids`, etiquetas ni `display`. Nota: el `canonical` de un skill de IA es texto del JD en minúsculas, no del CV.

## Tests
- `test_rewrite_gaps_out.py`: escaneo sintético con skills de IA inyectados (guardar `llm_record` con el proveedor falso de tests o parcheando `src.load_job`): cada gap trae `allowed_targets` según 18b, `fact_eligible == bool(allowed_targets)`, `required` correcto; los `other` con `[]`; tras confirmar uno desaparece de `gaps` y aparece en `user_facts` con `display`.
- Compatibilidad: los tests actuales de `fact_eligible` siguen pasando sin tocar la aserción.
- `test_entry_options.py`: etiqueta completa; sin empresa; sin cargo ni empresa (extracto de 60 con corte por palabra y `…`); viñeta de 300 caracteres sin espacios; emoji y acentos combinados en el corte; duplicadas; CV sin experiencia → `[]`.
- `GET /facts` y `RewriteOut.user_facts` no contienen la clave `entry_fps`.
- Borrador 16c2 antiguo (JSON sintético insertado en la fila) → `GET /rewrites/{rid}` 200 con `needs_entry=true`.
- Fuzz (`test_rewrite_api_fuzz.py`): cuerpos aleatorios con `entry_ids` de cualquier tipo/longitud, `target` inválido, `canonical` de 10 kB, unicode raro, `entry_id` antiguo: siempre 4xx con sobre de error, **nunca 500**.
- Caplog: tras alta, baja y error, ningún registro contiene el `statement` ni una etiqueta.

## Criterios de aceptación
1. Fixture sintético de 18b: 9 de 12 gaps con `fact_eligible=true`; los 2 soft con `["bullet"]`.
2. `entry_options` tiene tantas opciones como entradas de experiencia y ninguna etiqueta vacía.
3. `make ci` pasa.

## Versión
`ENGINE_VERSION` y goldens: sin cambio (campos nuevos con valor por defecto).

## Fuera de alcance
UI (18e); e2e y docs (18f).
