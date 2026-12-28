# Plan 16b2. Modelo del borrador, operaciones permitidas y verificador (cierre en fallo)

## Objetivo
Definir `ResumeDraft` (lo que produce cualquier motor, determinista o LLM), la lista cerrada de operaciones y el **verificador de fundamento** que rechaza cualquier dato que no esté en el CV de origen, no sea una implicación curada válida (16b3) y no sea un dato confirmado por el usuario (16c2). Ningún borrador llega a la API, a la UI ni a la exportación sin pasar `verify_draft`.

## Prerrequisitos
16b, 16b3 y 16b4. Biblioteca pura.

## Archivos
```
backend/app/schemas/rewrite.py     # (editar) DraftItem, ResumeDraft, Change, Gap, Violation
backend/app/rewrite/checker.py     # verify_item, verify_draft
backend/app/rewrite/implication_check.py   # verify_implication()
backend/app/rewrite/stuffing.py    # guard anti relleno de keywords
backend/app/rewrite/render.py      # render_text(draft, model, accepted_only=True)
backend/tests/rewrite/test_checker.py  test_checker_properties.py  test_stuffing.py
```

## Modelo del borrador
```python
Op = Literal["keep","reorder","surface","rephrase","imply","compose_summary","condense","drop",
             "normalize_heading","normalize_format","user_fact"]
class DraftItem(BaseModel):
    id: str                       # "d7"
    section: SectionKind          # sección de destino
    entry_id: str | None
    role: Literal["name","headline","contact","summary","entry_title","entry_company",
                  "entry_dates","entry_location","bullet","skill","education","cert",
                  "project","other","heading"]
    text: str
    sources: list[SpanId]         # >= 1 salvo role == "heading" o op == "user_fact"
    op: Op
    origin: Literal["engine","llm","user"]
    user_fact_id: str | None = None
    implication: AppliedImplication | None = None   # obligatorio si op == "imply" (16b3)
    decision: Literal["pending","accepted","rejected"] = "pending"
    reason: str                   # explicación fija por plantilla, en inglés
class Change(BaseModel):          # un elemento revisable en la UI
    id: str; op: Op; item_ids: list[str]; before: str | None; after: str | None
    sources: list[SpanId]; keywords: list[str]      # canónicos del JD que afecta
    reason: str; decision: Literal["pending","accepted","rejected"]
    implication: AppliedImplication | None = None   # la UI muestra la cadena
class Gap(BaseModel):
    canonical: str; display: str; category: SkillCategory; importance: float
    suggestion: str               # texto fijo, p. ej. "Only add this if you really have it."
    related_to: list[str] = []    # skills del CV con relación `related` (informativo)
class ImpliedSkill(BaseModel):    # skill del JD que el CV no nombra pero implica
    canonical: str; display: str; importance: float
    evidence: Evidence            # cadena y tramos del ancla (16b3)
    change_id: str | None         # cambio `imply` que lo muestra, si existe
    status: Literal["proposed","accepted","rejected"]
class ResumeDraft(BaseModel):
    model_sha256: str; items: list[DraftItem]; changes: list[Change]
    dropped: list[SpanId]; gaps: list[Gap]; implied: list[ImpliedSkill]
    violations: list[Violation]; implications_version: str
```

## Operaciones permitidas (lista cerrada)
| Op | Qué hace | Regla del verificador |
|---|---|---|
| `keep` | copia un tramo | `text` == texto del tramo salvo espacios y viñeta |
| `reorder` | cambia el orden de viñetas dentro de una entrada, o de skills dentro de su grupo | igual que `keep`. Las **entradas de experiencia nunca se reordenan** (orden del CV, decisión del usuario; violación `reordered_entries`) y una viñeta nunca cambia de entrada |
| `surface` | repite un dato existente en otro lugar (skill de la lista → resumen; título real → titular) | cada término aparece literal en los `sources` |
| `rephrase` | cambia un término por el del JD | solo sustitución alias→alias del **mismo canónico** de la taxonomía, o cambio de forma verbal/plural con la misma raíz; todo lo demás idéntico |
| `imply` | muestra un skill B que el CV implica a través de A | ver "Verificación de implicaciones" |
| `compose_summary` | frases de resumen por plantilla | ver "Regla de composición" |
| `condense` | acorta una viñeta | `text` es subsecuencia de tokens del tramo; no puede eliminar negaciones ni quedar sin verbo; conserva todos los números del tramo o ninguno de ellos aparece |
| `drop` | omite una viñeta o línea | el tramo figura en `dropped` y genera un `Change` visible. Nunca se omiten entradas, fechas, educación ni certificaciones |
| `normalize_heading` | encabezado estándar | `text` ∈ {`Summary`,`Experience`,`Skills`,`Education`,`Certifications`,`Projects`,`Additional Information`} |
| `normalize_format` | fechas a `Mon YYYY`, viñetas a `-`, espacios | las fechas canónicas del `text` == las del tramo |
| `user_fact` | dato confirmado por el usuario en el formulario estructurado (16c2) | reglas de 16c2: texto idéntico al `UserFact`, no reutilizable por el motor, no es ancla de implicaciones |

**Prohibido** (el verificador lo rechaza siempre): empleadores, títulos, fechas, cifras o métricas, skills, herramientas, grados, certificaciones o responsabilidades que no estén en el origen. Únicas excepciones, ambas visibles y rechazables: el skill `target` de una implicación verificada y el contenido de un `user_fact` validado (16c2). Un skill que pide el JD va a `items` solo por evidencia directa, por una implicación válida (`imply`) o por un `user_fact`; el resto va a `gaps`. Un skill con implicación rechazada por el usuario vuelve a `gaps` con la nota "implied by X, rejected by you".

## Evidencia y verificación de implicaciones (`implication_check.py`)
La evidencia sale de `find_evidence` (16b3): `direct`, `implied` o `none`. El verificador **no confía en el motor**: para cada ítem con `op == "imply"` (y para cada `ImpliedSkill`) recalcula todo contra el archivo cargado:
| Comprobación | Violación |
|---|---|
| `data_version` == versión cargada | `implication_version_mismatch` |
| cada salto existe en el archivo con `kind == "implies"`, mismo `tier` y **esa dirección** | `implication_missing`, `implication_wrong_direction` |
| 1 o 2 saltos; con 2, ambos `strong`; los saltos encadenan (`hop[0].target == hop[1].source`) | `implication_too_long`, `implication_weak_chain` |
| `anchor == chain[0].source`, y el ancla aparece con coincidencia `exact` en cada tramo de `anchor_spans`, que pertenecen a los `sources` del ítem | `implication_unanchored` |
| `target == chain[-1].target` y es un skill del JD sin evidencia directa | `implication_not_needed` |
| forma: `skills_item` → `text` == `display` de B; `inline_paren`/`summary_paren` → el ítem es el texto original más exactamente la inserción ` (B)` tras A | `implication_wording` |
| el ítem no añade números, fechas ni palabras nuevas; B no aparece en `headline`, títulos, empresa, educación ni certificaciones | `new_number`, `new_term`, `implication_wording` |
| como máximo una implicación por ítem y B no aparece más de 2 veces en el borrador | `keyword_overuse` |
El único skill canónico nuevo que el punto 2 del verificador tolera en un ítem es el `target` de su implicación verificada. Cualquier fallo, incluido un archivo que no carga: el ítem se rechaza y B vuelve a `gaps`.

## Regla de composición del resumen
Cada frase sale de una plantilla fija (`{headline}`, `Experienced with {skills}.`, `Background in {titles}.`, `Most recently {title} at {company}.`) cuyos huecos se rellenan con **texto literal de tramos**. Sin cifras calculadas: no se escribe "8 years of experience" salvo que esa cadena exista en el origen. Sin adjetivos valorativos.

## Verificador (`checker.py`)
`verify_draft(draft, model, user_facts, job) -> list[Violation]`, con `Violation(item_id, code, token, message)`. Para cada `DraftItem` aceptado o pendiente:
1. `sources` existen y cumplen la regla de su `op`.
2. **Conjuntos permitidos del ítem** = hechos de sus `sources` (más el `UserFact` enlazado). Todo número, fecha, nombre propio, skill canónico y grado detectado en `text` con `facts.extract_facts` debe estar en ese conjunto → si no: `new_number`, `changed_date`, `new_entity`, `new_skill`, `new_degree`.
3. Vocabulario: toda raíz de palabra de contenido de `text` pertenece a las raíces de sus `sources` ∪ plantillas ∪ encabezados ∪ sustituciones de alias registradas → si no: `new_term`.
4. Estructura: las entradas aparecen en el mismo orden que en `ResumeModel.experience` (`reordered_entries`); `entry_title/company/dates` de una entrada solo usan tramos de **esa** entrada (`merged_entries`); cada entrada del origen aparece exactamente una vez (`missing_entry`, `duplicated_entry`); una viñeta no cambia de entrada (`moved_bullet`).
5. Relleno (`stuffing.py`): cada canónico aparece como máximo `max(original_count, 3)` veces en el texto renderizado y nunca más de 1 vez por viñeta (`keyword_overuse`); la sección de skills no repite términos (`duplicate_skill`); ninguna línea de > 12 términos separados por comas fuera de `skills` (`keyword_block`); el texto no contiene caracteres de ancho cero ni de control (`hidden_text`).
6. Contacto: los tramos `name`/`contact` solo admiten `keep`.

**Cierre en fallo**: un ítem con violación pasa a `decision="rejected"` y se sustituye por el `keep` de sus tramos; si la violación es estructural (punto 4) o el verificador lanza una excepción, se descarta el borrador entero y se devuelve `rewrite_failed_verification`. `render_text` solo emite ítems `accepted` y vuelve a ejecutar `verify_draft` antes de devolver.

## Criterios de aceptación
1. Casos adversarios (cada uno debe dar la violación indicada): implicación con la dirección invertida (`java`→`spring boot`: `implication_wrong_direction`); relación `related` usada como evidencia (`implication_missing`); cadena de 3 saltos (`implication_too_long`); `Spring Boot (Java 17)` o `5 years of Java` (`implication_wording` / `new_number`); B en el titular (`implication_wording`); dos entradas intercambiadas (`reordered_entries`); métrica fabricada `increased sales by 35%` (`new_number`); skill añadido `Kubernetes` en una viñeta o en la lista (`new_skill`); `2019` → `2018` (`changed_date`); título de la empresa A con empresa B (`merged_entries`); grado `MBA` nuevo (`new_degree`); empresa nueva (`new_entity`); `led` → `managed a team of` (`new_term`); número redondeado `1,200` → `1.2k` (`new_number`: no se permiten reformateos de cifras); carácter U+200B (`hidden_text`).
2. Propiedad Hypothesis: para borradores generados aplicando operaciones permitidas al azar sobre CV sintéticos, `verify_draft` no devuelve violaciones y `stems(render) ⊆ stems(source) ∪ ALLOWED_TEMPLATE_STEMS`.
3. Propiedad: insertar cualquier token ajeno al origen en cualquier ítem produce al menos una violación.
4. `verify_draft` < 150 ms para 200 ítems.
