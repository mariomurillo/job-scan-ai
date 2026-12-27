# Plan 18b. Qué skills se pueden confirmar: `allowed_targets`, `is_confirmable` y filtro R1

## Objetivo
Una única función decide si un skill faltante se puede confirmar y con qué destino. Abre la puerta a los `JobSkill` que extrajo la IA en el escaneo, con un filtro que impide que un texto elegido por la IA llegue al CV si parece una afirmación (años, nivel, grado, empresa, contacto).

## Depende de
18a. Sigue 18b2 (mismo agente: comparten `user_facts.py`).

## Archivos
```
backend/app/rewrite/confirmable.py              # (nuevo) safe_display, job_skill, allowed_targets, is_confirmable
backend/app/llm/merge.py                        # (editar) renombrar _spans -> spans (público); alias _spans = spans
backend/tests/rewrite/test_confirmable.py       # (nuevo)
backend/tests/rewrite/test_confirmable_adversarial.py   # (nuevo)
backend/tests/rewrite/ai_job_helpers.py         # (nuevo) JD sintético + merge_llm_skills con ExtractedSkill a mano
```
`user_facts.py` no se toca aquí (lo hace 18b2). Archivo nuevo para no pasar de ~120 líneas por módulo.

## Contrato (puro, sin BD ni red)
```python
Target = Literal["skills", "bullet"]
def job_skill(job: JobAnalysis, canonical: str) -> JobSkill | None          # búsqueda exacta por canonical
def safe_display(skill: JobSkill, job: JobAnalysis) -> bool
def allowed_targets(canonical: str, job: JobAnalysis, base: ResumeDraft,
                    model: ResumeModel, confirmed: Collection[str]) -> list[Target]
def is_confirmable(...mismos args...) -> bool        # == bool(allowed_targets(...))
```
`base` es el borrador generado SIN datos del usuario (como hoy en `rewrite_facts.py:29`). `confirmed` son los canónicos ya confirmados.

### `allowed_targets` devuelve `[]` si falla cualquiera, en este orden
1. `canonical` está en `{g.canonical for g in base.gaps} | {i.canonical for i in base.implied}`. Los **implicados siguen siendo confirmables** (decisión cerrada; no romper 16c2). Los excluidos por el usuario ya no están en `gaps` (`gaps.py:18`).
2. `job_skill(job, canonical)` existe y su `category` es `hard` o `soft`. Fuera: `other`, el gap `job_title` (`category="title"`, `headline.py:30`) y cualquier canónico que ya no esté en el JD analizado.
3. `canonical not in confirmed`.
4. `safe_display(skill, job)`.
5. `model.experience` no está vacío (la experiencia es obligatoria).
Si pasa: `soft` → `["bullet"]`; `hard` → `["skills", "bullet"]`, quitando `"skills"` si `base.items` no tiene ningún ítem con `role == "skill"` (CV sin sección de skills).
El canónico se compara tal cual (sin `lower()` ni `strip()`): el cliente envía el que recibió en `GapOut`.

### `safe_display` (R1)
Devuelve `True` sin más si el skill es de la taxonomía: `canonical in load_taxonomy().skills` y `skill.display == taxonomy.skills[canonical].display`. Para el resto (skills de IA), `d = skill.display` debe cumplir TODO:
1. `2 <= len(d) <= 40`, `d == squash(d)`, sin `\n`, `\r`, `\t`.
2. Ningún carácter de categoría Unicode `Cc`/`Cf`; `hidden_chars(d)` y `mixed_script_words(d)` vacíos (`rewrite/normalize.py`).
3. Solo letras, dígitos, espacio y `+ # . / - & '`. Ningún otro signo (ni `()`, `:`, `,`, `@`, `%`, `$`).
4. Empieza por letra o dígito; contiene al menos 2 letras; como mucho 5 palabras.
5. `find_dates(d)` vacío, `extract_facts(d).degrees` vacío, `_CONTACT.search(d)` es `None` (mover `_CONTACT` a `confirmable.py` y reimportarlo en `user_facts.py` en 18b2).
6. Ninguna palabra (`words(d)`, en minúsculas) está en `CLAIM_WORDS` (`check_facts.py:42`) ni en `LEVEL_WORDS = {senior, junior, lead, principal, staff, expert, advanced, intermediate, beginner, entry, level, mid, preferred, required, must, plus, bonus, nice, fluent, native, certified, degree, bachelor, bachelors, master, masters, phd, mba, minimum, least, salary, remote, hybrid, onsite, visa}`.
7. Sin cantidades ni versiones: no casa `(?<![\w.])\d+(?![\w.])` (número suelto), `\d\s*\+`, `\d+\.\d+`, `\bv\d`. Sí se admiten letras y dígitos pegados (`s3`, `k8s`, `oauth2`).
8. No todas sus palabras son stopwords de la taxonomía.
9. `d.casefold()` no es igual ni contiene como palabra completa a `job.company` (si no es `None`), y no es igual a `job.job_title`.
10. Se recalcula la aparición literal: `spans(job.text, d)` no vacío (no se cree al `jd_spans` guardado).
No lanza nunca: cualquier excepción interna → `False` (cierra en fallo).

## Tests
Unitarios (`test_confirmable.py`), con `ai_job_helpers` (JD sintético tipo "Backend Engineer at Acme Corp ... JPA/Hibernate, query optimization, code-quality practices, knowledge sharing"):
- taxonomía hard en gaps → ambos destinos; soft → solo `bullet`; `other` → `[]`; `job_title` → `[]`.
- skill de IA hard (`JPA/Hibernate`, `query optimization`, `code-quality practices`) → confirmable; de IA soft → `["bullet"]`.
- implicado (no gap) → confirmable; ya confirmado → `[]`; excluido → `[]`; canónico inexistente → `[]`.
- CV sin sección de skills → hard solo `["bullet"]`; modelo sin experiencia → `[]`.
- `is_confirmable == bool(allowed_targets)` (propiedad sobre todos los skills del JD).
- todos los `display` de la taxonomía dan `safe_display == True`.
Adversarios (`test_confirmable_adversarial.py`), parametrizado; cada `display` aparece literal en un JD inyectado y pasa `merge_llm_skills`, pero NO es confirmable: `10 years experience`, `5+ years`, `Senior level`, `MBA preferred`, `Bachelor's degree`, `Acme Corp`, el título del puesto, `Python 3.12`, `Java 17`, `v2 API`, `team of 12`, `jane@example.com`, `www.example.com`, `Jan 2020`, `2019-2023`, `proven leader`, `strong`, `the and of`, texto con `\u200b`, con una letra cirílica homoglifa, con `\n` en medio, 41 caracteres, `(AWS)`, `AWS, GCP`.
Contraste: `k8s`, `S3 buckets`, `CI/CD pipelines`, `C#`, `Node.js tooling` (sintéticos, fuera de taxonomía) SÍ pasan.

## Criterios de aceptación
1. Con el fixture sintético de IA (12 gaps: 7 hard y 2 soft confirmables, 3 `other`), `is_confirmable` es `True` exactamente para 9.
2. Ningún caso adversario devuelve destinos.
3. `make ci` pasa; nada de producción llama todavía a `confirmable.py` (lo conecta 18b2).

## Privacidad, versión
Sin logs nuevos. `ENGINE_VERSION` y goldens: sin cambio (`merge.py` solo renombra).

## Fuera de alcance
Validación del `statement` (18b2); exponer `allowed_targets` por la API (18d).
