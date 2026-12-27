# Plan 17a. Ubicación confirmada por el usuario: modelo, validación y verificador

## Objetivo
El reporte avisa `searchability.contact_address` ("No address or location was found") y el generador no puede inventar una ubicación. Se añade un único dato de contacto **atestado por el usuario**: ciudad + estado/país. Nada más (sin calle, sin código postal, sin texto libre). Se trata como un dato del usuario de 16c2: atribuido, visible en la confirmación previa a exportar, contado aparte, eliminable, y **nunca enviado a un LLM**.

## Prerrequisitos
16b2, 16c2, 16e implementados. Biblioteca pura; la API está en 17a2.

## Archivos
```
backend/app/schemas/rewrite.py        # (editar) UserLocationIn, UserLocation, op "user_contact"
backend/app/rewrite/user_location.py  # (nuevo) validate_location(), location_text(), add_user_location()
backend/app/rewrite/checker.py        # (editar) reglas de `user_contact`
backend/app/rewrite/check_structure.py# (editar) `user_contact` en _ADDED
backend/app/rewrite/effective.py      # (editar) `user_contact` en ADDITIVE_OPS
backend/app/rewrite/enforce.py        # (editar) parámetro user_location
backend/app/rewrite/engine.py         # (editar) generate_draft(..., user_location=None)
backend/tests/rewrite/test_user_location.py  test_user_location_checker.py
```

## Modelo
```python
class UserLocationIn(BaseModel):   # extra="forbid"
    city: str                      # 2..40 caracteres
    region: str                    # código de 2 letras (estado) o país de la lista cerrada
    attested: bool                 # debe ser true
class UserLocation(UserLocationIn):
    created_at: str
```
`Op` y `OPS` ganan `"user_contact"` (al final de la lista). Un borrador admite **como máximo una** ubicación.

## Validación (`validate_location(inp, doc, now) -> UserLocation`), en este orden
| Regla | Error 422 |
|---|---|
| `attested is True` | `location_not_attested` |
| `doc.contact.has_address is False` (si el CV ya tiene ubicación no se añade otra) | `409 location_not_needed`: "Your resume already shows a location." |
| `city`: tras `strip` y colapsar espacios, 2..40 caracteres, regex `^[A-Z][A-Za-z .'-]*$` (empieza en mayúscula; solo letras ASCII, espacio, punto, apóstrofo, guion) | `location_format` (field `city`) |
| `region`: o bien `^[A-Z]{2}$`, o bien igual (sin distinguir mayúsculas) a un elemento de `app.parsing.contact._COUNTRIES`; se guarda con la grafía de la lista | `location_format` (field `region`) |
| ningún dígito, `@`, `/`, `:`, `www.`, `http`, carácter de control ni de ancho cero (`normalize.hidden_chars`) en ninguno de los dos campos | `location_not_allowed`: "Only a city and a state or country are allowed." |
El charset ASCII es deliberado: el PDF exporta en latin-1 y el parser detecta `City, ST` y países de su lista; así el re-escaneo del CV generado **garantiza** `contact_address = pass` (ver criterio 3). Exponer `COUNTRIES` como nombre público en `parsing/contact.py` (alias de `_COUNTRIES`, sin cambiar comportamiento ni goldens).

`location_text(loc) = f"{loc.city}, {loc.region}"`.

## Cómo entra en el borrador (`add_user_location(draft, loc)`)
Un `DraftItem(role="contact", op="user_contact", origin="user", section=<la del último ítem de cabecera>, text=location_text(loc), sources=[], decision="accepted", reason=REASON_LOCATION)` insertado **tras el último ítem `contact`** de la cabecera; si no hay ninguno, tras `headline` o `name`; si no hay cabecera, en la posición 0. `Change(id="c_location", op="user_contact", item_ids=[id], after=texto, decision="accepted", reason=REASON_LOCATION)`. `REASON_LOCATION = "You confirmed this location; it is not in your original resume."` Se llama en `generate_draft` después de `add_user_facts`. Rechazar el cambio equivale a quitar la ubicación de la salida (es aditivo).

## Reglas del verificador
1. `op == "user_contact"`: exige `user_location` presente, `origin == "user"`, `role == "contact"`, `text == location_text(loc)`, sin `sources`, sin `implication`, sin `user_fact_id` → si no, `user_contact_mismatch` (nivel ítem: se revierte).
2. Más de un ítem `user_contact` vivo → `user_contact_duplicate`.
3. La regla existente `contact_modified` (name/contact solo admiten `keep`) se mantiene para todo lo demás: la única excepción es `op == "user_contact"`. Un ítem `contact` sin fuente con cualquier otro op sigue fallando (`missing_source`/`contact_modified`).
4. `_reuse_rules`: ningún ítem del motor o del LLM puede contener `location_text(loc)` ni `loc.city` como texto nuevo (`user_fact_reused`), salvo `keep`.
5. `verify_draft`, `enforce_draft`, `render_text`, `estimate_scores` y `apply_patch` reciben `user_location: UserLocation | None = None` y lo propagan (mismo patrón que `user_facts`).
Lo que sigue siendo imposible: correo, teléfono, URL, calle o código postal que no estén en el CV; una segunda ubicación; ubicación por entrada de experiencia.

## Criterios de aceptación
1. Sin ubicación, `generate_draft` produce un borrador byte a byte igual al actual.
2. Con ubicación válida, el borrador tiene exactamente un ítem `user_contact` aceptado y pasa `enforce_draft(complete=True)`.
3. Propiedad: para toda ubicación que pasa `validate_location`, `parse_resume(None, None, render_text(...)).contact.has_address is True`.
4. `ENGINE_VERSION`, taxonomía y goldens del escaneo no cambian.

## Casos de prueba
Válidos: `("Bogota","Colombia")`, `("Austin","TX")`, `("St. John's","Canada")`. Inválidos: dígitos (`"Calle 5"`), URL, correo, `region="Narnia"`, `city` de 1 o 41 caracteres, `attested=false`, CV que ya tiene dirección (409). Verificador: ítem `user_contact` sin `user_location` → revertido; texto distinto del confirmado → revertido; dos ítems → uno revertido; ítem `contact` con `op="surface"` y un correo → `contact_modified`/descartado.
