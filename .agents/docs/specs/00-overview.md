---
status: accepted
updated: 2026-12-27
scope: overview
---

# ResuMatch — Visión General y Alcance

**ResuMatch** (`engine_version: 1.1.0`) es una herramienta **local, monousuario y offline-first** (sin telemetría) que analiza currículums frente a ofertas de empleo (JD) y genera reescrituras deterministas y auditables.

## Alcance actual (v1.1+)

1. **Escaneo ATS (F1–F13)**
   - Ingesta de CV en PDF o DOCX (`<= 5 MB`) o texto plano (`<= 50,000` chars) y JD (`>= 100` chars).
   - Puntuación `match_rate` (`0–100`, bandas `low` / `medium` / `high`) con desglose auditable (`ScoreBreakdown`).
   - Tablas de skills `hard`, `soft` y `other` con spans de contexto sobre el texto original; exclusión de skills con recálculo en vivo.
   - **21 checks** agrupados en `searchability`, `recruiter` y `formatting`.
   - Historial persistido con estados (`saved`, `applied`, `interviewing`, `offer`, `rejected`), lineage y re-escaneo (`parent_scan_id`).

2. **LLM opcional (planes 11–15, apagado por defecto)**
   - Extracción complementaria de skills desde la JD (`merge_llm_skills`, sin confianza ciega y con validación/tope).
   - Rewording opcional por borrador en el flujo de rewrite.
   - Claves solo por variables de entorno y doble consentimiento por proveedor+host (`consent` para JD, `resume_consent` para CV).

3. **CV mejorado / Rewrite (planes 16–19)**
   - Motor determinista *fail-closed* (**no-invention**) con revisión ítem por ítem (aceptar/rechazar).
   - Implicaciones curadas (`strong` por defecto), hechos confirmados por el usuario (`UserFact` con `entry_ids`) y ubicación atestada (`user_contact`).
   - Ajuste de extensión (`400–1000` palabras) y paginación (`<= 2` páginas A4).
   - Panel `report_items` (los 21 checks), promoción de empleos mal ubicados (`p*`), aplicación (`apply`) y exportación a **DOCX / TXT / MD / PDF A4**.

## No-objetivos vigentes

- Cuentas de usuario, login, sincronización en la nube o soporte multiusuario.
- Edición libre del CV generado fuera de las propuestas estructuradas.
- Invención de métricas, títulos, empresas, fechas o skills sin respaldo.
- Envío de `UserFact` o ubicación atestada a modelos LLM o logs.
- Copia de activos, textos propietarios o marca de Jobscan.
- OCR de PDFs escaneados.
- Detección del ATS específico que usa una empresa.
- Idiomas distintos del inglés en el generador de rewrites.
- Migraciones con Alembic (el esquema SQLite se gestiona con `create_all`).

## Requisitos no funcionales

- **Ejecución local:** enlace por defecto en `127.0.0.1`, sin dependencias externas obligatorias.
- **Rendimiento:** escaneo determinista `< 2 s` en hardware estándar.
- **Determinismo:** mismo CV + JD + configuración base ⇒ idéntico `ScanReport` y resultado de rewrite determinista.
- **Privacidad local:** datos, CVs y escaneos permanecen en disco local; cero telemetría y cero tráfico externo sin consentimiento explícito.
- **Accesibilidad:** nivel AA básico en contraste, foco por teclado y semántica HTML/ARIA.

## Mapa de contratos

- [01-contracts-core.md](01-contracts-core.md) — Esquemas de dominio, API HTTP `/api/v1` y firmas de librería pura.
- [02-contracts-llm.md](02-contracts-llm.md) — Proveedores LLM opcionales, consentimiento, presupuestos y `/api/v1/llm`.
- [03-contracts-rewrite.md](03-contracts-rewrite.md) — Motor *fail-closed* de rewrite, `UserFact`, `report_items` y exportación.
- [../../decisions/INDEX.md](../../decisions/INDEX.md) — Registro de decisiones de arquitectura (ADRs).
