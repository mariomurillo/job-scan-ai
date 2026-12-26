# Plan 19 (esbozo). Empleos que el lector no reconoce como experiencia

Estado: **esbozo**, no implementable todavía. Hay que escribir la especificación completa antes de asignarlo. Separado del plan 18 por decisión del usuario (README, "Decisiones del plan 18").

## Problema
En algunos CV, uno o más empleos (incluido el empleo actual) quedan clasificados en una sección que no es experiencia (por ejemplo bajo un título tipo "Additional Information"), o una entrada queda sin cargo ni empresa reconocidos (solo fechas). Consecuencias:
- no aparecen en `ResumeModel.experience`, así que el plan 18 no puede ofrecerlos en `entry_options`: el usuario no puede decir "usé este skill en mi empleo actual";
- el generador no reordena ni puntúa sus viñetas como experiencia.
El plan 18 solo avisa ("Don't see a job? ..."); este plan lo arregla.

## Objetivo
Que toda entrada con forma de empleo (rango de fechas + cargo o empresa + viñetas) se reconozca como experiencia aunque esté bajo un encabezado no estándar, sin inventar nada y sin romper CVs que hoy se leen bien.

## A investigar por el redactor de la especificación (con CVs sintéticos que reproduzcan el patrón; nunca el CV real)
1. Dónde se decide la sección: `backend/app/nlp/sections.py`, `backend/app/parsing/` (plan 03) y `backend/app/rewrite/structure.py` / `entries.py` (plan 16b).
2. Por qué el bloque cae fuera: encabezado desconocido, orden de lectura de columnas, salto de página, o un encabezado intermedio que corta la sección de experiencia.
3. Por qué algunas cabeceras quedan solo con fechas (`rewrite/header.py`: `parse_header`, `is_title`).
4. Relación con la puerta de confianza (`rewrite/trust.py`): hoy "historial laboral escondido en otra sección" es un bloqueo; decidir si pasa a reconocerse o sigue bloqueando.

## Restricciones ya conocidas
- Cambia el modelo del CV, así que cambia `model_json`: los borradores existentes quedarán `rewrite_outdated` y al regenerar actúa la revalidación por huella de 18c2 (los datos cuya entrada no cambió se conservan; el resto se descarta con `fact_dropped`).
- Si cambia el resultado del escaneo (conteo de secciones, checks), hay que decidir `ENGINE_VERSION` y regenerar goldens en un único salto, con aprobación del usuario.
- Orden de secciones y entradas: se conserva (decisión 16.2); reconocer una entrada no la mueve de sitio.
- Corpus sintético nuevo en `backend/tests/fixtures/` con el patrón; tests de no regresión sobre todo el corpus actual.

## Dependencias
Independiente del plan 18 en código. Recomendado después de 18c2 (para que la revalidación proteja los datos ya confirmados) y antes o junto a 18f si se quiere que el caso real del usuario quede resuelto en la misma entrega.

## Decisión abierta
Si un bloque con forma de empleo bajo un encabezado desconocido se trata como experiencia automáticamente (recomendado: sí, solo cuando tiene rango de fechas y al menos una viñeta) o se pregunta al usuario en la pantalla de inicio del generador.
