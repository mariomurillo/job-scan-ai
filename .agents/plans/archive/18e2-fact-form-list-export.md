# Plan 18e2. Frontend: formulario con experiencia obligatoria, lista y confirmación

## Objetivo
El formulario pide siempre en qué experiencia se usó el skill; la lista "Added by you" y la confirmación previa a exportar muestran esa experiencia (que NO se imprime junto al skill en el CV).

## Depende de
18e (mismo agente). Paralelo con 18b a 18d.

## Archivos
```
frontend/src/features/rewrite/UserFactForm.tsx      # (editar)
frontend/src/features/rewrite/UserFactList.tsx      # (editar)
frontend/src/features/rewrite/ExportConfirm.tsx     # (editar) línea 26
frontend/src/features/rewrite/errors.ts             # (revisar) sin cambio de lógica
frontend/src/pages/RewritePage.tsx                  # (editar) props de lista y confirmación
frontend/src/strings.ts                             # (editar) rewrite.facts.*
frontend/src/features/rewrite/__tests__/UserFactForm.test.tsx, FactsLimit.test.tsx, ExportBar.test.tsx  # (editar)
frontend/src/features/rewrite/__tests__/UserFactList.test.tsx   # (nuevo)
```

## `UserFactForm`
Props: `{ rid, gap, entries: EntryOption[], limit, count, onClose }` (igual que hoy; `entries` viene de `rw.entry_options`). Se borra `entriesFromItems`.
Orden de los campos (el primero recibe el foco al abrir):
1. **Where did you use it? \*** `<fieldset>` + `<legend>`, una casilla por entrada (`name="entry"`), ayuda `entryHint` ("Choose up to 3."). Con `target == "bullet"` pasan a ser botones de radio (exactamente una); al cambiar de `skills` a `bullet` con varias marcadas se conserva solo la primera. Con 3 marcadas, las demás casillas quedan `disabled`.
2. **How should it appear? \*** radios, solo los de `gap.allowed_targets`. Si solo hay uno (soft skill, o CV sin sección de skills) se muestra seleccionado y con la nota `onlyBullet` / `noSkillsSection`. Valor inicial: `skills` si está permitido, si no `bullet`.
3. **What did you do with it? \*** `textarea` solo con `bullet`, contador, 20 a 240.
4. Casilla de atestación: `attestLabel` = "I confirm this is true and I can explain it in an interview."
5. `Cancel` / `Add to my CV`.
Bajo el punto 2 con `skills`: nota `skillsNote` ("The job is kept as your evidence in this review. It is not printed next to the skill.").
Aviso fijo `missing.jobNotListed` bajo la lista de entradas.

Validación en cliente antes de enviar (mismo orden que el servidor): atestación → `entry_required` → más de 3 → longitud del texto. Cuerpo enviado: `{ canonical, target, entry_ids, statement: bullet ? texto : null, attested }`.

Errores del servidor junto a su campo, **sin perder lo escrito** (no se resetea el estado en `onError`):
```ts
const FIELD_OF_API = { statement: "statement", attested: "attested", entry_ids: "entry", target: "target", canonical: "form" };
const FIELD_OF = { fact_not_attested: "attested", entry_not_found: "entry", fact_entry_required: "entry",
                   fact_entry_count: "entry", fact_target_not_allowed: "target", fact_no_skills_section: "target" };
```
Resto de `fact_*` → `statement` como hoy; `fact_limit`, `fact_duplicate`, `fact_unknown_skill`, `rewrite_locked`, `rewrite_outdated` → `form`.
`fact_extra_skill` con `details.skills`: añadir la lista al mensaje (`extraSkill(names)`).

A11y: `role="dialog"`, `aria-modal`, trampa de foco y `Escape` (ya existen, líneas 72-80; incluir `input[type=checkbox]` y radios, que ya casa el selector `input`); al cerrar, el foco vuelve al botón del gap que lo abrió (guardar `document.activeElement` al montar; si el gap ya no existe, enfocar `#missing-skills`); cada grupo con `aria-invalid` y `aria-describedby` a su `role="alert"`; `aria-required="true"` en los obligatorios; nada depende solo del color. `FactsLimitNotice` dentro del diálogo se conserva (`idPrefix="dialog-limit"`).

## `UserFactList` ("Added by you")
Props nuevos: `entries: EntryOption[]`. Por dato:
- `<strong>{f.display || f.canonical}</strong>`; `statement` si lo hay; `(contains a number)` como hoy.
- Línea de evidencia: `usedAt(labels)` con las etiquetas de `entry_ids` (id sin etiqueta → `unknownEntry`).
- `needs_entry`: aviso `needsEntry` ("Added before jobs were required. Remove it and add it again to link it to a job.").
- Botón quitar con `aria-label` = `remove(display)`.
- `FactsLimitNotice` al pie se conserva (`idPrefix="list-limit"`).
Avisos de `rw.warnings`: `fact_dropped` → `ErrorBanner`/nota `factDropped(n)` (n = veces que aparece), en `RewritePage` junto a los demás avisos.

## `ExportConfirm` (línea 26)
Cada dato: `display` o `statement`, más ` — ` + etiquetas de experiencia (`usedAt`). Props: añadir `entries`. El texto `confirmBody` no cambia.

## Strings (`strings.rewrite.facts`)
Nuevos/cambiados: `title: (s) => \`Add "${s}"\``, `entryLegend: "Where did you use it?"`, `entryHint: "Choose up to 3."`, `entryHintBullet: "Choose one."`, `whereLegend: "How should it appear?"`, `whereSkills: "In the skills list"`, `whereBullet: "As a new bullet in that experience"`, `statementLabel: "What did you do with it?"`, `submit: "Add to my CV"`, `onlyBullet`, `noSkillsSection`, `skillsNote`, `usedAt: (l) => \`Used at: ${l.join("; ")}\``, `unknownEntry: "an entry that is no longer in your resume"`, `needsEntry`, `factDropped: (n) => ...`, `extraSkill`.
`errors`: `fact_entry_required: "Choose the job where you used this skill."`, `fact_entry_count: "Choose up to 3 jobs, or exactly one for a bullet."`, `fact_target_not_allowed: "This skill can only be added as a bullet with a real example."`, `fact_no_skills_section: "Your resume has no skills section. Add it as a bullet instead."`, `fact_unknown_skill: "This keyword can't be added. Pick one of the listed skills."`; `entry_required` se conserva para la validación local. Se retira `entryOption`.
El score: no se toca `ScoreCompare`; ya muestra `resumeOnly` ("From your resume only") y el rótulo de estimación.

## Tests (vitest)
- experiencia obligatoria en ambos destinos; máximo 3; `bullet` fuerza una; soft sin opción `skills`; gap sin `skills` muestra `noSkillsSection`.
- cuerpo enviado exacto (`entry_ids`, sin `entry_id`).
- error 422 con `field: "entry_ids"` aparece junto a las entradas y el texto escrito sigue en el `textarea`; `fact_duplicate` en el formulario.
- etiqueta alternativa visible; aviso de empleo no reconocido.
- teclado: Tab recorre y no sale del diálogo; `Escape` cierra y devuelve el foco; alertas con `role="alert"`.
- lista: evidencia, `needs_entry`, quitar; `ExportConfirm` muestra la experiencia.
- `fact_dropped` en `warnings` muestra el aviso.

## Criterios de aceptación
1. Desde la UI no se puede enviar un dato sin experiencia.
2. `npm run lint`, `typecheck`, `test` pasan; `grep -rn "entriesFromItems\|entry_id:" frontend/src/features/rewrite` sin resultados salvo `DraftItem`.

## Fuera de alcance
E2E y `a11y.spec.ts` (18f).
