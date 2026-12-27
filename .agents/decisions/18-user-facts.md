---
status: accepted
updated: 2026-12-25
scope: user-facts
---

# Decisión 18 — Hechos del usuario (User Facts)

Decisiones cerradas del plan 18 sobre atestación de skills en rewrite.

1. **Vínculo con experiencia**: las *hard skills* ausentes del CV pueden atestiguarse vinculadas a 1–3 `entry_ids` de experiencia. Cambio incompatible respecto a `entry_id` únicamente en `UserFactIn`/`UserFact`; `DraftItem.entry_id` y `SourceSpan.entry_id` no cambian. Sin DDL (`rewrites.user_facts_json`); `ENGINE_VERSION` y goldens intactos.
2. **Categorías confirmables**:
   - *Soft skills*: confirmables **solo** como bullet.
   - Keywords `other`: **no** confirmables.
   - No se imprime la experiencia junto a la skill dentro de la sección de skills.
   - Las skills `implied` siguen siendo confirmables.
3. **Skills extraídas por IA**: confirmables como `skills` aplicando filtro de visualización segura R1: las skills con versión (p. ej. `Java 17`) **no** son confirmables; formas compactas (`s3`, `k8s`, `oauth2`) **sí** son confirmables.
4. **Persistencia y logs**: `fact_eligible` se mantiene como `len(allowed_targets) > 0`. `aliases` no se persiste (se recalcula desde `job`). `canonical` sí se mantiene en logs; los enunciados (*statements*) nunca entran en logs ni en el LLM.
5. **Legado y duplicados**: los hechos legacy sin entrada se conservan con `needs_entry` (no se copian al borrador). Duplicados y legacy soft-in-skills se muestran en borrador pero se descartan al copiar.
6. **Regeneración**: si una entrada se movió pero su huella (*fingerprint*) es idéntica y única, se remapea el `id` y se conserva el hecho; si la entrada cambió o es ambigua, se descarta con `fact_dropped`.
