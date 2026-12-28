---
status: accepted
updated: 2026-12-24
scope: rewrite-layout
---

# Decisión 17 — Ubicación, longitud y páginas

Decisiones cerradas del plan 17. Afectan únicamente al generador de rewrite.

1. **Alcance**: solo cambia el generador; el motor de scan, `ENGINE_VERSION` y los goldens de scan no se tocan.
2. **Ubicación (`user_contact`)**:
   - Único campo de contacto attestable: ciudad + estado de 2 letras o país de lista cerrada (sin calle, código postal ni texto libre).
   - Máximo 1 por borrador si el CV no tiene dirección.
   - Guardado en `rewrites.user_location_json`; nunca se envía al LLM.
   - Email, teléfono y LinkedIn siguen sin ser attestables (`cannot_fix`).
3. **Longitud de palabras (400–1000)**:
   - Activo por defecto. Solo se recortan *bullets* sin skills de la JD y sin números, empezando por la entrada más antigua, manteniendo mínimo 2 bullets/entrada.
   - Cada recorte queda pendiente de revisión.
   - Nunca se eliminan entradas, cabeceras, educación, certificaciones, resumen, skills ni *user facts*. Por debajo de 400 palabras solo informa.
4. **Páginas (ajuste `<= 2` A4)**:
   - Estimador conservador por ancho de Helvetica validado contra PDF.
   - Primero compacta densidad `c_density` (10.5pt, márgenes 15mm; suelo 10pt / 12.7mm), rechazable.
   - Luego aplica el mismo recorte de bullets. Siempre etiquetado como estimación.
   - Si el rescan cuenta más páginas que la estimación, no tocar el parser (`xfail` documentado).
5. **Recomendaciones del informe**: `RewriteOut.report_items` cubre los 21 checks (`fixed`/`proposed`/`needs_input`/`cannot_fix`), verificados re-ejecutando cada check sobre el borrador.
