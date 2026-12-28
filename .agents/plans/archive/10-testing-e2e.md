# Plan 10. Integración, pruebas de extremo a extremo y calidad

## Objetivo
Verificar que los planes 02 a 09 funcionan juntos: retirar los stubs restantes, añadir un corpus de referencia ("golden"), pruebas e2e con Playwright, cobertura y un script de CI local.

## Prerrequisitos
Planes 02 a 09 terminados. Cada plan ya trae sus pruebas unitarias; este plan no las duplica.

## Archivos
```
backend/tests/
├── golden/
│   ├── cases/<case_id>/resume.txt      # o resume.pdf / resume.docx generados
│   ├── cases/<case_id>/job.txt
│   ├── cases/<case_id>/expected.json
│   ├── build_golden_files.py           # genera los PDF/DOCX con reportlab / python-docx
│   └── test_golden.py
├── integration/
│   ├── test_pipeline.py                # parse → analyze → match → checks → rate, sin HTTP
│   ├── test_api_flow.py                # flujo HTTP completo con archivos reales
│   └── test_no_network.py
└── perf/test_perf.py
e2e/
├── package.json                        # @playwright/test
├── playwright.config.ts                # webServer: backend + frontend; baseURL http://127.0.0.1:5173
├── fixtures/                           # copia de 2 casos golden
└── tests/
    ├── scan-flow.spec.ts
    ├── report.spec.ts
    ├── history.spec.ts
    └── errors.spec.ts
scripts/ci.sh                           # lint + typecheck + unit + golden + e2e
Makefile                                # (editar) objetivos e2e, ci, coverage
```

## Corpus golden
Seis casos escritos a mano, con personas y empresas ficticias (nunca CVs reales):

| case_id | Descripción | Expectativa principal |
|---|---|---|
| `strong_match_data_analyst` | CV texto muy alineado con el JD | `match_rate` 75 a 100, banda `high` |
| `weak_match_career_change` | CV de docente contra JD de backend | `match_rate` 0 a 35, banda `low` |
| `medium_match_pm` | Alineación parcial | 45 a 70 |
| `pdf_two_columns_table` | PDF de 2 columnas con una tabla | `formatting.columns` y `formatting.tables` en `warn` |
| `docx_header_contact` | DOCX con contacto en el encabezado | `formatting.header_footer` en `fail`, email detectado |
| `advanced_degree_required` | JD pide máster; CV con grado | `education` aplicable; check `warn` |

`expected.json`:
```json
{
  "match_rate_range": [75, 100],
  "band": "high",
  "must_match": ["sql", "python", "tableau"],
  "must_miss": ["snowflake"],
  "checks": {"searchability.job_title_match": "pass", "recruiter.word_count": "pass"},
  "applicable_components": ["hard_skills", "job_title", "soft_skills", "other_keywords"]
}
```
`test_golden.py` se parametriza por caso y comprueba rango, banda, skills, estados de checks y componentes aplicables. Se usan rangos y no valores exactos para tolerar ajustes de taxonomía; además se guarda una instantánea exacta en `expected.snapshot.json`, que solo se regenera con `pytest --update-golden`, para detectar cambios no intencionados.

## Pruebas de integración (backend)
- `test_pipeline.py`: para cada caso, el `ScanReport` valida contra el esquema; todos los spans cumplen `0 <= start < end <= len(text)`; `group_summary` coincide con los conteos reales; ejecutar dos veces da reportes iguales salvo `id` y fechas.
- Invariante de exclusión: excluir todos los skills no coincidentes no baja el `match_rate`.
- `test_api_flow.py`: subir `resume.pdf` → crear escaneo → `GET` → `PATCH` exclusión → `PATCH` estado → listar → borrar CV → el escaneo ya no existe y el archivo tampoco.
- `test_no_network.py`: parchear `socket.socket.connect` para que lance si el destino no es `127.0.0.1`/`testserver` y ejecutar el flujo completo.
- `test_perf.py`: mediana de 5 ejecuciones del pipeline para el caso PDF menor que 2 s; solo `analyze_job + match_skills + compute_match_rate` menor que 300 ms. Marcado `@pytest.mark.perf`, fuera de la ejecución por defecto.
- Verificar que no queda ningún `# STUB:` en `backend/app` (`grep` dentro de un test).

## Pruebas e2e (Playwright, Chromium)
`playwright.config.ts` arranca el backend con `RESUMATCH_DATA_DIR` apuntando a un directorio temporal y el frontend sin mocks.
- `scan-flow.spec.ts`: pegar CV y JD del caso fuerte → "Scan" → URL `/scans/<uuid>` → medidor visible con valor >= 75. Variante con subida de `resume.pdf`.
- `report.spec.ts`: excluir un skill faltante → el valor del medidor es mayor o igual que antes y la fila queda tachada; restaurar → vuelve al valor original. Abrir el panel de contexto de un skill coincidente → al menos un `<mark>` visible. Tras recargar, la exclusión persiste.
- `history.spec.ts`: tras 2 escaneos, `/history` muestra 2 filas; cambiar estado a "Applied" y recargar → persiste; "Rescan" precarga el JD; borrar → queda 1 fila.
- `errors.spec.ts`: subir un `.txt` renombrado a `.pdf` → mensaje de tipo no soportado; JD de 20 caracteres → botón deshabilitado; `/scans/does-not-exist` → "Scan not found".
- Accesibilidad: `@axe-core/playwright` en ScanPage, ReportPage e HistoryPage sin infracciones `serious` ni `critical`.

## Cobertura y calidad
| Área | Umbral |
|---|---|
| `backend/app/scoring`, `backend/app/checks`, `backend/app/nlp` | 90 % de líneas |
| `backend/app` global | 85 % |
| `frontend/src` (sin `mocks/`) | 75 % |

`scripts/ci.sh` (con `set -euo pipefail`): `ruff check`, `ruff format --check`, `mypy app`, `pytest --cov` con umbrales, `npm run lint`, `npm run typecheck`, `npm test -- --coverage`, `npm run build`, y Playwright. Devuelve distinto de cero ante cualquier fallo. No se configura CI remoto en el MVP; se deja `.github/workflows/ci.yml` solo si el usuario lo pide.

## Criterios de aceptación
1. `make ci` pasa en una máquina limpia tras `make setup` (más `npx playwright install chromium`).
2. Los 6 casos golden pasan y existen sus instantáneas.
3. No queda ningún stub; `test_no_network` pasa.
4. Los umbrales de cobertura se cumplen y se comprueban automáticamente.
5. `docker compose up --build` seguido de la suite e2e con `E2E_BASE_URL=http://127.0.0.1:5173` pasa.
6. Se añade a `README.md` de la raíz una sección "Testing" con los comandos.

## Entregable adicional
`docs/calibration.md` (único archivo de documentación permitido en este plan): tabla con el `match_rate` obtenido en cada caso golden, y recomendaciones de ajuste de `weights.py` si algún caso cae fuera del rango. Si hay que cambiar pesos, se hace en `weights.py`, se actualiza `plans/05` y se regeneran las instantáneas en el mismo cambio.
