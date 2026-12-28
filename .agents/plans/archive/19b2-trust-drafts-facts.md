# Plan 19b2. Puerta de confianza, borradores antiguos y datos del usuario

Mismo agente que 19b. Depende de 19b y de 18c2.

## Archivos
```
backend/app/rewrite/trust.py                 # (editar)
backend/app/services/rewrite_store.py        # (editar) outdated_warnings
backend/app/services/rewrite_service.py      # (editar) solo si llama a outdated_warnings(row)
frontend/src/strings.ts                      # (editar) 2 textos de aviso
backend/tests/rewrite/test_trust_promoted.py         # (nuevo)
backend/tests/api/test_rewrite_promoted_outdated.py  # (nuevo)
```

## Puerta de confianza (`assess_trust`)
1. `no_experience_section`: pasa a bloquear solo si `model.experience` está vacío (un CV cuyo único historial está bajo un encabezado desconocido y fue promovido ya no se bloquea).
2. `experience_in_wrong_section` (`_wrong_section`): antes de contar rangos, quitar del cuerpo de cada sección los tramos de los spans con `section_overrides == "experience"`. Firma nueva `_wrong_section(doc, model)`. Si tras quitar lo promovido aún quedan ≥ 2 rangos y > 40 % del texto, sigue bloqueando (historial que no se pudo promover).
3. `entry_fields_unclear`: sin cambio de fórmula; las entradas promovidas cuentan igual (una promovida sin cargo o sin empresa suma).
4. Avisos nuevos (nunca bloqueos), añadir a `MSG`:
   - `experience_promoted`: "A job listed under a non-standard heading was treated as work experience." Si hay alguna entrada `promoted`.
   - `experience_not_promoted`: "A block that looks like a job was left out of work experience because it could not be read reliably." Si `model.promotion_skipped` no está vacío.
   Los códigos detallados `promote_skip_*` no salen por la API; solo en log (`rewrite_id=%s promote_skipped=%s`, códigos, sin texto del CV).
5. `no_skills_section`, `no_summary`, `no_education`: sin cambios (miran `doc.sections`).
Frontend: dos strings en `strings.ts` bajo el mapa de avisos existente; sin componentes nuevos. El aviso "Don't see a job?" de 18e se mantiene.

## Borradores antiguos (`rewrite_outdated` sin tocar `ENGINE_VERSION`)
`ENGINE_VERSION` no cambia, así que hoy un borrador viejo no se marcaría. Cambio: `outdated_warnings(row, model)` añade `rewrite_outdated` también si `model.model_version < config.MODEL_VERSION`. Actualizar todas las llamadas (`to_out`, `rewrite_service.py:365`); donde solo hay `row`, cargar el modelo con el `load` existente. Sin DDL ni migración.
Efecto: todo borrador anterior al plan 19 aparece una vez como desactualizado (igual que tras un cambio de taxonomía). Al regenerar se guarda el modelo nuevo y el aviso desaparece. Un borrador antiguo sigue abriéndose, revisándose y exportándose sin regenerar; simplemente no ofrece la entrada promovida en `entry_options` hasta regenerar.

## Datos del usuario al regenerar (18c2, sin cambios de código)
- Dato ligado a `e*` cuya entrada no cambió: mismo id y misma huella → se conserva.
- CV con dos secciones experience: los ids de la segunda cambian (`e1` → `e3`); la huella es idéntica y única → `revalidate_facts` reasigna el id. Si la huella no es única → `fact_dropped` (regla ya cerrada).
- Dato ligado a una entrada cuyo texto de cabecera ahora se lee distinto (p. ej. líneas que antes se colaban en la cabecera de la última entrada y ahora son un bloque promovido) → huella distinta → `fact_dropped`. Aceptado: el usuario vuelve a declararlo, ahora sobre la entrada correcta.
- Datos `needs_entry`: se conservan como hoy; el usuario ya puede elegir el empleo promovido.
- Copia entre borradores (`copy_facts_from`): misma revalidación; sin cambios.
- `user_facts.py:101` valida `eid in {e.id for e in model.experience}`: los ids `p*` pasan sin tocar nada. `entry_options` (18d) los lista en orden del documento.

## Tests
`test_trust_promoted.py`: CV con todo el historial bajo `CAREER HIGHLIGHTS` → `ok`, aviso `experience_promoted`, sin `no_experience_section`; CV con 3 bloques vetados que ocupan > 40 % → sigue `experience_in_wrong_section` + `experience_not_promoted`; promovida sin empresa cuenta en `entry_fields_unclear`; corpus actual → informe de confianza idéntico al de antes.
`test_rewrite_promoted_outdated.py`: fila con `model_json` sin `model_version` → `GET` devuelve `rewrite_outdated`; `POST /regenerate` → desaparece; con un dato sobre `e1` y CV sintético con bloque promovido → tras regenerar el dato sigue, `entry_options` incluye la entrada `p1`, y `POST` de un dato nuevo sobre `p1` devuelve 200 y aparece como viñeta `user_fact` dentro de esa entrada.

## Verificación
`cd backend && .venv/bin/pytest tests/rewrite tests/api -q && cd ../frontend && npm run typecheck && npm test -- --run`
