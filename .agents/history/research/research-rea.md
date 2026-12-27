---
status: archived
updated: 2026-12-27
scope: research
---

# Archivo de investigación — Jobscan público y REA

Notas históricas de referencia. No constituyen contratos activos; ver [../../decisions/INDEX.md](../../decisions/INDEX.md) y [../../docs/specs/01-contracts-core.md](../../docs/specs/01-contracts-core.md).

## Hallazgos públicos sobre Jobscan
- Evaluador comercial orientado a compatibilidad ATS comparando CV frente a descripción de oferta (JD).
- Categorías típicas de análisis: *Searchability* (datos de contacto, título, formato, fecha, sección de experiencia), *Hard Skills*, *Soft Skills*, *Recruiter Tips* (longitud, resumen, resultados medibles, tono) y *Formatting*.
- En ResuMatch se implementa con heurísticas propias transparentes, sin copiar texto propietario, marca, algoritmos cerrados ni activos visuales.

## REA (`https://github.com/morluto/rea`)
- **Motivación**: evaluado como referencia externa para patrones de extracción y análisis de CVs/ofertas.
- **Estado**: **no ejecutado ni integrado** en el runtime de ResuMatch. Se descartó acoplarlo para mantener el motor local síncrono, determinista, auditado y libre de dependencias opacas.

## Glosario del dominio
| Término | Definición en ResuMatch |
| --- | --- |
| JD | *Job Description*: texto de la oferta contra el que se analiza el CV. |
| Scan | Ejecución síncrona del motor de parsing, NLP, checks y scoring (`ScanReport`). |
| Golden | Instantánea de regresión en `tests/golden/` para validar determinismo del motor. |
| `ENGINE_VERSION` | Versión semántica del motor de análisis expuesta en `/api/v1/health`. |
| Rewrite | Borrador determinista, auditable y *fail-closed* generado a partir de un scan. |
| User Fact | Hecho confirmado explícitamente por el usuario (skill vinculada a experiencia o ubicación); nunca enviado al LLM. |
| Implication (`strong`/`likely`) | Regla del generador de rewrite que deduce soporte técnico implícito (`likely` off por defecto). |
| Promotion | Reclasificación solo en rewrite de empleos mal ubicados en el CV (plan 19, ID `p*`). |
| `c_density` | Compactación tipográfica automática (10.5pt, márgenes 15mm) para ajustar el CV a `<= 2` páginas A4. |
| `R1` | Filtro de visualización segura que excluye skills IA con versión (p. ej. `Java 17`) de confirmación directa. |
| Fail-closed | Política por la que cualquier duda o inconsistencia en rewrite bloquea la inserción/exportación. |
| Dual consent | Par `consent` + `resume_consent` exigido antes de enviar texto de CV o JD a un LLM. |
