# Plan 08. Frontend: página del reporte

## Objetivo
Implementar `ReportPage` (`/scans/:id`), flujo U2 de `specs/00-overview.md`: medidor de match rate, resumen por grupo, tablas de skills con exclusión, checks y panel de contexto con resaltado.

## Prerrequisitos
Plan 07 (shell, `api/`, `mocks/fixtures.ts`, componentes base). Se desarrolla con MSW; no necesita los planes 02 a 06.

## Archivos
```
frontend/src/
├── pages/
│   ├── ReportPage.tsx            # reemplaza el placeholder
│   └── ReportPage.module.css
├── features/report/
│   ├── ScoreGauge.tsx            # SVG circular
│   ├── GroupSummary.tsx          # barras por grupo + navegación por anclas
│   ├── ScoreBreakdownPanel.tsx   # tabla de componentes del match rate
│   ├── SkillsTable.tsx
│   ├── ChecksSection.tsx
│   ├── CheckItem.tsx
│   ├── ContextDrawer.tsx         # CV y JD con resaltado
│   ├── HighlightedText.tsx
│   ├── highlight.ts              # buildSegments(text, spans)
│   └── selectors.ts              # funciones puras sobre ScanReport
└── features/report/__tests__/
```

## Disposición
```
┌───────────────────────────────────────────────────────────────┐
│ Senior Data Analyst · Acme        [status ▾] [Rescan] [Delete]│
├──────────────┬────────────────────────────────────────────────┤
│  ScoreGauge  │  Avisos (report.warnings)                      │
│     62 %     │  ── Searchability ──  ChecksSection            │
│  "On track"  │  ── Hard skills ────  SkillsTable              │
│ GroupSummary │  ── Soft skills ────  SkillsTable              │
│ (sticky)     │  ── Other keywords ─  SkillsTable (plegada)    │
│ Breakdown    │  ── Recruiter tips ─  ChecksSection            │
│              │  ── Formatting ─────  ChecksSection            │
└──────────────┴────────────────────────────────────────────────┘
```
Por debajo de 900 px la columna izquierda pasa arriba y deja de ser *sticky*.

## Componentes

**ScoreGauge**: anillo SVG (radio 54, trazo 10) con `stroke-dasharray` proporcional a `match_rate`; color por `band` (`low` → fail, `medium` → warn, `high` → pass); número grande en el centro; marcas en 50 y 75; etiqueta por banda: `low` "Needs work", `medium` "On track", `high` "Strong match"; texto fijo "Aim for 75% or higher". `role="img"` con `aria-label="Match rate 62 percent"`.

**GroupSummary**: una fila por elemento de `group_summary`: nombre, barra `(total - issues) / total`, texto "`issues` issues" (o "All good"). Clic hace scroll a la sección (`id="section-<group>"`). El grupo `formatting` con `total == 0` muestra "Upload a PDF or DOCX to check formatting".

**ScoreBreakdownPanel**: tabla con componente, peso (%) y puntuación (%). Los no aplicables salen atenuados con "Not applicable". Nota al pie: "Recruiter tips and formatting do not affect the match rate."

**SkillsTable** (`category`): columnas Skill, Resume, Job description, acción.
- Fila coincidente: icono pass y `resume_count`. Fila faltante: icono fail y "0"; se resalta.
- `match_type == "stem"`: insignia "similar".
- Orden por defecto: faltantes primero, luego `importance` descendente. Cabeceras ordenables.
- Filtro: All, Missing, Matched.
- Botón "Exclude" por fila → `PATCH /scans/{id}` con `excluded_skills` = lista actual + `canonical`. Las excluidas van al final, tachadas, con botón "Restore". Actualización optimista de la fila; el medidor se actualiza con la respuesta; si falla, se revierte y se muestra un aviso.
- Clic en el nombre del skill abre `ContextDrawer`.
- Cabecera de sección: "`n` of `m` skills found". Sin skills: "No hard skills were detected in this job description."
- `other` se muestra plegada, con la nota "Low impact on your match rate."

**ChecksSection / CheckItem**: checks del grupo en el orden recibido. Cada uno: `StatusIcon`, `title`, `message`; `recommendation` en un bloque destacado si existe. Presentación específica de `details` para:
- `recruiter.resume_tone`: lista `phrase (count)`.
- `recruiter.measurable_results`: `examples` como lista.
- `searchability.section_headings`: chips `found`, `missing`, `nonstandard`.
- `formatting.fonts`: lista de fuentes con porcentaje.
- Resto: solo mensaje.
Los checks `info` se muestran atenuados. Un `id` desconocido se pinta de forma genérica (compatibilidad futura).

**ContextDrawer**: panel lateral (modal a pantalla completa por debajo de 900 px) con dos pestañas, "Resume" y "Job description". Pinta `resume_text` / `job_text` con `white-space: pre-wrap` y marca con `<mark>` los spans del skill seleccionado. Al abrir hace scroll al primer resaltado. Controles "Previous / Next" recorren los spans. Se cierra con Escape y devuelve el foco a la fila.

**highlight.ts**
```ts
type Segment = { text: string; highlighted: boolean };
export function buildSegments(text: string, spans: [number, number][]): Segment[];
// ordena spans, fusiona solapados o contiguos, recorta a [0, text.length], ignora vacíos o invertidos.
```

**Cabecera de página**: título (`job_title` o "Untitled scan") y empresa; selector de estado (`PATCH status`); "Rescan" navega a `/?from=<id>`; "Delete" con confirmación → `DELETE` y navega a `/history`.

## Estados
- Cargando: esqueleto. 404: "Scan not found" con enlace al historial. Otro error: `ErrorBanner` con reintento.
- `warnings`: `scanned_pdf`/`low_text_density` → "Some pages had no readable text."; `language_not_supported` → "Only English is supported; results may be incomplete."; `no_skills_detected` → "No known skills were found in the job description."; otros códigos se muestran tal cual.

## Criterios de aceptación
1. Con `sampleReport` se ven las 6 secciones, el medidor y los conteos coinciden con `group_summary`.
2. Excluir y restaurar un skill actualiza tabla y medidor sin recargar la página.
3. El panel de contexto resalta exactamente `text.slice(start, end)` de cada span.
4. Teclado: tablas y botones alcanzables con Tab; el panel atrapa el foco y se cierra con Escape.
5. Sin texto fuera de `strings.ts`; `typecheck`, `lint` y tests pasan.
6. Un reporte con `skills: []` y `checks: []` se pinta sin errores.

## Casos de prueba
- `buildSegments("abcdef", [[1,3],[2,4]])` → `["a", "bcd"*, "ef"]`; spans fuera de rango se recortan; `[]` → un segmento.
- `selectors`: `skillsByCategory`, `sortSkills` (faltantes primero) y `countMissing` con datos conocidos.
- `ScoreGauge`: `match_rate=62, band="medium"` → `aria-label` correcto y clase de banda.
- `SkillsTable`: filtro "Missing" oculta las coincidentes; "Exclude" envía el `PATCH` con la lista correcta; error 500 revierte la fila.
- `ChecksSection`: un check `fail` con recomendación la muestra; un `id` desconocido no rompe.
- `ContextDrawer`: abrir desde la fila "SQL" muestra 2 `<mark>` en la pestaña Resume y 4 en Job description; Escape cierra y devuelve el foco.
- `ReportPage`: 404 → mensaje; `formatting.total == 0` → texto de ayuda.
