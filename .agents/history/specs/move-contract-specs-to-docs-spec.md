---
status: archived
archived_at: 2026-12-27
---

# Spec: reubicación de contratos `00..03` en `.agents/docs/specs/`

**Estado:** implementado, 2026-12-27.  
**Alcance:** mover únicamente los contratos permanentes (`00-overview.md`, `01-contracts-core.md`, `02-contracts-llm.md`, `03-contracts-rewrite.md`) desde `.agents/specs/` hacia `.agents/docs/specs/` y actualizar referencias, indexador y skills sin alterar la convención del proyecto. No modifica código de runtime ni requiere reconstrucción de Docker.

## 1. Convención resultante

| Directorio | Área en `context.db` | Propósito |
| --- | --- | --- |
| `.agents/docs/` | `docs` | Guías de usuario y referencia (`calibration.md`, `implications.md`, `llm-providers.md`, `resume-generation.md`). |
| `.agents/docs/specs/` | `specs` | Únicamente contratos técnicos permanentes y arquitectura viva (`00-overview.md`, `01..03-contracts-*.md`). |
| `.agents/specs/` | `specs` | Propuestas de especificaciones de proyecto/features (`<topic>-spec.md`) y bitácoras activas (`<topic>-progress.md`), según [create-project-spec](../../skills/create-project-spec/SKILL.md). |
| `.agents/history/specs/` | `history` (`archived`) | Specs de features implementados o sustituidos y sus bitácoras cerradas, según [archive-spec](../../skills/archive-spec/SKILL.md). |

## 2. Cambios requeridos

### 2.1 Mover solo `00..03` y ajustar sus enlaces relativos internos
Mover desde `.agents/specs/` a `.agents/docs/specs/`:
- `00-overview.md`
- `01-contracts-core.md`
- `02-contracts-llm.md`
- `03-contracts-rewrite.md`

Conservar en `.agents/specs/` cualquier propuesta de feature spec activa (p. ej. `agent-skills-compatibility-spec.md` y este mismo spec).

Al bajar un nivel de profundidad (`.agents/specs/` → `.agents/docs/specs/`), actualizar los enlaces relativos hacia directorios hermanos de `.agents/`:
- `.agents/docs/specs/00-overview.md`: `../decisions/INDEX.md` → `../../decisions/INDEX.md` (los enlaces hermanos `01..03-contracts-*.md` permanecen iguales).
- `.agents/docs/specs/02-contracts-llm.md`: `../runbooks/llm-debug.md` → `../../runbooks/llm-debug.md`.
- `.agents/docs/specs/03-contracts-rewrite.md`: `../decisions/16..19-*.md` → `../../decisions/16..19-*.md`.

### 2.2 Indexador de contexto (`scripts/build_context_index.py`)
1. En `SCAN_AREAS`, indexar ambas rutas de `specs` **antes** que `.agents/docs` para que `_collect_files()` (que deduplica por primer match en `seen`) clasifique `.agents/docs/specs/*.md` bajo `area = 'specs'` y no bajo `area = 'docs'`:
   ```python
   ("specs", ".agents/docs/specs", "*.md"),
   ("specs", ".agents/specs", "*.md"),
   ("docs", ".agents/docs", "*.md"),
   ```
2. Mantener el guardrail #5 en `run_checks()` únicamente para prohibir `docs/specs/` en la raíz del repositorio (no prohibir `.agents/specs/`, ya que sigue alojando specs de proyecto/features).

### 2.3 Referencias en contexto, índice histórico y skills
- `context.md`: actualizar los 4 enlaces de `.agents/specs/00..03-*.md` a `.agents/docs/specs/00..03-*.md` (manteniendo el presupuesto <= 70 líneas / 4500 bytes).
- `.agents/README.md`: actualizar en la tabla de capas las rutas de `00-overview.md` y `01..03-contracts-*.md` a `docs/specs/...`, documentar la separación entre `docs/specs/` (contratos `00..03`) y `specs/` (specs activos de features), y actualizar la regla #1 a `docs/specs/01–03` (respetando presupuesto <= 60 líneas / 2500 bytes).
- `.agents/history/INDEX.md`: actualizar `../specs/00-overview.md` → `../docs/specs/00-overview.md`.
- `.agents/history/research/research-rea.md`: actualizar `../../specs/01-contracts-core.md` → `../../docs/specs/01-contracts-core.md`.
- `.agents/skills/archive-spec/SKILL.md`: actualizar `.agents/specs/01..03-*.md` → `.agents/docs/specs/01..03-*.md` y `# replaced_by: .agents/docs/specs/01-...md`.
- `.agents/skills/project-context/SKILL.md`: mencionar tanto `.agents/docs/specs/` (contratos) como `.agents/specs/` (specs de features) en L2.

## 3. Criterios de aceptación y verificación

1. `backend/.venv/bin/python scripts/build_context_index.py --check` finaliza con código `0`, 0 enlaces rotos y todos los presupuestos dentro del límite.
2. En `.agents/context/context.db`, la consulta:
   ```sql
   SELECT area, path, status FROM files WHERE area IN ('specs', 'docs') ORDER BY area, path;
   ```
   muestra:
   - `area = 'docs'`: exactamente los 4 archivos en `.agents/docs/*.md`.
   - `area = 'specs'`: los 4 contratos en `.agents/docs/specs/00..03-*.md` y los feature specs activos en `.agents/specs/*.md`, sin duplicados.
3. Ninguna referencia activa en `context.md`, `.agents/README.md`, `.agents/history/INDEX.md` o `.agents/skills/` apunta a `.agents/specs/00..03-*.md`.
4. Una vez implementada esta migración, archivar este spec con `archive-spec` en `.agents/history/specs/`.
