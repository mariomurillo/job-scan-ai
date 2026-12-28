---
status: accepted
updated: 2026-12-22
scope: rewrite-core
---

# Decisión 16 — Núcleo de reescritura (Rewrite Core)

Decisiones cerradas del plan 16. Vinculantes para `backend/app/rewrite/` y exportación.

1. **Alias de plataformas Git (16a2 D5)**: `GitHub`/`GitLab`/`Bitbucket` -> `Git` permanece en `resume_credit_aliases` (alias solo del lado del CV, **no** es una implicación).
2. **Orden estructural**: nunca reordenar secciones ni entradas de experiencia. Los *bullets* dentro de una entrada y las skills dentro de su grupo sí pueden reordenarse (cambios rechazables individualmente).
3. **Educación**: `applicable=false` cuando la JD no exige título es válido. Puntuar `bachelor`/`associate` **solo** cuando la JD lo requiere explícitamente.
4. **Implicaciones en informes**: no se muestran en `ScanReport` normal; `implied` existe únicamente dentro del generador de rewrite.
5. **Implicaciones `likely`**: desactivadas por defecto (solo se aplican `strong`). Activarlas es una opción explícita del usuario.
6. **Nuevos canónicos (16b4)**: se aceptó una segunda regeneración de goldens para `nlp/data/VERSION` sin incrementar `ENGINE_VERSION`.
7. **Formato, seguridad y edición**:
   - CV generado únicamente en inglés y tamaño A4 por defecto.
   - Exportación DOCX/TXT/MD/PDF (`reportlab` es extra opcional; devuelve HTTP 501 si no está instalado).
   - Sin edición de texto libre: solo aceptar o rechazar cambios propuestos.
   - Validador *fail-closed*: bloquea exportación/cambios que no pasen verificación determinista.
   - Nunca commitear CVs reales de usuarios.
