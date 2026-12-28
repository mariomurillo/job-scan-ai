---
status: accepted
updated: 2026-12-25
scope: rewrite-promotion
---

# Decisión 19 — Promoción de experiencia mal ubicada

Decisiones cerradas del plan 19. Aisladas exclusivamente en rewrite.

1. **Alcance (D1)**: vive **solo** en `backend/app/rewrite/`. No toca `parsing/`, `checks/`, `ENGINE_VERSION` ni goldens de scan. La variante `19e` a nivel de parser es opcional y **no** está implementada.
2. **Borradores obsoletos**: marcados con `rewrite_outdated` comparando `ResumeModel.model_version`.
3. **Ubicación e IDs**: el empleo promovido se queda en su posición original (regla 16.2) con ID `p*`; las entradas existentes conservan sus IDs.
4. **Exigencia de palabra clave en título (D2)**: **no** se exige palabra clave de título en layouts de una columna; **sí** se exige en layouts multicolumna.
5. **Secciones mixtas al exportar (D3)**: **no** se divide una sección mixta al exportar; el encabezado se renombra a `Experience` únicamente si la sección contiene solo empleos promovidos.
6. **Exclusiones (D4)**: **no** promover entradas bajo encabezados de voluntariado (*volunteer*) o proyectos (*projects*).
