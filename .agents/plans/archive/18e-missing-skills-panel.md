# Plan 18e. Frontend: tipos, mocks y panel "Missing skills you may have"

## Objetivo
Sustituir `GapsPanel` por `MissingSkillsPanel`: skills faltantes agrupados, con botón solo donde el backend lo permite. Se trabaja contra mocks; no espera a 18b a 18d.

## Depende de
Contratos de 18a (cuerpo del `POST`) y 18d (salida). Paralelo con 18b a 18d. Sigue 18e2 (mismo agente).

## Archivos
```
frontend/src/api/rewriteTypes.ts                         # (editar) UserFactIn, UserFact, Gap, EntryOption, Rewrite
frontend/src/api/rewriteHooks.ts, api/rewrites.ts        # (revisar) solo tipos; sin rutas nuevas
frontend/src/mocks/rewriteFixtures.ts, rewriteHandlers.ts # (editar)
frontend/src/features/rewrite/MissingSkillsPanel.tsx     # (nuevo; sustituye a GapsPanel.tsx, que se borra)
frontend/src/pages/RewritePage.tsx                       # (editar) líneas 15, 20, 48-52, 86-88
frontend/src/strings.ts                                  # (editar) rewrite.missing.*
frontend/src/features/rewrite/__tests__/MissingSkillsPanel.test.tsx   # (nuevo)
frontend/src/features/rewrite/__tests__/RewritePage.test.tsx, ReviewReportUi.test.tsx  # (editar)
```

## Tipos (`rewriteTypes.ts`)
```ts
export type FactTarget = "skills" | "bullet";
export interface UserFactIn { canonical: string; target: FactTarget; entry_ids: string[]; statement?: string | null; attested: boolean }
export interface UserFact extends UserFactIn { id: string; created_at: string; has_number: boolean; display: string; needs_entry: boolean }
export interface Gap { /* lo actual */ fact_eligible: boolean; allowed_targets: FactTarget[]; required: boolean }
export interface EntryOption { id: string; label: string }
export interface Rewrite { /* lo actual */ entry_options: EntryOption[] }
```
`DraftItem.entry_id` (línea 39) NO cambia. Se borra `entry_id` de `UserFactIn` (línea 121). `EntryOption` se mueve aquí desde `UserFactForm.tsx`; `entriesFromItems` se elimina en 18e2.

## Mocks
- `rewriteFixtures.ts`: gaps sintéticos con las tres categorías: hard de taxonomía (`Terraform`, `required: true`), hard "de IA" (`JPA/Hibernate`, `query optimization`), soft (`Knowledge sharing`, `allowed_targets: ["bullet"]`), `other` (`build`, `[]`), y un gap con implicado rechazado. `entry_options` con 3 entradas, una con etiqueta alternativa (`MAR 2015 - JUL 2018 · "Technologies: Amazon Web Services…"`). Un fixture extra sin experiencias y otro con un dato `needs_entry`.
- `rewriteHandlers.ts` (`POST /facts`, línea 78): validar como el backend, en su orden: `attested`, duplicado por `canonical` (409), `entry_ids` vacío → `fact_entry_required`, más de 3 o más de 1 con `bullet` → `fact_entry_count`, `target` fuera de `allowed_targets` → `fact_target_not_allowed`, límite. Al aceptar: añadir el dato con `display` del gap y quitar el gap.

## `MissingSkillsPanel`
Props: `{ gaps, implied, facts, limit, rid, hasEntries, disabled, onHave }`.
```
Missing skills you may have                      2 of 10 added
Only add skills you have really used.
Hard skills (3)
  JPA/Hibernate     Required     [ I have used this ]
Soft skills (1)
  Knowledge sharing              [ I have used this ]
Other keywords from the posting (1)
  build
```
- `<section aria-labelledby>` con `<h2>`; cada grupo es `<h3>` + `<ul>`. Grupos por `category`: `hard`, `soft`, resto (`other`, `title`) en "Other keywords", sin botón y con la nota `gapKeyword` una sola vez bajo el título del grupo. Un gap `hard`/`soft` con `allowed_targets` vacío se muestra en su grupo sin botón y con `missing.notConfirmable`.
- Orden dentro del grupo: `required` primero, luego `importance` descendente, luego `display`.
- Cada `<li>` conserva `data-gap={canonical}` (lo usan e2e y el ancla). Botón: texto `missing.have`, `aria-label` = `missing.haveFor(display)`; deshabilitado si `disabled`, si `!hasEntries` o si se alcanzó el límite.
- Se mantiene la línea de implicado rechazado (`rejectedImplied`) y `gapRelated`.
- Contador `missing.count(facts.length, limit.current)` en un elemento `role="status"` (`aria-live="polite"`), para que se anuncie al añadir o quitar.
- **Reutilizar `FactsLimitNotice`** tal cual (`idPrefix="panel-limit"`) justo bajo el contador: aparece al llegar al límite y permite subirlo. No duplicar su lógica.
- Sin entradas (`hasEntries == false`): aviso `missing.noEntries` con `role="note"` y botones deshabilitados.
- Aviso fijo al pie: `missing.jobNotListed`.
- Sin gaps: `noGaps` (string actual).
- No hay edición: para cambiar un dato se quita y se vuelve a crear (regla "sin edición libre").

## `RewritePage.tsx`
- Línea 87: `<MissingSkillsPanel ... hasEntries={rw.entry_options.length > 0} />`, con `id="missing-skills"` y `tabIndex={-1}` en la sección.
- `openFacts` (líneas 48-52, ancla de `report_items` `facts_form`): debe seguir funcionando. Nuevo comportamiento: desplazar a `#missing-skills` y enfocar el primer botón habilitado de `[data-gap]`; si no hay ninguno, enfocar la sección. `ReportItemsPanel.tsx` no cambia.
- Línea 88: pasar `entries={rw.entry_options}` (el formulario lo adapta 18e2; aquí basta con que compile).
- `rw.entry_options ?? []` para respuestas viejas en caché.

## Strings nuevos (`strings.rewrite.missing`)
`title: "Missing skills you may have"`, `intro: "Only add skills you have really used."`, `count: (n, max) => \`${n} of ${max} added\``, `hard: (n) => \`Hard skills (${n})\``, `soft: (n) => \`Soft skills (${n})\``, `other: (n) => \`Other keywords from the posting (${n})\``, `required: "Required"`, `have: "I have used this"`, `haveFor: (s) => \`I have used this: ${s}\``, `notConfirmable: "This one can't be added from here."`, `noEntries: "We could not find any job entries in your resume, so skills can't be linked to an experience."`, `jobNotListed: "Don't see a job? It was not recognized as an experience entry. Fix it under Experience in your original resume and scan again. Skills you added here are not carried over to a new resume."`.
Se retiran `gapHave`/`gapHaveFor`/`gapsTitle`/`gapsIntro` si nada más los usa (`grep` antes de borrar).

## Tests (vitest)
Agrupación y conteos; orden `required` primero; `other` sin botón; soft con botón; implicado rechazado visible; botones deshabilitados con `disabled`, sin entradas y en el límite; `FactsLimitNotice` visible en el límite; contador con `role="status"`; `onHave` recibe el gap; `openFacts` enfoca el primer botón (test en `RewritePage.test.tsx`, vía botón "Add facts" de `ReportItemsPanel`); borrador `applied` en solo lectura. Adaptar las aserciones que buscaban "I have this experience".

## Criterios de aceptación
`npm run lint`, `npm run typecheck` y `npm test` pasan; no queda ninguna referencia a `GapsPanel`.

## Fuera de alcance
Formulario, lista y confirmación de exportación (18e2); e2e (18f).
