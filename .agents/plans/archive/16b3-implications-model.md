# Plan 16b3. Modelo de implicaciones curadas entre skills

## Objetivo
Sustituir la regla de evidencia estricta ("solo alias exactos del mismo canónico") por un modelo **curado, versionado y auditable**: si el CV demuestra un skill A y un archivo de datos dice que A implica B, el término B que pide el JD puede mostrarse junto al trabajo con A y deja de ser una carencia. Nada se infiere por código, por `group` ni por LLM: **solo cuenta lo que está escrito en el archivo**. La semilla y su curación están en `16b4-implications-seed-curation.md`.

## Prerrequisitos
16b (usa `SourceFacts.skills`). Biblioteca pura. 16b2 consume este plan.

## Archivos
```
backend/app/nlp/data/implications.json     # datos (16b4)
backend/app/nlp/implications.py            # load_implications(), ImplicationGraph
backend/app/schemas/rewrite.py             # (editar) Implication, ImplicationHop, AppliedImplication
backend/app/rewrite/evidence.py            # find_evidence(): directa o implicada
backend/tests/nlp/test_implications_graph.py
backend/tests/rewrite/test_evidence.py
```

## Formato del archivo
```json
{"version": "2026.12-1",
 "family_pairs": [["programming","data"], ["programming","quality"], ["programming","devops"],
                  ["cloud","devops"], ["data","cloud"]],
 "relations": [
  {"from": "spring boot", "to": "spring", "kind": "implies", "tier": "strong", "why": "Spring Boot is built on the Spring Framework"},
  {"from": "kubernetes", "to": "docker", "kind": "related", "why": "Kubernetes can run other container runtimes"}]}
```
- `from` y `to` son `canonical` de `hard_skills.json`. Solo skills `hard`; las soft skills nunca participan.
- `kind`: `implies` (dirigida: usar A exige usar o conocer B) o `related` (suelen ir juntas; **nunca es evidencia**, solo sirve para que la sugerencia del gap diga "related to X in your resume").
- `tier` (solo en `implies`): `strong` (por definición: A está construido sobre B o es un caso de B) o `likely` (casi siempre cierto, con excepciones conocidas).
- `why`: frase en inglés, obligatoria, que se muestra al usuario.
- Familias: una relación solo es válida si `group(from) == group(to)` o el par está en `family_pairs`. Así no se implica entre familias sin relación (`finance` → `programming`).

## Qué puede hacer una implicación
Dado un skill B del JD sin evidencia directa y un skill A con evidencia **directa** (`exact`) en el CV:
1. **Carencias**: B no va a `gaps`; va a `implied` con su cadena (16b2).
2. **Mostrar B** en el borrador, solo en una de estas tres formas cerradas (`AppliedImplication.form`):
   - `skills_item`: B como elemento de la lista de skills, colocado justo después de A.
   - `inline_paren`: `A (B)` en la primera aparición de A dentro de una viñeta existente, p. ej. `Built services with Spring Boot (Java)`.
   - `summary_paren`: `A (B)` dentro de la frase de plantilla `Experienced with ...`.
   Como máximo una implicación por ítem; B aparece como máximo una vez en la lista de skills y una vez en viñetas (en la primera viñeta que contiene A, siguiendo el orden del CV).

## Qué no puede hacer nunca
- **Dirección**: de lo profundo a lo general, nunca al revés. `java` no implica `spring boot`; `sql` no implica `postgresql`; `git` no implica `github`.
- **Saltos**: `MAX_HOPS = 2`. Dos saltos solo si **ambos** son `strong` (`spring boot` → `spring` → `java`). Un salto `likely` no se encadena.
- **Origen**: el primer eslabón parte siempre de evidencia directa. Una implicación no parte de otra implicación fuera de la cadena, ni de un `UserFact` (16c2), ni de una coincidencia `stem`.
- **Contenido**: no genera años, versiones, niveles ni verbos. Prohibido `5 years of Java`, `Java 17`, `expert in Java`, `Developed in Java`. B solo aparece en las tres formas de arriba; en viñetas y resumen, siempre pegado a A en el mismo ítem.
- **Títulos y cabeceras**: B nunca entra en `headline`, `entry_title`, `entry_company`, educación ni certificaciones.
- `related` no hace nada de lo anterior.

## API
```python
class ImplicationHop(BaseModel):
    source: str; target: str; tier: Literal["strong","likely"]; why: str
class AppliedImplication(BaseModel):
    id: str                       # "i3"
    target: str                   # canónico B pedido por el JD
    chain: list[ImplicationHop]   # 1 o 2 saltos
    anchor: str                   # canónico A con evidencia directa
    anchor_spans: list[SpanId]    # tramos donde A aparece literal
    form: Literal["skills_item","inline_paren","summary_paren"]
    data_version: str
class Evidence(BaseModel):
    kind: Literal["direct","implied","none"]
    spans: list[SpanId]; chain: list[ImplicationHop] = []; anchor: str | None = None

class ImplicationGraph:
    def chains_to(self, target: str, have: set[str]) -> list[list[ImplicationHop]]: ...
def find_evidence(canonical: str, model: ResumeModel) -> Evidence: ...
```
`find_evidence`: directa si el canónico o un alias aparece con `match_type == "exact"`. Si no, busca cadenas válidas hacia el canónico desde los skills directos y elige de forma determinista: menos saltos, luego `strong` antes que `likely`, luego el ancla que aparece antes en el CV, luego orden alfabético. Las keywords `other` (sin canónico) no tienen implicaciones.

## Carga y validación (`implications.py`), cierre en fallo
`load_implications()` valida al importar y lanza `ImplicationDataError` si: un id no existe en la taxonomía; hay un par `(from, to)` duplicado o presente con dos `kind`; `from == to`; existe la relación inversa `implies` (A→B y B→A); hay un ciclo de cualquier longitud en `implies`; falta `tier` o `why`; el par de grupos no está permitido. Con el archivo inválido o ausente, `find_evidence` devuelve solo evidencia directa y el arranque registra `implications_disabled` (el generador sigue funcionando en modo estricto).

## Puntuación
El **match rate del escaneo no cambia**: un skill implicado no da crédito en `scoring/`. La mejora llega cuando el usuario acepta el cambio, B aparece literalmente en el CV generado y este se re-escanea. Así el número sigue significando "lo que un ATS vería en el texto".

## Criterios de aceptación
1. `spring boot` en el CV y `java` en el JD → `implied`, cadena de 2 saltos `strong`. Solo `java` en el CV y `spring boot` en el JD → `none`.
2. Cadena de 3 saltos, o de 2 con un `likely` → `none`.
3. `kubernetes` en el CV y `docker` en el JD → `none` (es `related`).
4. Ancla con coincidencia `stem` o procedente de un `UserFact` → `none`.
5. Cada regla de validación de carga tiene un test con un archivo defectuoso mínimo.
6. `find_evidence` es determinista y < 1 ms por skill.
