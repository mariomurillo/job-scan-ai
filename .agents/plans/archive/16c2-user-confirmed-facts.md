# Plan 16c2. Datos confirmados por el usuario

## Objetivo
Permitir que el usuario declare, mediante un **formulario estructurado**, experiencia real que su CV no menciona y que el JD pide. Es la única vía por la que entra en el CV generado texto que no sale del CV adjunto, y por eso va siempre separada, etiquetada, validada y atribuida al usuario. No es edición libre del texto generado: el usuario no puede tocar ninguna frase del motor.

## Prerrequisitos
16b2, 16c y 16e (router y tablas). La interfaz está en 16f; las pruebas transversales en 16g.

## Archivos
```
backend/app/schemas/rewrite.py           # (editar) UserFact, UserFactIn
backend/app/rewrite/user_facts.py        # validate_fact(), facts_to_items()
backend/app/rewrite/checker.py           # (editar) reglas de `user_fact`
backend/app/api/rewrites.py              # (editar) rutas /facts
backend/app/services/rewrite_service.py  # (editar) add_fact, delete_fact, regenerar
backend/app/db/models.py                 # (editar) RewriteUserFact
backend/tests/rewrite/test_user_facts.py  backend/tests/api/test_rewrite_facts_api.py
```

## Modelo
```python
class UserFactIn(BaseModel):          # extra="forbid"
    canonical: str                    # skill de un gap del borrador
    target: Literal["skills", "bullet"]
    entry_id: str | None = None       # obligatorio si target == "bullet"
    statement: str | None = None      # obligatorio si target == "bullet": 20 a 240 caracteres
    attested: bool                    # debe ser true
class UserFact(UserFactIn):
    id: str                           # "u1"
    created_at: str                   # ISO 8601
    has_number: bool
```

## Validación (`validate_fact`), en este orden
| Regla | Error (422 salvo indicación) |
|---|---|
| `attested` es `true` | `fact_not_attested` |
| `canonical` está en `draft.gaps` o en `draft.implied` (el usuario puede confirmar de forma directa un skill implicado) | `fact_unknown_skill` |
| `target == "bullet"`: `entry_id` existe en `ResumeModel.experience` | `404 entry_not_found` |
| `statement` contiene el canónico o un alias con coincidencia `exact` | `fact_without_keyword` |
| `statement` sin fechas ni años (`find_dates`), grados (`degrees.json`), correos, URLs ni teléfonos | `fact_not_allowed`: "Dates, degrees and contact details can only come from your resume." |
| `statement` no nombra otros skills de la taxonomía ausentes del CV, salvo `canonical` | `fact_extra_skill` (se indica cuál; el usuario crea otro dato para ese skill) |
| `statement` sin nombres propios ausentes del CV, salvo alias del skill | `fact_new_entity` |
| una sola frase, sin saltos de línea, sin caracteres de control ni de ancho cero, ≤ 12 comas | `fact_format` |
| pasa `is_english` reducido (`non_latin_ratio ≤ 0.2`) | `fact_language` |
| ≤ 10 datos por borrador; un dato por (`canonical`, `target`, `entry_id`) | `fact_limit`, `409 fact_duplicate` |
Los números se permiten (son del usuario): `has_number = true` y la UI los marca.

## API (prefijo `/api/v1`, mismas protecciones que 16e)
| Método y ruta | Entrada | Respuesta |
|---|---|---|
| `GET /rewrites/{rid}/facts` | | `200 {"items":[UserFact]}` |
| `POST /rewrites/{rid}/facts` | `UserFactIn` | `201 RewriteOut` (borrador regenerado) |
| `DELETE /rewrites/{rid}/facts/{fid}` | | `200 RewriteOut` |
No hay `PATCH`: para corregir un dato se borra y se crea otro. Borrador `applied` → `409 rewrite_locked`. `RewriteCreate.copy_facts_from: str | None` copia los datos de otro borrador **del mismo CV** revalidándolos uno a uno (los que ya no validan se omiten y se listan en `warnings` como `fact_dropped`).

Al añadir o quitar un dato se regenera el borrador con `generate_draft(..., user_facts=...)` **conservando las decisiones** de los `Change` cuyo `id` no cambia (los ids de cambios se derivan de `op` + tramos de origen, así que son estables).

## Cómo entra en el borrador (`facts_to_items`)
- `target == "skills"`: un `DraftItem(role="skill", op="user_fact", origin="user", text=<display del skill>)` al final de la lista de skills.
- `target == "bullet"`: un `DraftItem(role="bullet", op="user_fact", origin="user", text=statement, entry_id=...)` como **última** viñeta de esa entrada. No crea entradas ni altera su orden.
- Nace `decision="accepted"`; el `Change` asociado es rechazable (rechazarlo equivale a borrarlo).

## Reglas del verificador para `user_fact`
1. `text` es exactamente `statement` (o el `display` del skill); el `UserFact` existe y pertenece al borrador (`user_fact_mismatch`).
2. El motor no lo reordena, no lo condensa, no lo combina con otras viñetas y no lo usa en `compose_summary`, `surface`, `rephrase` ni titular (`user_fact_reused`).
3. **No es ancla de implicaciones**: un dato del usuario sobre `spring boot` no hace aparecer `java` (`implication_unanchored`). Si quiere `java`, lo confirma aparte.
4. Las reglas de relleno de 16b2 se aplican igual.
5. Nunca se envía a un proveedor LLM y el LLM no lo reescribe (16d lo excluye del payload).

## Persistencia
```
rewrite_user_facts
  id TEXT PK, rewrite_id TEXT NOT NULL FK rewrites(id) ON DELETE CASCADE
  canonical TEXT, target TEXT, entry_id TEXT NULL, statement TEXT NULL
  has_number INTEGER, attested_at TEXT, created_at TEXT
```
El texto es PII potencial: no se registra en logs (solo `rewrite_id`, `fact_id`, `canonical` y código de error).

## Puntuación y transparencia
`ScoreEstimate` gana `after_resume_only: int` (sin datos del usuario) junto a `after_accepted` (con ellos). La UI muestra "From your resume only: 52" e "Including what you added: 61". En la exportación los datos del usuario van sin etiqueta (es su CV), pero la pantalla previa a exportar lista "You added N statements that are not in your original resume" con cada uno (16f).

## Criterios de aceptación
1. Cada fila de la tabla de validación tiene un test con su código; un dato rechazado no cambia el borrador ni la tabla.
2. Con cero datos, el borrador es byte a byte idéntico al de `generate_draft` sin `user_facts`.
3. Añadir un dato conserva las decisiones previas; borrarlo devuelve `after_accepted` al valor anterior.
4. Un `user_fact` nunca aparece dentro de un ítem con `origin != "user"` (propiedad Hypothesis sobre borradores generados).
5. Test de fuga: ningún `statement` aparece en cuerpos enviados al proveedor falso ni en logs.
6. Dato sobre `spring boot` con `java` en el JD: `java` sigue en `gaps`.

## Casos de prueba
Dato válido en skills; viñeta en entrada inexistente; undécimo dato; alias en lugar del canónico (aceptado); frase con `2021`; frase con `MBA`; frase con un segundo skill ausente; duplicado; borrador aplicado; `copy_facts_from` de otro CV (`422 fact_source_mismatch`).
