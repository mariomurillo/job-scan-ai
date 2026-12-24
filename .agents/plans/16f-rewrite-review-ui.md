# Plan 16f. Pantalla de revisión del CV generado

## Objetivo
Ofrecer desde el reporte la opción "Generate tailored resume" y una pantalla donde el usuario compara el original con el generado, ve de dónde sale cada frase, acepta o rechaza cada cambio y solo entonces exporta o re-escanea. **Nada se exporta sin revisión.**

## Prerrequisitos
07, 08, 14a (patrones de consentimiento). Contratos de 16b2, 16b3, 16c2, 16e y 16e2; se desarrolla contra MSW y se integra cuando esos planes terminan.

## Archivos
```
frontend/src/routes.tsx                      # (editar) /scans/:id/rewrite y /rewrites/:rid (lazy)
frontend/src/pages/RewritePage.tsx  RewritePage.module.css
frontend/src/pages/ReportHeader.tsx          # (editar) botón de entrada
frontend/src/features/rewrite/
  StartPanel.tsx            # elegibilidad, opciones, casilla de IA y consentimiento
  TrustBlocker.tsx          # CV no fiable: motivos y alternativas
  SideBySide.tsx            # original | generado
  SourcePane.tsx  DraftPane.tsx
  ChangeList.tsx  ChangeCard.tsx
  GapsPanel.tsx  ScoreCompare.tsx  ExportBar.tsx  ResumeConsentBox.tsx
  ImpliedPanel.tsx  ProvenanceChain.tsx     # implicaciones y su cadena
  UserFactForm.tsx  UserFactList.tsx  ExportConfirm.tsx   # datos del usuario (16c2)
  provenance.ts             # mapa item -> tramos, selección activa
  __tests__/RewritePage.test.tsx  provenance.test.ts
frontend/src/api/rewrites.ts  hooks.ts  types.ts     # (editar los dos últimos)
frontend/src/mocks/handlers.ts  rewriteFixtures.ts   # (editar / nuevo)
frontend/src/strings.ts                      # (editar) sección `rewrite`
```
Reutiliza `features/report/HighlightedText.tsx` y `highlight.ts` para pintar tramos, `ScoreGauge`, `components/Button`, `ErrorBanner`, `Spinner`, y `features/settings/ConsentBox.tsx` como base de `ResumeConsentBox`.

## Flujo
1. **Entrada**: en `ReportHeader`, botón "Generate tailored resume" → `/scans/:id/rewrite`. Si el escaneo ya tiene borradores (`GET /scans/{id}/rewrites`), se listan con fecha y estado.
2. **StartPanel** (`GET .../rewrite/eligibility`):
   - No elegible → `TrustBlocker`: título "We can't safely rebuild this resume", un texto por código de `trust.blockers` (p. ej. `no_experience_section`: "We could not find your work experience section.") y dos acciones: "Paste your resume as text" y "Upload a one-column DOCX" (ambas llevan a `/?from=<scan id>`). Con `unsupported_language` el texto es "Tailored resumes are only available for resumes written in English." y la única acción es "Upload an English version".
   - Elegible → promesa fija visible: "We only use what is already in your resume. We never add numbers, employers, dates or degrees. When your resume shows a tool that necessarily involves a skill the job asks for, we may suggest naming that skill, and you decide." Casillas de `RewriteOptions` (incluida "Suggest skills implied by tools in my resume", marcada; selector de tamaño de página A4 / Letter con A4 por defecto) (`condense` y `drop_irrelevant` desmarcadas, con la nota "Removes content; you will review each removal").
   - **IA (solo si `llm.available`)**: casilla desmarcada "Also improve wording with AI". Al marcarla aparece `ResumeConsentBox`: qué se envía ("your experience bullet points and summary, and the job description"), qué no ("your name, email, phone, address, links, employer names and dates are removed before sending"), a quién (nombre del proveedor y host), el riesgo residual ("a bullet may still contain identifying details") y, si el destino es remoto, la casilla de consentimiento que hace `PUT /settings/llm` con `resume_consent:true`. Si hay un proveedor local disponible y el activo es remoto: sugerencia "Use a local model to keep your resume on this computer" con enlace a Settings. Proveedor local: sin casilla, texto "Runs on this computer".
   - Botón "Generate" → `POST /scans/{id}/rewrite` → navega a `/rewrites/:rid`.
3. **Revisión** (`/rewrites/:rid`), tres zonas:
   - `ScoreCompare` arriba: "Current 35 → Estimated 52 (with accepted changes: 47)", y, si hay datos del usuario, "From your resume only: 44 · Including what you added: 47"; desglose por componente, mensaje según `estimate.message_code` (los cuatro textos de 16c) y la frase "This is our own estimate, not a guarantee for any applicant tracking system." La cifra se actualiza con cada decisión.
   - `SideBySide`: izquierda el texto original (`source.text`), derecha el generado. **Procedencia**: clic o Enter sobre una frase generada resalta sus tramos en el original y hace scroll; clic en un tramo del original resalta dónde se usa o muestra "Not used (removed)" si está en `dropped`. Los tramos omitidos se ven tachados en el original. Etiquetas por ítem: "Moved", "Reworded", "AI wording", "New summary (from your resume)", "Implied", "Added by you". Las secciones y las entradas se muestran en el mismo orden que el original (no existe ninguna acción para reordenarlas).
   - `ChangeList`: una `ChangeCard` por `Change`, agrupadas por tipo, con antes/después, `reason`, keywords afectadas, `score_delta` y botones Accept / Reject; arriba "Accept all" / "Reject all" y contador "3 of 14 to review". Las omisiones (`drop`) forman un grupo propio siempre visible. **No hay edición de texto**: ninguna tarjeta tiene campo editable; solo Accept / Reject.
   - `ImpliedPanel` (grupo propio "Skills implied by your resume", encima de los gaps): una tarjeta por `ImpliedSkill` con `ProvenanceChain`, que pinta la cadena completa como pasos: fragmento del original resaltado (`anchor_spans`, clicable, hace scroll) → `Spring Boot` → "implies" + `why` → `Spring` → "implies" + `why` → `Java`; el nivel (`strong`: "Always true"; `likely`: "Usually true"); cómo se mostrará ("Spring Boot (Java)" en la viñeta, "Java" en la lista de skills); y Accept / Reject. Texto fijo: "Accept only if this is true for you." Las de nivel `likely` llevan además "Check this one carefully". Rechazarla mueve el skill a `GapsPanel` con la nota "Implied by Spring Boot, rejected by you". "Accept all" **no** acepta implicaciones: tienen su propio "Accept all implied (N)" con confirmación.
   - `GapsPanel`: "Requirements your resume does not show", por importancia, con el texto "We did not add these. Add them to your resume only if they are true." Cada gap muestra `related_to` si existe ("Related to Kubernetes in your resume, but not the same skill") y el botón "I have this experience", que abre `UserFactForm`.
   - `UserFactForm` (diálogo modal, formulario estructurado de 16c2): skill (fijo, solo lectura); "Where should it go?" (radio: lista de skills / una entrada existente, elegida en un `select` con título, empresa y fechas); "Describe what you did" (una frase, 20 a 240 caracteres, con contador; solo si eligió una entrada); casilla obligatoria "This is true and I can explain it in an interview". No hay texto sugerido ni autocompletado. Los errores 422 de 16c2 se muestran junto al campo con su texto de `strings.ts`. `UserFactList` lista los datos añadidos con "Remove"; no se editan.
4. **ExportBar** (fija abajo): desactivada con el motivo ("Review 11 remaining changes") hasta que no queden `pending`. Después: "Download DOCX", "PDF" (si responde `501 pdf_export_unavailable`, el botón queda desactivado con el motivo), "Text", "Markdown" y "Save and re-scan". Si el borrador tiene implicaciones aceptadas o datos del usuario, antes de la primera descarga o del re-escaneo se abre `ExportConfirm`: "This resume includes N implied skills and M statements you added that are not written in your original resume", con la lista, y los botones "Go back" y "Confirm and continue". "Save and re-scan" (`POST /apply` → navega a `/scans/<nuevo>`; el historial ya muestra el linaje).

## Estado y datos
TanStack Query: `useRewriteEligibility`, `useCreateRewrite`, `useRewrite(rid)`, `usePatchRewrite` (actualización optimista de `decision`, con reversión y `ErrorBanner` si el servidor responde `decision_conflict`), `useApplyRewrite`, `useRegenerateRewrite` (aviso `implications_outdated`), `useAddUserFact`, `useDeleteUserFact`, `exportRewrite` (descarga con `Blob`). La selección de procedencia es estado local (`provenance.ts`), no va al servidor.

## Accesibilidad
- Los dos paneles son `region` con `aria-label`; en pantallas < 900 px pasan a pestañas (`tablist`) "Original" / "Tailored".
- Cada frase generada es un `button` con `aria-describedby` hacia su etiqueta de operación; la relación con el origen se anuncia en una región `aria-live="polite"` ("Source: Experience, Acme, bullet 3").
- Las diferencias no dependen solo del color: tachado para omitido, subrayado para reformulado, icono + texto en las etiquetas. Contraste AA. Foco visible; todo operable con teclado (`j`/`k` para moverse entre cambios, `a`/`r` para aceptar/rechazar, documentado en un enlace "Keyboard shortcuts").
- `ScoreCompare` expone las cifras como texto, no solo en el gráfico.

## Strings
Todo en `strings.ts` bajo `rewrite` (inglés), incluidos los mensajes por código de `trust`, `message_code`, operaciones y errores (`rewrite_not_trustworthy`, `resume_consent_required`, `review_incomplete`, `decision_conflict`, `pdf_export_unavailable`, `rate_limited`, `rewrite_outdated`, `unsupported_language` y todos los `fact_*` de 16c2). Ningún texto literal en los componentes.

## Criterios de aceptación
1. CV no fiable: se ve `TrustBlocker` con los motivos y no existe botón de generar.
2. No es posible descargar ni re-escanear con cambios pendientes (botones `disabled` con motivo accesible).
3. Clic en una frase generada resalta exactamente los tramos de `sources` (test con fixture de 3 ítems).
4. Sin proveedor (`llm.available == false`): no aparece nada de IA. Con remoto sin consentimiento: "Generate" con IA queda desactivado hasta marcar la casilla.
5. `message_code == "no_gain"` muestra el mensaje honesto y la lista de gaps, sin cifras optimistas.
7. Implicaciones: la tarjeta muestra la cadena completa con sus `why`; clic en el primer paso resalta `anchor_spans` en el original; rechazarla mueve el skill a gaps y actualiza la cifra; "Accept all" deja las implicaciones en `pending`.
8. Datos del usuario: el formulario no envía sin la casilla; cada error `fact_*` se muestra en su campo; el ítem añadido lleva siempre "Added by you"; no existe ningún `input`/`textarea`/`contenteditable` sobre texto generado (test que recorre el DOM de la revisión).
9. `ExportConfirm` aparece si y solo si hay implicaciones aceptadas o datos del usuario.
6. Accesibilidad (incluye `UserFactForm` como `dialog` con foco atrapado y `ProvenanceChain` como lista ordenada): roles, nombres y orden de foco comprobados con Testing Library en `vitest`; el análisis con axe se hace en e2e (`@axe-core/playwright` ya es dependencia de `e2e/`, no del frontend; ver 16g).
