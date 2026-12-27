# Context Index (v2)

Índice SQLite generado para navegar el repositorio antes de abrir archivos completos.

## Generar y verificar

```bash
backend/.venv/bin/python scripts/build_context_index.py
backend/.venv/bin/python scripts/build_context_index.py --check
backend/.venv/bin/python scripts/build_context_index.py --check --warn-only
```

- `--check`: valida presupuestos, rutas de `topics.json`, links relativos, frases efímeras en `context.md`, cobertura de `.agents/history/INDEX.md` y ausencia de `docs/specs/`.
- `--warn-only`: imprime `CONTEXT CHECK WARN:` y devuelve exit code `0`.

## Esquema v2 (`context.db`)

- `meta(key, value)`: metadatos (`schema_version`, `generated_at`, contadores, duración).
- `files(id, area, path, kind, lines, bytes, est_tokens, status, is_test, summary)`: `area = 'history'` guarda specs/research archivados (`status = 'archived'`).
- `symbols(id, file_id, name, kind)`: clases, funciones, exports y rutas FastAPI.
- `topics(id, name, description, files)`: temas curados desde `topics.json`.
- `decisions(id, code, path, status, updated, title, summary)`: ADRs de `.agents/decisions/`.
- `search_idx` (FTS5): búsqueda unificada sobre `file`, `topic` y `decision`.

## Consultas útiles

```sql
-- Búsqueda full-text (archivos, temas y decisiones)
SELECT entity_type, ref, title FROM search_idx WHERE search_idx MATCH 'rewrite export' LIMIT 20;

-- Archivos de producción por área (sin tests)
SELECT path, lines, summary FROM files WHERE area = 'backend' AND is_test = 0 AND status = 'active';

-- Decisiones aceptadas
SELECT code, updated, title, path FROM decisions WHERE status = 'accepted' ORDER BY code;

-- Rutas FastAPI registradas
SELECT f.path, s.name FROM symbols s JOIN files f ON f.id = s.file_id WHERE s.kind = 'route';

-- Símbolos de un módulo concreto
SELECT s.kind, s.name FROM symbols s JOIN files f ON f.id = s.file_id WHERE f.path = 'backend/app/rewrite/engine.py';

-- Estadísticas del último build
SELECT key, value FROM meta ORDER BY key;
```
