# Plan 18a. Datos del usuario: esquema nuevo, carga de datos antiguos y huella de entrada

Origen: `18-confirm-missing-skills.md` (intención) + revisión. Decisiones: README, "Decisiones del plan 18". Si este plan y el 18 original se contradicen, manda este.

## Objetivo
Cambiar el contrato de `UserFact` (varias experiencias por skill, `display` para mostrar, huella de cada experiencia) sin romper borradores guardados ni cambiar todavía ninguna regla de validación. Al terminar, `make ci` pasa y el comportamiento visible es el de 16c2.

## Depende de
16c2, 16e, 17a2 (implementados). Ninguno del 18. Bloquea a 18b a 18f.

## Archivos
```
backend/app/schemas/rewrite.py          # (editar) UserFactIn, UserFact, validador de datos antiguos
backend/app/rewrite/entry_fp.py         # (nuevo) entry_fingerprint, entry_label
backend/app/rewrite/user_facts.py       # (editar, mínimo) leer entry_ids; rellenar display y entry_fps
backend/app/rewrite/user_items.py       # (editar, mínimo) _insert_at usa entry_ids[0]
backend/app/rewrite/checker.py          # (editar, mínimo) _user_fact_rules usa entry_ids
backend/tests/rewrite/uf_helpers.py, backend/tests/api/fact_api_helpers.py   # (editar)
backend/tests/rewrite/test_user_fact_legacy.py, test_entry_fp.py            # (nuevos)
backend/tests/...                       # (editar) ver "Migración de tests"
.agents/specs/01-contracts.md           # (editar) si describe UserFact
```
NO se toca `DraftItem.entry_id` (`schemas/rewrite.py:185`), ni `SourceSpan.entry_id`, ni la BD (sigue `rewrites.user_facts_json`, sin DDL).

## Contrato
```python
class UserFactIn(BaseModel):               # extra="forbid"
    canonical: str
    target: Literal["skills", "bullet"]
    entry_ids: list[str] = Field(default_factory=list)
    statement: str | None = None
    attested: bool

class UserFact(UserFactIn):
    id: str
    created_at: str
    has_number: bool = False
    display: str = ""                      # SOLO para mostrar; el verificador no lo cree (18c)
    entry_fps: list[str] = Field(default_factory=list)   # paralela a entry_ids
    needs_entry: bool = False              # dato antiguo `skills` sin experiencia
```
- `entry_id` desaparece de `UserFactIn`: un `POST` que lo envíe recibe `422 validation_error` (por `extra="forbid"`). Es un cambio incompatible deliberado; el único cliente es el frontend (18e).
- No se persisten `aliases` (cambio frente al 18 original): se recalculan del `job` (cierra R2).
- El conteo (1 a 3, 1 si `bullet`) NO se valida en el esquema sino en `validate_fact` (18b), para devolver códigos propios.

## Carga de datos antiguos
`@model_validator(mode="before")` en `UserFact` (no en `UserFactIn`), solo si la entrada es `dict`:
1. Si trae la clave `entry_id`: se quita; si no trae `entry_ids`, `entry_ids = [entry_id]` si no es `None`/vacío, si no `[]`.
2. Si `entry_ids` queda vacío y `target == "skills"`: `needs_entry = True`.
3. `display` y `entry_fps` ausentes quedan en `""` y `[]` (se rellenan al reconstruir, 18c).
4. Claves desconocidas restantes: error (se mantiene `extra="forbid"`).
`store.load` (`rewrite_store.py:81`) no cambia. Un borrador `applied` antiguo carga igual y nunca se reescribe.
Casos antiguos que SIGUEN siendo válidos al cargar (no se borran): mismo skill dos veces (lista + viñeta); soft skill con `target="skills"`; canónico que ya no está en la taxonomía (ver `display` abajo). Solo se descartan al copiar o regenerar según 18c.

## Huella de entrada (`entry_fp.py`, puro)
```python
def entry_fingerprint(model: ResumeModel, entry_id: str) -> str | None
def entry_label(model: ResumeModel, entry_id: str) -> str | None      # lo usa 18d
```
`entry_fingerprint`: `None` si `entry_id` no está en `model.experience`. Si no: `sha256` de `"\x1f".join(partes)` y los primeros 16 hex, con `partes = [squash(span.text).casefold() for dates, title, company, *other]` (en ese orden, saltando los `None`). Si la entrada no tiene ningún campo de cabecera, `partes = [texto de la primera viñeta]`; sin viñetas, `None`. No depende del `id` posicional ni de las viñetas (salvo ese caso).

## Cambios mínimos de código
- `validate_fact`: `inp.entry_id` → `inp.entry_ids[0] if inp.entry_ids else None` (reglas 16c2 intactas: `skills` con experiencia sigue siendo `validation_error` hasta 18b). Al construir el `UserFact`: `display = load_taxonomy().skills[c].display`, `entry_fps = [entry_fingerprint(model, e) for e in entry_ids]`.
- `fact_text`: usa `fact.display` si no está vacío; si está vacío, taxonomía; si tampoco, `fact.canonical` (nunca `KeyError`).
- `_insert_at` y `_user_fact_rules`: `fact.entry_ids[0]` para `bullet`; para `skills` el `DraftItem.entry_id` sigue siendo `None`.

## Migración de tests (mecánica, sin cambiar aserciones)
`grep -rn '"entry_id"\|entry_id=' backend/tests` y cambiar SOLO los usos sobre facts:
- `uf_helpers.fin`, `fact_api_helpers.bullet`: `"entry_ids": [EID]`; `skills()` sin clave.
- `fin(target="skills", entry_id=None, ...)` → `entry_ids=[]` en `test_user_facts.py`, `test_user_facts_engine.py`, `test_user_facts_properties.py`; `{"entry_id": "e999"}` → `{"entry_ids": ["e999"]}`; `test_user_facts.py:109` `entry_ids=[f"x{n}"]`.
- `test_no_invention_facts.py:28`, `test_rewrite_leak_corpus.py:119`, `test_rewrite_api_fuzz.py:83`: cuerpo con `entry_ids`.
- NO tocar `item.entry_id`, `i["entry_id"]`, `sp.entry_id` (`draft_helpers.py:60`, `test_rewrites_lifecycle.py:51`, `test_order_preserved.py:76`).

## Tests nuevos
- Carga de JSON 16c2 sintético: bullet con `entry_id`, skills con `entry_id: null`, sin la clave, con ambas claves, con clave extra (error), lista vacía, borrador `applied`.
- Ida y vuelta: `UserFact.model_validate(f.model_dump()) == f`.
- `POST` con `entry_id` → `422 validation_error`.
- Huella: estable si cambia el `id` (`e2` → `e3`) o una viñeta; cambia si cambia empresa, cargo o fechas; `None` para id inexistente; entrada sin cabecera.
- `fact_text` con canónico fuera de la taxonomía no lanza.

## Criterios de aceptación
1. `make ci` pasa; `test_engine_golden.py` sin cambios (sin facts el borrador es idéntico).
2. Un `user_facts_json` escrito por 16c2 se abre, se lista por `GET /facts` con `entry_ids` y se puede borrar.
3. `grep -rn "entry_id" backend/app/rewrite/user_*.py backend/app/services/rewrite_facts.py` solo muestra usos de `DraftItem`.

## Privacidad, versión
La huella es un hash truncado; aun así no se escribe en logs. `ENGINE_VERSION` y goldens del escaneo: sin cambio (solo cambia el generador).

## Fuera de alcance
Reglas nuevas (18b), revalidación (18c), API de salida (18d), UI (18e).
