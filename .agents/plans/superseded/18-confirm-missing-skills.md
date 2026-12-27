# Plan 18. Confirmar skills faltantes indicando la experiencia

Estado: propuesta. Amplía `16c2-user-confirmed-facts.md`; donde se contradigan, manda este plan.

## Problema

El reporte lista skills faltantes que el generador no agrega porque el CV no los demuestra. Eso es correcto, pero el usuario casi nunca puede confirmar que sí los tiene.

El flujo "I have this" ya existe (`GapsPanel`, `UserFactForm`, `POST /rewrites/{rid}/facts`), con tres límites:

1. **Solo admite skills de la taxonomía.** `to_out()` calcula `fact_eligible` con `load_taxonomy().skills` y `validate_fact()` exige lo mismo. Los skills que extrae la IA (`merge_llm_skills`) quedan fuera por diseño. En el scan `84852eb9` solo 3 de 30 gaps son confirmables (Data Pipelines, Logistics, SAP); JPA/Hibernate, query optimization, schema design o Claude Code no lo son.
2. **No siempre pide la experiencia.** Con `target="skills"` se agrega el skill sin decir dónde se usó.
3. **Faltan experiencias en el selector.** Solo salen las entradas de `ResumeModel.experience`. En ese mismo CV, Appgate (empleo actual) y TravelX quedaron en "Additional Information", así que no se pueden elegir. Otras entradas solo muestran fechas.

## Objetivo

En la revisión del CV mejorado, una sección lista los skills faltantes y permite agregar cada uno indicando en qué experiencia se usó. Nada entra al CV sin confirmación explícita.

## Fuera de alcance

- Que la IA redacte, sugiera o ubique estos datos.
- Crear empleos, fechas, cargos o empresas nuevas.
- Cambiar la fórmula del score, `ENGINE_VERSION` o los goldens del scan.
- Corregir el parser que manda Appgate a "Additional Information" (plan aparte; aquí se avisa, ver "Selector").

## Experiencia de usuario

Sección **"Missing skills you may have"**, que reemplaza a `GapsPanel`:

```
Missing skills you may have                         2 of 10 added
Only add skills you have really used.

Hard skills (21)
  JPA/Hibernate          Required      [ I have used this ]
  Query optimization     Required      [ I have used this ]
Soft skills (6)
  Knowledge sharing                    [ I have used this ]
Other keywords from the posting (3)    (informativos, sin botón)
```

Al pulsar el botón se abre el formulario:

```
Add "JPA/Hibernate"

Where did you use it? *            (una o más, máximo 3)
  [x] MAR 2015 - JUL 2018 · "Technologies: Amazon Web Services..."
  [ ] AUG 2020 - APR 2022 · Senior Engineer, Commure

How should it appear? *
  (o) In the skills list
  ( ) As a new bullet in that experience

What did you do with it? *         (solo para bullet, 20 a 240 caracteres)
  [ Mapped payment entities with JPA/Hibernate in the gateway. ]

[ ] I confirm this is true and I can explain it in an interview. *

                                   [ Cancel ]  [ Add to my CV ]
```

Reglas:

- La experiencia es **obligatoria en ambos casos**. Con "bullet" se elige exactamente una.
- Un soft skill solo admite "bullet": necesita un ejemplo real.
- Con "skills list", la experiencia queda como evidencia visible en la revisión, pero no se imprime en el CV.
- Al guardar, el skill pasa a "Added by you", con su experiencia y un botón para quitarlo, y se actualiza el score estimado.
- Un error del servidor se muestra junto a su campo sin perder lo escrito.
- Con el borrador en `applied`, la sección es de solo lectura.

### Selector de experiencias

- Etiqueta: `fechas · cargo, empresa`. Si faltan cargo y empresa: `fechas · "<primeros 60 caracteres de la primera viñeta>"`.
- Aviso fijo: "Don't see a job? It was not recognized as an experience entry. Add it under Experience in your original resume and scan again."
- Sin entradas reconocidas: se muestra ese aviso y se deshabilitan los botones.

## Contratos

### Qué gaps son confirmables

`fact_eligible = true` si se cumple todo:

1. `category` es `hard` o `soft`. Los `other` son raíces sueltas ("build", "qualiti"), no skills.
2. El canónico corresponde a un `JobSkill` del JD analizado, incluidos los de la IA.
3. No está excluido ni confirmado ya.

La regla vive en una sola función, `is_confirmable(gap, job, confirmed)`, usada por `to_out()` y por `validate_fact()`.

### Modelo (`schemas/rewrite.py`)

```python
class UserFactIn(BaseModel):          # extra="forbid"
    canonical: str
    target: Literal["skills", "bullet"]
    entry_ids: list[str]              # 1 a 3; exactamente 1 si target == "bullet"
    statement: str | None = None      # solo si target == "bullet"
    attested: bool

class UserFact(UserFactIn):
    id: str
    created_at: str
    has_number: bool = False
    display: str                      # lo fija el servidor desde el JobSkill
    aliases: list[str]                # lo fija el servidor desde el JobSkill
    needs_entry: bool = False         # dato antiguo sin experiencia
```

`display` y `aliases` nunca se aceptan del cliente. Se persisten para que `fact_text()` y el verificador no dependan de la taxonomía.

`GapOut` agrega `required: bool` (`JobSkill.in_required_section`) y `allowed_targets: list["skills" | "bullet"]`.

`RewriteOut` agrega `entry_options: list[{id, label}]`, calculado en el backend. Sustituye a `entriesFromItems()`.

### Compatibilidad

Los datos viven en `rewrites.user_facts_json`, así que no hay migración de tabla. Al cargar un dato antiguo:

- `entry_id` pasa a `entry_ids = [entry_id]`.
- `display` y `aliases` se completan desde la taxonomía.
- Un dato `skills` sin experiencia sigue siendo válido, con `entry_ids = []` y `needs_entry = true`; la UI sugiere quitarlo y volver a crearlo.
- `copy_facts_from` omite los datos con `needs_entry` y avisa con `fact_dropped`.

### API

Se mantienen las rutas de `/rewrites/{rid}/facts`. Cambia el cuerpo del `POST`:

```json
{
  "canonical": "jpa/hibernate",
  "target": "bullet",
  "entry_ids": ["e6"],
  "statement": "Mapped payment entities with JPA/Hibernate in the gateway.",
  "attested": true
}
```

## Validación

Se conservan las reglas de 16c2, con estos cambios:

| Regla | Código |
|---|---|
| El skill es confirmable según `is_confirmable` | `422 fact_unknown_skill` |
| Hay al menos una experiencia | `422 fact_entry_required` (nuevo) |
| Más de 3, repetidas, o más de una con `bullet` | `422 fact_entry_count` (nuevo) |
| Cada `entry_id` existe en `model.experience` | `404 entry_not_found` |
| `target` está en `allowed_targets` | `422 fact_target_not_allowed` (nuevo) |
| La frase menciona el `display` o un alias, por palabra completa y sin distinguir mayúsculas | `422 fact_without_keyword` |
| La frase no menciona **otro** skill ausente, sea de la taxonomía o del JD | `422 fact_extra_skill` |
| Los nombres propios vienen del CV o del propio skill | `422 fact_new_entity` |
| Un dato por skill | `409 fact_duplicate` |

Casos a cuidar:

- **Solapamientos.** Si un skill contiene a otro ("query optimization" y "optimization"), gana la coincidencia más larga y la contenida no cuenta como skill extra.
- **Skills con signos** ("JPA/Hibernate", "code-quality practices"): usar los límites `(?<!\w)` y `(?!\w)` de `merge._spans`, no separar por tokens.
- **Skills compuestos.** Confirmar "JPA/Hibernate" no confirma JPA ni Hibernate por separado.

## Generación y verificación

- `add_user_facts()` mantiene el comportamiento actual: el skill va al final de la lista de skills, o la viñeta al final de la experiencia elegida.
- Si el CV no tiene sección de skills, hoy el dato se omite en silencio. Debe responder `422 fact_no_skills_section` y sugerir la opción "bullet".
- `_user_fact_rules()` compara contra `fact.display` o `statement`, y contra `entry_ids[0]` para viñetas.
- El `DraftItem` de un dato `skills` conserva `entry_id = None`; la evidencia vive en el `UserFact`.
- Un dato confirmado no sirve de ancla para implicar otros skills.
- `statement` y `entry_ids` nunca se envían al LLM ni se escriben en logs. En logs: `rewrite_id`, `fact_id`, `target` y código de error.
- El límite sigue en 10 por defecto y 50 como máximo.

## Score

- El score se recalcula con las funciones actuales; no hay bonificación por confirmar.
- La UI muestra por separado `after_resume_only` y `after_accepted`.
- Al aplicar, el nuevo scan reutiliza los skills guardados del scan original para que ambos scores sean comparables.
- Una viñeta agrega palabras: `length` y `pages` se recalculan y se avisa si empeoran.

## Archivos

```
backend/app/schemas/rewrite.py             UserFactIn, UserFact, carga de datos antiguos
backend/app/rewrite/user_facts.py          is_confirmable, validación
backend/app/rewrite/user_items.py          fact_text, inserción
backend/app/rewrite/checker.py             _user_fact_rules
backend/app/rewrite_api_schemas.py         GapOut, EntryOption, RewriteOut
backend/app/services/rewrite_store.py      to_out, entry_options
backend/app/services/rewrite_facts.py      pasar el JobAnalysis a validate_fact
backend/app/services/rewrite_service.py    _copied_facts
frontend/src/api/rewriteTypes.ts
frontend/src/features/rewrite/GapsPanel.tsx      -> MissingSkillsPanel.tsx
frontend/src/features/rewrite/UserFactForm.tsx
frontend/src/features/rewrite/UserFactList.tsx
frontend/src/features/rewrite/ExportConfirm.tsx  mostrar la experiencia
frontend/src/strings.ts
frontend/src/mocks/rewriteFixtures.ts, rewriteHandlers.ts
docs/resume-generation.md
```

## Orden de trabajo

1. Backend: modelo, carga de datos antiguos, `is_confirmable` y validación, con tests.
2. Backend: generación, verificador, `entry_options` y API, con tests.
3. Frontend: panel, formulario y lista, contra mocks.
4. E2E y documentación.

## Criterios de aceptación

1. Todo gap `hard` o `soft` no excluido muestra el botón, venga de la taxonomía o de la IA. Con los datos del scan `84852eb9`: 27 de 30.
2. No se puede agregar un skill sin experiencia, ni desde la UI ni llamando a la API.
3. Agregar "JPA/Hibernate" como viñeta en `e6` la pone al final de esa entrada, lo quita de los gaps y lo cuenta como `matched`.
4. Agregarlo a la lista de skills lo muestra ahí, y la revisión indica la experiencia elegida.
5. El texto del CV coincide exactamente con lo que confirmó el usuario.
6. Quitar el dato devuelve el borrador y el score a sus valores anteriores.
7. Sin datos confirmados, el borrador es idéntico al actual.
8. Un borrador antiguo con datos se abre sin error.
9. Ningún `statement` aparece en logs ni en peticiones al LLM.
10. El formulario se puede usar solo con teclado y los errores se anuncian con `role="alert"`.
11. `make ci` pasa.

## Pruebas

- **Unitarias:** cada fila de validación; skill de IA; skill con `/` y con guion; solapamientos; soft skill con `target="skills"`; dato antiguo con y sin `entry_id`.
- **Propiedades:** un dato del usuario nunca aparece en un ítem con `origin != "user"`.
- **API:** alta, baja, duplicado, límite, borrador aplicado, `copy_facts_from`, CV sin sección de skills.
- **Frontend:** agrupación por categoría, experiencia obligatoria, etiqueta alternativa, aviso de empleo no reconocido, error sin pérdida de texto.
- **E2E:** scan con el proveedor falso, confirmar un skill de IA, aplicar y comprobar que cuenta en el nuevo scan.
- Solo CVs y ofertas sintéticos; nunca datos reales.

## Decisiones por confirmar

| Tema | Valor propuesto |
|---|---|
| Soft skills solo como viñeta | Sí |
| Máximo de experiencias por skill en la lista | 3 |
| Mostrar la experiencia junto al skill en el CV exportado | No, solo en la revisión |
| Permitir palabras clave `other` | No |
