# Plan 17b. Recorte determinista para el rango de palabras

## Objetivo
El reporte avisa `recruiter.word_count` (ideal 400 a 1 000; `checks/recruiter.py`). Si el CV pasa de 1 000 palabras, el motor propone quitar viñetas concretas como cambios `drop` **pendientes** (uno por viñeta, cada uno rechazable). Si está por debajo de 400, lo dice con honestidad: no puede añadir contenido; solo el formulario de datos del usuario (16c2) lo hace.

## Prerrequisitos
16c, 16e. Independiente de 17a. 17c reutiliza este módulo.

## Archivos
```
backend/app/rewrite/config.py     # (editar) constantes de abajo
backend/app/rewrite/length.py     # (nuevo) plan_length(), measure()
backend/app/rewrite/condense.py   # (editar) pasa a delegar en length.py
backend/app/rewrite/engine.py     # (editar) paso de longitud
backend/app/rewrite/types.py      # (editar) RewriteOptions.fit_length, LengthInfo, RewriteResult.length
backend/app/rewrite/explain.py    # (editar) REASON_DROP_LENGTH, REASON_DROP_DUPLICATE_BULLET
backend/tests/rewrite/test_length.py  test_length_properties.py
```

## Constantes (`config.py`)
`WORDS_MIN = 400`, `WORDS_MAX = 1000` (importar los mismos números que usa el check: extraerlos en `checks/recruiter.py` como `WORDS_IDEAL = (400, 1000)` sin cambiar comportamiento), `PROTECTED_RECENT_ENTRIES = 2`, `MIN_BULLETS_PER_ENTRY = 2`, `MAX_LENGTH_DROPS = 40`.

## Medida
`measure(text) = app.parsing.clean.count_words(text)`, el mismo contador que `doc.word_count`. "Antes" = `doc.word_count`. "Después" = `measure(render_text(draft, accepted_only=...))`. Así el número mostrado coincide con el que dará el check al re-escanear.

## Qué se puede quitar (y qué nunca)
Solo ítems `role == "bullet"` con `origin == "engine"` y `op in ("keep","reorder")`. **Nunca**: entradas completas, título/empresa/fechas/ubicación, educación, certificaciones, proyectos, resumen, skills, cabecera, datos del usuario (`user_fact`, `user_contact`), viñetas reescritas por LLM. `check_structure` ya lo impone (`forbidden_drop`, `missing_entry`).

## Algoritmo (`plan_length(b, weights, target_words) -> list[str]`)
Se ejecuta el último, tras resumen e implicaciones, si `opts.fit_length` y `measure(borrador con todo aplicado) > target_words` (`WORDS_MAX`).
1. **Duplicados exactos**: viñetas cuyo `squash(text).casefold()` ya apareció antes en el documento; se quita la posterior. Razón `REASON_DROP_DUPLICATE_BULLET`.
2. **Candidatas por relevancia**: viñetas con `bullet_relevance(text, weights) == 0` (ningún skill del JD con coincidencia exacta y ningún dígito; `relevance.py`), que no sean ancla de una implicación aplicada (`AppliedImplication.anchor_spans`) ni fuente de una frase `compose_summary`/`surface`.
3. **Orden** de las candidatas: entradas de la más antigua a la más reciente (orden inverso de `model.experience`), saltando las `PROTECTED_RECENT_ENTRIES` primeras; dentro de la entrada, de la última viñeta a la primera; desempate por id. Si tras recorrerlas no se llega, segunda pasada sobre las entradas protegidas con la misma regla.
4. Se quita una a una y se para en cuanto `words <= target_words`, o si la entrada quedaría con menos de `MIN_BULLETS_PER_ENTRY` viñetas vivas (se salta esa viñeta), o al llegar a `MAX_LENGTH_DROPS`.
5. Cada baja: `it.op="drop"`, `decision="pending"`, `Change(op="drop", before=<texto>, sources=..., reason=REASON_DROP_LENGTH, decision="pending")`, span añadido a `dropped`.
`REASON_DROP_LENGTH = "No skill from the job posting and no figure here; removing it brings the resume closer to 400-1,000 words."`

Viñetas con skill del JD o con cifras **no se tocan jamás** aunque no se alcance el objetivo: no se fuerza. No hay `condense` de frases (acortar texto) en esta versión: el op existe y lo valida `_condense_ok`, pero acortar de forma determinista sin cambiar el sentido no es fiable.

## No dañar la estimación
Tras planificar, `estimate_scores` se calcula como siempre. Guarda: si `after_all` con las bajas < `after_all` sin ellas, se deshacen bajas en orden inverso hasta igualar (test de propiedad: `after_all(con) >= after_all(sin)`).

## Contrato
```python
class LengthInfo(BaseModel):
    words_before: int
    words_after_all: int        # todas las propuestas aplicadas
    words_after_accepted: int   # solo lo aceptado (se refresca en cada vista, como after_accepted)
    words_min: int = 400
    words_max: int = 1000
    status: Literal["in_range", "fixed", "partly_fixed", "too_long_unfixable", "too_short"]
    drop_change_ids: list[str] = []
```
`status`: `in_range` (ya estaba en rango); `fixed` (`after_all <= max`); `partly_fixed` (hay bajas pero no alcanza); `too_long_unfixable` (cero candidatas); `too_short` (`before < 400`, sin cambios). `RewriteOptions.fit_length: bool = True`; `condense` (antiguo) queda como alias aceptado: `condense=True` equivale a `fit_length=True`. `max_pages_hint` lo usa 17c.

## Criterios de aceptación
1. CV ≤ 1 000 palabras: borrador idéntico al actual (ningún `drop` nuevo).
2. CV de 1 300 palabras con relleno irrelevante: `status="fixed"`, `words_after_all <= 1000`, todas las bajas `pending`.
3. CV de 1 300 palabras donde toda viñeta nombra un skill del JD o una cifra: `too_long_unfixable`, cero bajas.
4. Rechazar una baja restaura la viñeta en su sitio y `words_after_accepted` sube.
5. Ninguna entrada pierde su cabecera ni queda con < 2 viñetas por culpa de este paso; `enforce_draft(complete=True)` pasa.
6. Determinista: dos ejecuciones dan los mismos ids y el mismo orden.

## Casos de prueba
Los 6 criterios; duplicados exactos; `MAX_LENGTH_DROPS`; CV de 300 palabras (`too_short`, sin cambios); viñeta ancla de implicación no candidata; dato del usuario nunca candidato; propiedad Hypothesis sobre `synth_resumes.py`: orden de entradas y secciones intacto, `after_all` no baja.
