# Plan 15. Proveedores LLM: pruebas de seguridad transversales, e2e y documentación

## Objetivo
Cerrar los planes 13a a 15b con pruebas de extremo a extremo contra un proveedor falso local, pruebas de seguridad que cruzan módulos y la documentación de usuario.

## Prerrequisitos
13a, 13a2, 13b, 13c, 14a, 14b y 15b terminados. Cada uno trae sus pruebas unitarias; aquí no se duplican.

## Archivos
```
backend/tests/security/test_key_never_leaks.py
backend/tests/integration/test_no_network.py     # (editar) caso con proveedor configurado
e2e/fake-provider/server.mjs                     # servidor HTTP falso (Node, sin dependencias)
e2e/playwright.config.ts                         # (editar) tercer webServer + env del backend
e2e/tests/settings.spec.ts  llm-scan.spec.ts
e2e/tests/a11y.spec.ts                           # (editar) añadir /settings
README.md                                        # (editar)
docs/llm-providers.md                            # guía de usuario
.agents/specs/01-contracts.md                    # (editar) códigos de aviso nuevos
```
`scripts/backup.sh` y `scripts/restore.sh` **no cambian**: las claves no están en `data/`, así que ninguna copia las contiene.

## Pruebas de seguridad (backend)
`test_key_never_leaks.py`: app creada con un `KeyStore` cuyo entorno define `RESUMATCH_OPENAI_API_KEY=sk-ZZKEYMARKERZZ0123456789` y `post_json` falso.
1. Activar el proveedor, probar conexión, crear un escaneo, excluir un skill, listar y leer escaneos, leer `/meta` y todos los `GET /settings/llm*`.
2. El marcador no aparece en: ningún cuerpo ni cabecera de respuesta; el log capturado (`caplog`, DEBUG); `scans.report_json` ni `scans.llm_json`; los bytes de `jobscan.db`, `-wal` y `-shm`; el `repr()` de `ResolvedLlm`, `Settings` y `KeyStore`; el texto de una excepción forzada del adaptador (proveedor falso que devuelve la clave en su cuerpo 401).
3. El `post_json` falso sí recibió la clave en la cabecera correcta y **no** en la URL; el cuerpo no contiene el marcador `ZZUNIQUEMARKERZZ` puesto en el CV ni el correo del CV.
4. `PUT /settings/llm` con un campo `api_key` → 422 y la respuesta no repite el valor.
5. Un archivo generado por `scripts/backup.sh` sobre el directorio de datos de prueba no contiene el marcador.

`test_no_network.py`: con `gemini` activo, clave en el `KeyStore` y `post_json` real, el `socket.connect` vigilado bloquea la salida; el escaneo responde 201 con `llm_unavailable`.

## Proveedor falso para e2e
`e2e/fake-provider/server.mjs` escucha en `127.0.0.1:${FAKE_LLM_PORT:-8791}` y emula `POST /v1/chat/completions`:
- `Authorization: Bearer e2e-good-key-0001` → 200 con `{"skills":[{"name":"dbt","category":"hard"}]}` en `choices[0].message.content`.
- Otra clave → 401 con un cuerpo que incluye un texto marcador.
- Modelo `slow` → responde tras 30 s. `GET /__calls` devuelve el número de peticiones y el último cuerpo.

Se usa `openai_compatible` con Base URL `http://127.0.0.1:8791/v1` (loopback: no pide consentimiento). Como la clave solo entra por entorno, `playwright.config.ts` arranca el backend con `RESUMATCH_COMPAT_API_KEY=e2e-good-key-0001`. No hay interruptores de prueba en el código de producción. El consentimiento remoto y el caso "clave rechazada" quedan cubiertos por las pruebas de API de 13c y de componente de 14a.

## Specs de Playwright
`settings.spec.ts`
- Estado inicial "Disabled": banner de "AI skill extraction is off" en Settings y aviso en la página de escaneo con enlace a Settings; "Dismiss" lo oculta tras recargar.
- OpenAI-compatible aparece con "Key found"; Gemini con "No key" y `RESUMATCH_GEMINI_API_KEY` visible; su botón de activar está deshabilitado.
- No hay `input[type=password]` en la página; ninguna respuesta de red capturada contiene `e2e-good-key-0001`.
- Configurar URL y modelo → Test connection con éxito → Save and enable.
- Base URL `http://169.254.169.254/v1` → error bajo el campo.

`llm-scan.spec.ts`
- Con el proveedor activo, escanear un caso golden cuyo JD contenga "dbt" → píldora "AI-assisted" y fila `dbt`; excluir `dbt` funciona y `/__calls` sigue en 1.
- `/__calls` confirma que el cuerpo recibido no contiene texto del CV.
- Modelo `slow` → el escaneo termina con el aviso de no disponible.
- Volver a "Disabled" → nuevo escaneo sin píldora.

## Documentación
Sección "AI skill extraction (optional)" en `README.md` (corta, sustituye a "Optional LLM skill extraction") y guía completa en `docs/llm-providers.md`:
1. **Qué es y estado por defecto**: apagado (`none`); la app funciona sin él.
2. **Aviso**: las suscripciones de consumo (Gemini Pro/Advanced, ChatGPT Plus, Claude.ai Pro/Max) **no incluyen acceso por API**; la clave se crea en la consola de desarrollador de cada proveedor y se factura aparte por uso.
3. **Vía A, CLI**: `make configure-llm` → reiniciar → elegir proveedor en Settings.
4. **Vía B, manual**: `cp .env.example .env`, añadir `RESUMATCH_<PROVIDER>_API_KEY=...`, `chmod 600 .env`, reiniciar. Tabla de proveedores: id, variable, modelo por defecto, enlace a la consola.
5. **Docker**: la misma `.env` junto a `docker-compose.yml` (se carga con `env_file`), `docker compose up -d` para aplicar; versión mínima de Compose; Ollama en el anfitrión con `http://host.docker.internal:11434` (tratado como local; en Linux lo resuelve `extra_hosts: host-gateway`, y Ollama debe escuchar en una interfaz alcanzable desde el contenedor, p. ej. `OLLAMA_HOST=0.0.0.0`, con su riesgo de exposición en la LAN).
6. **Reinicio**: añadir, rotar o quitar una clave exige reiniciar; cambiar proveedor, modelo o URL en Settings no.
7. **Rotar y borrar**: `scripts/configure-llm --provider X` y `--remove`; revocar también en la consola del proveedor.
8. **Qué se envía y qué no**; consentimiento y cómo revocarlo; modo solo-entorno (`RESUMATCH_LLM_PROVIDER`, `RESUMATCH_LLM_REMOTE_CONSENT`).
9. **Modelo de amenaza y límites**: las claves están en `.env` en texto plano (`0600`, en `.gitignore`); quien lea ese archivo o el entorno del proceso (`docker inspect`, `/proc`) las obtiene; no hay cifrado en reposo. No están en la base de datos, ni en los reportes, ni en los logs, ni en las copias de `make backup`. **Al restaurar en otra máquina hay que volver a introducirlas** con `make configure-llm`. No publicar la app en red.
10. **Coste** orientativo por escaneo y recomendación de fijar un límite de gasto en la consola. Azure: endpoint, deployment y `api-version`.

La tabla de variables de entorno del README se actualiza (nuevas, y `RESUMATCH_LLM_ALLOW_REMOTE` como alias obsoleto). `specs/01-contracts.md`: añadir los avisos `llm:<provider>`, `llm_unavailable`, `llm_not_configured`.

## Criterios de aceptación
1. `scripts/ci.sh` pasa completo sin acceso a Internet.
2. `test_key_never_leaks` cubre todos los puntos de la lista.
3. Los specs nuevos pasan en local; los que requieren el proveedor falso se omiten con `test.skip` si `E2E_BASE_URL` está definido.
4. Golden sin cambios; cobertura dentro de los umbrales existentes.
5. Un usuario que siga solo el README consigue activar un proveedor por la vía A y por la vía B.
