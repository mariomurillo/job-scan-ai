# Plan 17e. Interfaz: panel de recomendaciones, ubicación, palabras y páginas

## Objetivo
Mostrar en la pantalla de revisión (`/rewrites/:rid`) lo que el generador hace con cada recomendación del reporte, pedir la ubicación con un formulario estructurado y enseñar "Words: N → M" y "Estimated pages: N → M".

## Prerrequisitos
16f implementado. Contratos de 17a2, 17b, 17c2 y 17d (se puede desarrollar contra mocks desde que existan esos planes).

## Archivos
```
frontend/src/api/rewriteTypes.ts     # (editar) UserLocation, LengthInfo, PagesInfo, ReportItem, campos de Rewrite
frontend/src/api/rewrites.ts, rewriteHooks.ts  # (editar) putLocation, deleteLocation, useSetLocation, useDeleteLocation
frontend/src/mocks/handlers.ts       # (editar) rutas /location y campos nuevos
frontend/src/strings.ts              # (editar) strings.rewrite.report, .location, .length
frontend/src/features/rewrite/ReportItemsPanel.tsx  # (nuevo)
frontend/src/features/rewrite/LocationForm.tsx      # (nuevo)
frontend/src/features/rewrite/LengthSummary.tsx     # (nuevo)
frontend/src/features/rewrite/ExportConfirm.tsx     # (editar) lista la ubicación
frontend/src/features/rewrite/ChangeCard.tsx        # (editar) etiqueta para user_contact y c_density
frontend/src/features/rewrite/errors.ts             # (editar) códigos location_*
frontend/src/pages/RewritePage.tsx                  # (editar) montar los paneles
frontend/src/features/rewrite/__tests__/ReportItemsPanel.test.tsx  LocationForm.test.tsx  LengthSummary.test.tsx
```

## `ReportItemsPanel` (encima de la lista de cambios, bajo `ScoreCompare`)
- Título "Report recommendations" y subtítulo "What this draft does about each recommendation in your scan report."
- Una fila por `ReportItem`, en el orden recibido: título del check, insignia de estado con **texto e icono** (no solo color): `fixed` "Fixed", `proposed` "Proposed, review it", `needs_input` "Needs your input", `cannot_fix` "Cannot be fixed without inventing", `not_applicable` "Not applicable". Debajo: `report_message` (del reporte, atenuado) y `message`.
- Acciones: `action="review_changes"` → botón "Show the changes" que filtra/enfoca en `ChangeList` los `change_ids` (pasar `highlightIds` y hacer scroll al primero); `location_form` → despliega `LocationForm` en la misma fila; `facts_form` → enfoca `GapsPanel`/`UserFactForm` existente.
- Lista vacía → "Your report had no open recommendations." Contador en el título: "3 of 7 handled" (`fixed` + `proposed`).
- Región `aria-labelledby`; cambios de estado tras una mutación anunciados con `role="status"`.

## `LocationForm`
- Dos campos: `City` (input texto, `maxLength=40`, `autoComplete="address-level2"`) y `State or country` (un `<select>` de países + opción "US/CA state code" que muestra un input de 2 letras en mayúsculas). La lista de países llega del backend para no duplicarla: `RewriteOut.location_options: list[str]` (añadirlo en 17a2; es `parsing.contact.COUNTRIES`).
- Casilla obligatoria: "I confirm this is where I am based." Botón "Add to contact line".
- Texto fijo bajo el formulario: "Only a city and a state or country. No street address. It is saved with this draft on your computer and is never sent to an AI provider."
- Validación en cliente idéntica a 17a (regex) y errores del servidor por campo vía `rewriteError` (`location_format`, `location_not_allowed`, `location_not_attested`, `location_not_needed`).
- Con ubicación guardada: se muestra "Bogota, Colombia · added by you" con botón "Remove" (`DELETE`). No hay edición en línea: quitar y volver a añadir (o reenviar el formulario, que hace `PUT`).
- Deshabilitado si el borrador está `applied`.

## `LengthSummary` (junto a `ScoreCompare`)
- "Words: 1,240 → 980 (ideal 400–1,000)" usando `length.words_before` y `words_after_accepted`; si hay pendientes, segunda cifra "→ 980 if you accept all" con `words_after_all`.
- "Estimated pages: 3 → 2" con `pages.estimated_before`/`estimated_after_accepted`; tooltip/nota permanente: "Estimate for A4. The final page count depends on your word processor." Si `source_pages` existe: "Your uploaded file: 3 pages."
- No se muestra la línea de páginas si `pages` es `null`.

## Cambios en componentes existentes
- `ChangeCard`: `op="user_contact"` → etiqueta "Your location" (mismo estilo que los datos del usuario); `id="c_density"` → etiqueta "Layout" y sin panel de procedencia; las bajas por longitud muestran el texto eliminado tachado (ya existe para `drop`) y su `reason`.
- `DraftPane`: el ítem `user_contact` lleva la marca "added by you".
- `ExportConfirm`: `confirmBody(implied, facts, hasLocation)` y la ubicación como un elemento más de la lista ("Location you confirmed: …").

## Criterios de aceptación
1. Con el mock del caso del usuario (sin dirección, 1 240 palabras, 3 páginas) el panel muestra las tres filas con los estados de 17d y los textos de 17d2.
2. Enviar el formulario válido cambia la fila a "Fixed" sin recargar y la vista previa muestra la ubicación.
3. Todo es operable con teclado; `axe` sin violaciones (añadir la página a `e2e/tests/a11y.spec.ts` en 17f).
4. Ningún string fuera de `strings.ts`.

## Tests (vitest + RTL)
Render de cada estado; clic en "Show the changes" resalta los ids; formulario: validación cliente, error de servidor por campo, éxito, borrar; `LengthSummary` con y sin pendientes y con `pages=null`; `ExportConfirm` con ubicación.
