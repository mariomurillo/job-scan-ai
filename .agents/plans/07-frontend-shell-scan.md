# Plan 07. Frontend: shell, cliente de API y página de escaneo

## Objetivo
Construir la base del frontend (layout, rutas, cliente tipado, sistema visual, mocks) y la ScanPage (flujo U1 y U4 de `specs/00-overview.md`).

## Prerrequisitos
Plan 01. No requiere backend real: se desarrolla contra MSW con los contratos de `specs/01-contracts.md` y `plans/02`.

## Archivos
```
frontend/src/
├── main.tsx                  # QueryClientProvider + RouterProvider
├── routes.tsx                # "/", "/scans/:id", "/history", "*"
├── strings.ts                # todos los textos de UI (inglés)
├── api/
│   ├── types.ts              # tipos de specs/01-contracts.md, mismos nombres
│   ├── client.ts             # request<T>(), ApiError
│   ├── resumes.ts            # uploadResumeFile, createResumeText, listResumes, deleteResume
│   ├── scans.ts              # createScan, getScan, listScans, patchScan, deleteScan
│   └── hooks.ts              # hooks de TanStack Query
├── mocks/
│   ├── handlers.ts           # MSW para todos los endpoints
│   ├── fixtures.ts           # sampleReport: ScanReport realista (14 hard, 4 soft, 6 other, 21 checks)
│   └── browser.ts            # se activa con VITE_USE_MOCKS=1
├── styles/
│   ├── tokens.css            # variables CSS
│   └── global.css
├── components/
│   ├── AppLayout.tsx         # cabecera con nav: New scan, History
│   ├── Button.tsx  Card.tsx  Spinner.tsx  ErrorBanner.tsx  StatusIcon.tsx
│   ├── FileDropzone.tsx
│   └── TextAreaField.tsx     # con contador de caracteres
└── pages/
    ├── ScanPage.tsx
    ├── ScanPage.module.css
    └── NotFoundPage.tsx
```
Las páginas `ReportPage` e `HistoryPage` las crean los planes 08 y 09; este plan deja en `routes.tsx` componentes *lazy* con un placeholder en `pages/ReportPage.tsx` y `pages/HistoryPage.tsx` que esos planes reemplazan.

## Cliente de API
```ts
export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string, public field?: string) { super(message); }
}
export async function request<T>(path: string, init?: RequestInit): Promise<T>;
// base "/api/v1"; si !res.ok parsea {error:{code,message,field}}; si no es JSON usa code "network_error".
// 204 devuelve undefined.
```
Claves de query: `["resumes"]`, `["scans", params]`, `["scan", id]`, `["meta"]`. Las mutaciones invalidan las listas afectadas. `staleTime` 30 s; sin reintentos en mutaciones.

## Sistema visual (propio, no imitar la marca de Jobscan)
`tokens.css`: `--color-bg #f6f7f9`, `--color-surface #ffffff`, `--color-text #1b1f24`, `--color-muted #5b6470`, `--color-primary #2456d6`, `--color-pass #1a7f4b`, `--color-warn #a15c00`, `--color-fail #c62828`, `--color-info #5b6470`, radio 8 px, espaciado en múltiplos de 4 px, fuente del sistema. `StatusIcon` usa icono distinto por estado (check, triángulo, cruz, i) además del color, con `aria-label`.

## ScanPage

Disposición: dos tarjetas lado a lado (apiladas por debajo de 900 px) y una barra inferior con el botón "Scan".

**Tarjeta Resume**, con 3 pestañas:
1. *Upload*: `FileDropzone` (arrastrar o clic; `accept=".pdf,.docx"`). Valida en cliente extensión y tamaño (`limits.max_upload_bytes` de `GET /meta`). Al soltar un archivo válido se sube de inmediato con `POST /resumes`; se muestra nombre, páginas, palabras y un botón "Remove" (solo deselecciona; no borra del servidor).
2. *Paste text*: `TextAreaField`, mínimo 200 caracteres. El texto se envía con `POST /resumes` al pulsar "Scan".
3. *Saved*: lista de `GET /resumes` (nombre, fecha, palabras) con radio de selección y botón de borrar con confirmación.

**Tarjeta Job description**: `TextAreaField` (mín. `limits.min_job_text_chars`, máx. `limits.max_text_chars`), más inputs opcionales "Job title" y "Company" (máx. 120 caracteres).

**Estado del formulario**
```ts
type ScanForm = {
  resumeMode: "upload" | "paste" | "saved";
  resumeId: string | null;      // definido tras subir o elegir guardado
  resumeText: string;
  jobText: string; jobTitle: string; company: string;
  parentScanId: string | null;
};
```
- "Scan" habilitado si (`resumeId` definido, o modo `paste` con texto >= 200) y `jobText` válido.
- Al enviar: si modo `paste`, primero `POST /resumes` (text); luego `POST /scans`; al éxito `navigate("/scans/" + id)`.
- Durante el envío: botón con spinner y `aria-busy`, campos deshabilitados.
- Errores: `ApiError.field` decide dónde se muestra (`resume_file`/`resume_text` bajo la tarjeta Resume, `job_text` bajo el JD); sin `field` → `ErrorBanner` arriba. El mensaje sale de `strings.ts` por `code`, con `error.message` como respaldo. Nunca se borra lo escrito.
- El borrador (`jobText`, `jobTitle`, `company`, `resumeText`) se guarda en `sessionStorage` (`resumatch.scanDraft`) y se restaura al volver.
- **Rescan (U4)**: la ruta acepta `/?from=<scanId>`. Carga ese escaneo, precarga `jobText`, `jobTitle`, `company`, pone `resumeMode="saved"`, `resumeId` del escaneo y `parentScanId = scanId`.

## Criterios de aceptación
1. `VITE_USE_MOCKS=1 npm run dev` permite recorrer U1 completo sin backend.
2. `npm run typecheck`, `npm run lint` y `npm test` pasan.
3. Navegación completa por teclado; el dropzone es activable con Enter y Espacio; los errores se anuncian con `role="alert"`.
4. Ningún texto de UI fuera de `strings.ts`.
5. Con backend real (plan 02) el flujo funciona sin cambios de código.

## Casos de prueba (vitest + Testing Library + MSW)
- "Scan" deshabilitado al inicio; se habilita tras elegir CV guardado y escribir un JD de 100+ caracteres.
- Subir `resume.pdf` llama a `POST /resumes` con `multipart` y muestra el nombre y las palabras.
- Archivo `.txt` → error en cliente, sin llamada de red.
- Archivo mayor que el límite → error en cliente.
- Modo paste: al enviar se hacen 2 llamadas en orden (`/resumes`, luego `/scans`) y se navega a `/scans/<id>`.
- Respuesta 422 `scanned_pdf` con `field: resume_file` → mensaje bajo la tarjeta Resume y el JD sigue intacto.
- Respuesta 422 `job_text_too_short` → mensaje bajo el JD.
- Fallo de red → `ErrorBanner` con opción de reintentar.
- `/?from=abc` precarga los campos y envía `parent_scan_id: "abc"`.
- Borrador: escribir JD, desmontar y montar, el texto sigue.
- `client.test.ts`: 204 → `undefined`; cuerpo no JSON con 500 → `ApiError` con `code = "network_error"`.
