---
status: archived
updated: 2026-12-27
scope: plans-archive
---

# Índice histórico de planes (`.agents/plans/`)

Los planes se organizan por ciclo de vida sin modificar su contenido original:

- `active/`: planes en curso.
- `archive/`: planes completados e históricos.
- `superseded/`: planes reemplazados por versiones divididas o más recientes.
- `optional/`: variantes opcionales no implementadas.

Para reglas vigentes y vinculantes, consulta [`../../decisions/INDEX.md`](../../decisions/INDEX.md).

## Grupos de planes archivados

| Grupo | Rango | Resumen |
| --- | --- | --- |
| MVP | `01`–`10`, `12` | Scaffolding, API/DB del backend, parsing, NLP/keywords, matching/scoring, checks de ATS, shell/reporte del frontend, historial, e2e/golden, Docker/desarrollo local. |
| LLM opcional | `11`, `13a`–`15b` | Hook, core/adaptadores/secretos/API de seguridad, UI de configuración, indicador en reporte, CLI/Docker, tests/docs. |
| Rewrite determinista + LLM | `16a`–`16g` | Prerrequisitos, modelo de CV/grounding, modelo de implicaciones/seed, checker, engine, API/exportación, hechos del usuario, privacidad LLM, UI de revisión, tests/docs. |
| Location, palabras, páginas y recomendaciones | `17a`–`17f` | Ubicación, conteo de palabras, páginas y recomendaciones. |
| Confirmar skills faltantes con experiencia | `18a`–`18f` | Confirmación de skills faltantes con experiencia. Supersedido: [`../superseded/18-confirm-missing-skills.md`](../superseded/18-confirm-missing-skills.md). |
| Promoción de empleos fuera de Experience | `19a`–`19d` | Promoción de empleos fuera de Experience. Supersedido: [`../superseded/19-parser-experience-in-other-sections.md`](../superseded/19-parser-experience-in-other-sections.md). Opcional no implementado: [`../optional/19e-optional-parser-level-variant.md`](../optional/19e-optional-parser-level-variant.md). |
