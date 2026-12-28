# Plan 05. Motor de coincidencia y match rate

## Objetivo
Implementar `match_skills` y `compute_match_rate` (`specs/01-contracts.md` secciones 4, 6 y 7).

## Prerrequisitos
Plan 01. Usa `count_term` del plan 04 (mientras no exista, inyectar un *fake* en los tests) y lee dos `CheckResult` del plan 06 por `id`.

## Archivos
```
backend/app/scoring/
├── __init__.py      # API pública (reemplaza el stub)
├── weights.py       # constantes, único lugar con números
├── matcher.py       # match_skills
└── rate.py          # compute_match_rate
backend/tests/scoring/
```

## weights.py
```python
ENGINE_VERSION = "1.0.0"
COMPONENT_WEIGHTS = {            # suma 1.0
    "hard_skills": 0.50,
    "job_title": 0.15,
    "education": 0.10,
    "soft_skills": 0.15,
    "other_keywords": 0.10,
}
FREQUENCY_BONUS = 0.25           # parte del crédito ligada a la frecuencia
FREQUENCY_CAP = 3                # apariciones en el CV que saturan el bonus
STEM_MATCH_FACTOR = 0.85         # crédito de una coincidencia solo por raíz
BANDS = [(75, "high"), (50, "medium"), (0, "low")]
```
Justificación: respeta el orden público de Jobscan (hard skills > educación, cuando aplica > título > soft skills > otras). La educación pesa menos en bruto que el título, pero solo entra cuando el JD pide grado avanzado y entonces es binaria, por lo que su efecto marginal es alto. Los valores son ajustables.

## match_skills(job, resume, excluded)
Para cada `JobSkill s` en `job.skills`, en el mismo orden:
1. `spans = count_term(resume.text, s)`; `resume_count = len(spans)`.
2. `match_type`: `"exact"` si algún span es exacto; `"stem"` si solo hay coincidencias por raíz; `"none"` si no hay.
3. `matched = resume_count > 0`.
4. Crédito:
   ```
   base   = 0 si no matched; 1.0 si exact; STEM_MATCH_FACTOR si stem
   target = min(s.jd_count, FREQUENCY_CAP)
   freq   = min(resume_count, target) / target
   credit = base * ((1 - FREQUENCY_BONUS) + FREQUENCY_BONUS * freq)
   ```
   Ejemplos: JD 4 veces, CV 1 vez, exacto → `0.75 + 0.25 * 1/3 = 0.8333`. JD 1 vez, CV 1 vez → `1.0`. Solo raíz, JD 1, CV 1 → `0.85`.
5. `excluded = s.canonical in excluded`. Un skill excluido conserva sus conteos, pero no participa en la puntuación.
6. Redondear `credit` a 4 decimales.

## compute_match_rate(skills, checks, job)
Componentes (cada uno con `score` en `[0,1]` y `applicable`):

| key | score | applicable |
|---|---|---|
| `hard_skills` | `Σ importance·credit / Σ importance` sobre skills `hard` no excluidos | hay al menos un skill hard no excluido |
| `soft_skills` | igual sobre `soft` | hay al menos uno |
| `other_keywords` | igual sobre `other` | hay al menos uno |
| `job_title` | del check `searchability.job_title_match`: `pass` → 1.0, `warn` → 0.5, `fail` → 0.0 | el check existe y su `status != "info"` |
| `education` | del check `searchability.education_match`: `pass` → 1.0, `warn` → 0.5, `fail` → 0.0 | `job.education.required_level in ("master","doctorate")` y el check existe con `status != "info"` |

Fórmula:
```
W          = Σ weight de componentes applicable
match_rate = round_half_up(100 * Σ(weight·score de applicable) / W)     si W > 0
match_rate = 0                                                           si W == 0
```
- Renormalizar entre aplicables evita penalizar por datos que el JD no trae.
- `round_half_up`: `int(x + 0.5)`. Acotar a `[0, 100]`.
- `band` según `BANDS`.
- `ScoreBreakdown.components` trae siempre los 5, en el orden de `COMPONENT_WEIGHTS`, con `score` redondeado a 4 decimales y `score = 0.0` si no aplica. `taxonomy_version` se lee de `app/nlp/data/VERSION`.
- Los checks `recruiter.*` y `formatting.*` **nunca** afectan el resultado.

### Ejemplo completo
Hard: A (imp 1.0, credit 1.0), B (imp 0.8, credit 0), C (imp 0.6, credit 0.8333) → `(1.0 + 0 + 0.5) / 2.4 = 0.625`.
Soft: `0.75`. Other: `0.60`. Título `fail` → 0. Educación no aplica.
`W = 0.90`; suma = `0.5·0.625 + 0.15·0 + 0.15·0.75 + 0.10·0.60 = 0.485`; `100·0.485/0.90 = 53.9` → **54**, `medium`.

## Propiedades que deben cumplirse
1. Monotonía: añadir al CV un skill que faltaba nunca baja el match rate.
2. Excluir un skill no coincidente nunca baja el match rate; excluir uno con `credit == 1` nunca lo sube.
3. CV que contiene literalmente el JD completo, con título y educación en `pass` → 100.
4. Sin skills y sin checks aplicables → 0, `low`, sin excepción.
5. Determinismo e independencia del orden de `checks`.

## Criterios de aceptación
- El ejemplo completo de arriba da 54.
- Las 5 propiedades tienen test (1 y 2 con `hypothesis`).
- `mypy --strict` limpio; ningún número mágico fuera de `weights.py`.
- `match_skills` + `compute_match_rate` con 60 skills tarda menos de 50 ms.

## Casos de prueba
- Tabla de crédito: `(jd, cv, tipo) → credit`: `(1,1,exact)→1.0`, `(4,1,exact)→0.8333`, `(4,3,exact)→1.0`, `(2,5,exact)→1.0`, `(1,1,stem)→0.85`, `(3,0,none)→0.0`.
- Solo hard skills aplicables, todos con crédito 1 → 100.
- Educación: JD pide `master`, check `fail` → el componente aplica con 0 y baja el resultado; JD pide `bachelor` → `applicable == False`.
- Título con `status == "info"` → no aplica y los demás pesos se renormalizan.
- Exclusión: en el ejemplo, excluir B → hard `1.5/1.6 = 0.9375` → `(0.46875 + 0.1125 + 0.06)/0.9 = 71.25` → 71.
- Límites de banda: 49 → `low`, 50 → `medium`, 74 → `medium`, 75 → `high`.
- Redondeo: 74.5 → 75.
