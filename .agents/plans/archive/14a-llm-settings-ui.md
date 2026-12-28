# Plan 14a. Frontend: página de Settings y aviso en la página de escaneo

## Objetivo
Elegir proveedor y modelo desde la web, ver qué claves están configuradas en el entorno (nunca introducirlas), dar el consentimiento para destinos remotos y probar la conexión. Cuando el proveedor es `none`, explicar cómo activar la función.

## Prerrequisitos
Contratos HTTP de 13c (se desarrolla con MSW). Planes 07 y 08.

## Archivos
```
frontend/src/
├── routes.tsx                     # (editar) { path: "/settings", lazy SettingsPage }
├── components/AppLayout.tsx       # (editar) NavLink "Settings"
├── strings.ts                     # (editar) sección `settings`, scan.llmNotice, app.navSettings
├── api/types.ts                   # (editar) ProviderInfo, LlmSettings, LlmSettingsIn, LlmTestResult, Meta.llm
├── api/settings.ts                # funciones fetch
├── api/hooks.ts                   # (editar) hooks de abajo
├── pages/SettingsPage.tsx  SettingsPage.module.css
├── features/settings/
│   ├── ProviderSelect.tsx         # radiogroup con estado de clave por proveedor
│   ├── ProviderForm.tsx           # modelo, base URL, campos extra, consentimiento
│   ├── KeyStatus.tsx              # configurada o no + cómo configurarla
│   ├── SetupHelp.tsx              # instrucciones CLI y .env
│   ├── ConsentBox.tsx  TestConnection.tsx
│   └── __tests__/SettingsPage.test.tsx
├── pages/LlmNotice.tsx            # aviso de la página de escaneo
├── pages/ScanPage.tsx             # (editar) montar LlmNotice
└── mocks/handlers.ts  fixtures.ts # (editar) handlers de /settings/llm y meta.llm
```

## Hooks
`useLlmProviders()`, `useLlmSettings()` (clave `["llm-settings"]`), `useSaveLlmSettings()`, `useTestLlm()`. Mutaciones con `retry: false`; al tener éxito hacen `setQueryData(["llm-settings"], respuesta)` e invalidan `["meta"]`. No hay hooks de clave.

## Disposición
```
Settings
┌ AI skill extraction (optional) ───────────────────────────────┐
│ [i] AI skill extraction is off. Scans use the built-in engine.│
│     To turn it on: 1) add an API key  2) pick a provider here.│
│ ( ) Disabled                                                  │
│ ( ) Google Gemini        ✓ Key found                          │
│ ( ) Anthropic Claude     – No key (RESUMATCH_ANTHROPIC_API_KEY)│
│ ( ) Ollama (local)       No key needed            ...         │
├ Formulario del proveedor seleccionado ────────────────────────┤
│ API key   ✓ Found in environment (…9f2a)                      │
│           o: ✗ Not set. Set RESUMATCH_GEMINI_API_KEY [Copy]   │
│              Run `make configure-llm` or edit .env, then      │
│              restart the app.                                 │
│ Model     [gemini-3.5-flash-lite      ] (Reset to default)    │
│ Base URL  [..........] (solo si base_url_editable)            │
│ [ ] I understand the job description text is sent to <host>   │
│ [Test connection]  ✓ Connected in 412 ms / ✗ mensaje          │
│ [Save and enable]                                             │
└───────────────────────────────────────────────────────────────┘
```

## Comportamiento
- **Estado `none`** (por defecto): banner informativo arriba (`role="note"`, no alarma) con el texto de la figura y `SetupHelp` desplegado.
- **Lista de proveedores**: cada radio muestra, con icono y texto, `Key found`, `No key` + nombre exacto de `key_env`, o `No key needed`. Los proveedores sin clave **se pueden seleccionar** para ver sus instrucciones.
- **KeyStatus**: sin ningún `<input>` de clave. Si falta: nombre de la variable en `<code>` con botón "Copy name", y la frase fija "Keys are read from environment variables when the app starts. After adding or changing a key, restart the app (`make dev`) or the container (`docker compose up -d`)." Si existe: "Found in environment" y `key_hint` si no es `null`.
- **SetupHelp** (`<details>`): tres vías, en bloques de código copiables: (1) `make configure-llm`; (2) editar `.env` a mano: `RESUMATCH_<ID>_API_KEY=...` y `chmod 600 .env`; (3) Docker: misma `.env` y `docker compose up -d`. Enlace a `docs/llm-providers.md` y a `key_help_url`. Nota: "A ChatGPT Plus, Gemini Pro/Advanced or Claude.ai subscription does not include API access. You need a separate API key from the provider's developer console; usage is billed per request."
- **Save and enable** (`PUT` con `provider`, `target`, `model`, `base_url`, `extra`, `consent`): deshabilitado si `needs_key === "required"` y `!key_configured`, o si es remoto sin consentimiento marcado. Guardar modelo/URL sin activar sí se permite ("Save"). "Disabled" se guarda de inmediato.
- **Campos extra**: `azure_openai` muestra "Resource endpoint" (Base URL), "Deployment name" (en lugar de Model) y "API version (optional)". `openrouter` y `openai_compatible` exigen modelo.
- **Consentimiento**: visible solo si `is_remote`. Texto: qué se envía (solo el texto de la oferta, hasta 12 000 caracteres), qué no (CV, datos de contacto) y a qué host. Si cambia la Base URL, se desmarca. Con `host.docker.internal` o loopback no aparece; nota: "Runs on your own machine."
- **Test connection**: habilitado sin cambios pendientes y con clave si hace falta. Resultado en `role="status"` o `role="alert"` con el `message` del backend. Nota de coste: "Each scan sends one request (about 3 000 input tokens)."
- **Bloqueo por entorno**: campos en `locked_fields` `disabled` con "Set by environment variable RESUMATCH_LLM_…; edit your .env to change it". `settings_ui_enabled === false`: página en solo lectura. `bound_local === false`: banner de advertencia.
- Errores: `409 consent_required`, `409 key_missing`, `422 blocked_url` (bajo Base URL), `403` → `strings.errors`.
- **Prohibido** guardar nada de esta página en `localStorage`/`sessionStorage`. La UI nunca recibe ni envía claves.

## Aviso en la página de escaneo (`LlmNotice`, bajo el área de texto del JD en `ScanPage`)
Una línea discreta (texto secundario, icono info, sin color de alerta), según `meta.llm`:
- `provider === "none"`: "AI skill extraction is off. Set it up in Settings." (enlace a `/settings`). Lleva un botón "Dismiss" que lo oculta guardando solo la bandera `resumatch.llmNoticeDismissed=1` en `localStorage` (no es un dato sensible).
- activo pero `usable === false`: "AI skill extraction is selected but not ready. Check Settings." (no descartable).
- activo y `is_remote`: "This job description will be sent to <label> for skill extraction. Change in Settings." (no descartable).
- activo y local: nada.
Mientras `meta` carga o falla no se muestra nada. No bloquea ni retrasa el envío del formulario.

## Accesibilidad
`fieldset` + `legend` con radios nativos; cada entrada con `label`; ayudas con `aria-describedby`; el estado de clave nunca solo con color (`StatusIcon` + texto); tras guardar el foco pasa al mensaje de estado. Sin dependencias nuevas; CSS Modules y `tokens.css`.

## Strings
Todo en `strings.settings` y `strings.scan.llmNotice`; `strings.errors` para `consent_required`, `key_missing`, `locked_by_env`, `blocked_url`, `settings_ui_disabled`, `forbidden_origin`, `non_local_client`, `rate_limited` y los códigos de proveedor de 13a. Etiquetas de proveedor desde `GET /providers`, no duplicadas en el frontend.

## Criterios de aceptación
1. `/settings` carga, es accesible desde la navegación y sobrevive a una recarga.
2. Con `none`, Settings y la página de escaneo muestran el aviso con el camino para activarlo.
3. Para cada proveedor sin clave se ve el nombre exacto de su variable y la instrucción de reinicio.
4. No existe ningún campo de clave en el DOM; no se puede activar un proveedor sin clave o sin consentimiento.
5. Flujo con MSW: Gemini con clave → consentimiento → probar → activar.
6. Sin violaciones de axe (se añade a `e2e/tests/a11y.spec.ts` en el plan 15).

## Casos de prueba (vitest + Testing Library + msw)
- `provider: "none"`: banner visible, "Disabled" marcado, `SetupHelp` abierto.
- Proveedor con `key_configured:false`: variable visible, "Save and enable" deshabilitado, sin `input[type=password]`.
- Con clave: hint visible; activar sin consentimiento deshabilitado; 409 simulado muestra el error.
- Test connection: éxito y `auth_failed`. `locked_fields` → controles `disabled`.
- Azure: etiquetas "Deployment name" y "API version". Cambiar Base URL desmarca el consentimiento.
- `LlmNotice`: los cuatro estados; "Dismiss" lo oculta y persiste; no aparece mientras `meta` carga.
