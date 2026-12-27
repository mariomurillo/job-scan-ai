# Plan 09. Historial de escaneos y seguimiento

## Objetivo
Implementar `HistoryPage` (`/history`), flujo U3 de `specs/00-overview.md`, y completar en el backend lo que el historial necesita más allá del plan 02: estadísticas, evolución entre re-escaneos y mantenimiento de datos.

## Prerrequisitos
Plan 02 (endpoints `GET/PATCH/DELETE /scans`) y plan 07 (shell y `api/`). Puede desarrollarse con MSW mientras el plan 02 no esté listo.

## Archivos
```
backend/app/
├── api/history.py            # GET /scans/stats, GET /scans/{id}/lineage, POST /maintenance/purge
├── services/history_service.py
└── api/__init__.py           # (editar) incluir el router ANTES del de scans
backend/tests/api/test_history_api.py
frontend/src/
├── pages/HistoryPage.tsx     # reemplaza el placeholder
├── pages/HistoryPage.module.css
├── features/history/
│   ├── ScanRow.tsx
│   ├── StatusSelect.tsx      # reutilizable; ReportPage puede importarlo
│   ├── HistoryFilters.tsx
│   ├── StatsBar.tsx
│   ├── LineageSparkline.tsx
│   └── ConfirmDialog.tsx
├── api/history.ts            # getStats, getLineage, purge
└── features/history/__tests__/
```
Nota de enrutado: `/scans/stats` debe registrarse antes de `/scans/{id}` para que no lo capture el parámetro.

## Backend

### `GET /api/v1/scans/stats`
```json
{"total": 12, "average_match_rate": 61, "best_match_rate": 84,
 "by_status": {"saved": 7, "applied": 3, "interviewing": 1, "offer": 0, "rejected": 1},
 "by_band": {"low": 3, "medium": 6, "high": 3}}
```
`average_match_rate` es entero (redondeo half-up); `0` si no hay escaneos. `by_status` y `by_band` siempre traen todas las claves.

### `GET /api/v1/scans/{id}/lineage`
Cadena de re-escaneos a la que pertenece el escaneo: se sube por `parent_scan_id` hasta la raíz y se devuelven la raíz y todos sus descendientes, por `created_at` ascendente.
```json
{"items": [
  {"id": "aaa", "created_at": "2026-01-30T10:00:00Z", "match_rate": 48, "band": "low"},
  {"id": "bbb", "created_at": "2026-01-30T10:20:00Z", "match_rate": 66, "band": "medium"},
  {"id": "ccc", "created_at": "2026-01-31T09:00:00Z", "match_rate": 79, "band": "high"}
]}
```
Protección contra ciclos: máximo 50 saltos. Un escaneo sin padre ni hijos devuelve un solo elemento. 404 si el id no existe.

### `POST /api/v1/maintenance/purge`
Entrada `{"orphan_resumes": true, "scans_older_than_days": null}`. Borra CVs sin escaneos (y sus archivos) y, si se indica un número >= 1, los escaneos más antiguos que ese número de días. Respuesta `{"deleted_resumes": 2, "deleted_scans": 0, "freed_bytes": 183402}`. También borra archivos de `data/uploads/` que no correspondan a ninguna fila.

### Reglas de datos
- Borrar un escaneo padre deja a los hijos con `parent_scan_id = NULL` (ya definido en el esquema del plan 02).
- `PATCH status` actualiza `updated_at`.
- Orden de `GET /scans`: `created_at` descendente; con empate, `id`.

## Frontend: HistoryPage

Disposición: `StatsBar` arriba; `HistoryFilters`; tabla; paginación.

- **StatsBar**: 4 tarjetas: total, media, mejor resultado, y número con banda `high`.
- **HistoryFilters**: búsqueda por texto (`q`, con *debounce* de 300 ms), filtro por `status` (All más los 5 valores). Los filtros viven en la URL (`?q=&status=&page=`), de modo que recargar conserva la vista.
- **Tabla** (`ScanRow`): fecha (local, formato corto), título (enlace a `/scans/:id`; "Untitled scan" si es `null`), empresa, CV (`resume_name`), match rate como insignia coloreada por banda con el número, `StatusSelect`, acciones: "Open", "Rescan" (`/?from=<id>`), "Delete".
- **StatusSelect**: `<select>` nativo con etiquetas Saved, Applied, Interviewing, Offer, Rejected. Cambio optimista con `PATCH`; si falla, revierte y avisa.
- **Delete**: `ConfirmDialog` ("Delete this scan? This cannot be undone."). Al confirmar: `DELETE`, invalidar `["scans"]` y las estadísticas. Si la página queda vacía y no es la primera, retroceder una página.
- **Paginación**: 20 por página, con `limit`/`offset`; "Previous / Next" y "Showing 21-40 of 57".
- **LineageSparkline**: en filas con `parent_scan_id` no nulo, mini gráfico SVG (80x24) con los `match_rate` del linaje y el punto actual destacado; `title` con "48% → 66% → 79%". Se carga de forma diferida (solo cuando la fila es visible).
- **Vacío**: sin escaneos → ilustración simple en CSS y botón "Run your first scan" hacia `/`. Con filtros y sin resultados → "No scans match your filters" y "Clear filters".
- **Mantenimiento**: enlace discreto "Clean up storage" que abre un diálogo con las dos opciones del *purge* y muestra el resultado.

Las etiquetas de estado y sus colores se definen en `strings.ts` y `tokens.css`; el estado también se expresa con texto, no solo con color.

## Criterios de aceptación
1. Crear 3 escaneos, cambiar el estado de uno y recargar: el estado persiste y las estadísticas lo reflejan.
2. Un re-escaneo aparece con su gráfico de evolución y los valores correctos.
3. Los filtros se reflejan en la URL y sobreviven a una recarga.
4. Borrar un escaneo lo quita de la lista sin recargar y actualiza las estadísticas.
5. `purge` no borra CVs con escaneos ni archivos referenciados.
6. Tests de backend y frontend en verde; sin textos fuera de `strings.ts`.

## Casos de prueba
Backend:
- `test_stats_empty`: todo a cero, con todas las claves.
- `test_stats_counts`: 3 escaneos (40, 60, 80) → media 60, mejor 80, `by_band` 1/1/1.
- `test_lineage_chain`: A ← B ← C; pedir el linaje de B devuelve A, B, C en orden.
- `test_lineage_single` y `test_lineage_404`.
- `test_delete_parent_keeps_children`: borrar A deja B con `parent_scan_id` nulo.
- `test_purge_orphans`: CV sin escaneos se borra junto a su archivo; uno con escaneos no.
- `test_purge_stray_files`: un archivo suelto en `uploads/` se borra y cuenta en `freed_bytes`.
- `test_stats_route_not_captured_by_id`: `GET /scans/stats` devuelve 200, no 404.

Frontend:
- Lista 3 filas desde MSW con insignias de banda correctas.
- Cambiar estado envía `PATCH {status:"applied"}`; con error 500 vuelve al valor anterior.
- Escribir en la búsqueda actualiza `?q=` tras el *debounce* y hace una sola petición.
- Paginación: `total=57`, página 2 → texto "Showing 21-40 of 57" y `offset=20`.
- Borrar la única fila de la página 3 navega a la página 2.
- Estado vacío sin escaneos y estado vacío con filtros.
- `LineageSparkline` con `[48, 66, 79]` genera 3 puntos y el `title` esperado.
