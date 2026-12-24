# Plan 15b. CLI `configure-llm`, carga de `.env` y Docker

## Objetivo
Dar una forma sencilla y segura de poner las claves de API en `.env`, y garantizar que esas variables llegan al backend tanto en modo nativo como en Docker.

## Prerrequisitos
13a (registro, regla de nombres). Independiente de 13c, 14a y 14b; puede ir en paralelo con ellos.

## Archivos
```
scripts/configure-llm          # Python 3 (solo biblioteca estándar), ejecutable, sin extensión
scripts/dev.sh                 # (editar) exportar .env
scripts/smoke.sh               # (editar)
Makefile                       # (editar) objetivo configure-llm
docker-compose.yml  .env.example   # (editar)
backend/tests/scripts/test_configure_llm.py
```

## Decisión: Python con biblioteca estándar
`#!/usr/bin/env python3`, sin dependencias ni `sudo`, sin importar `app` (funciona sin venv, también para quien solo usa Docker). Motivo frente a bash: `getpass` para entrada oculta, `os.open(..., 0o600)` y `os.replace` para escritura atómica, y edición de líneas sin trampas de comillas. Ya hay un script Python en `scripts/`.

El script lleva su propia tabla `PROVIDERS` (id, etiqueta, variable, modelo por defecto, URL de la consola). Para no romper "una sola fuente", `test_configure_llm.py` carga el script con `importlib` y afirma que su tabla coincide con `app.llm.registry` (ids con clave, `key_env`, `default_model`).

## Interfaz
```
scripts/configure-llm                 # asistente interactivo
scripts/configure-llm --status        # tabla: proveedor, variable, configurada sí/no
scripts/configure-llm --list          # proveedores y dónde obtener la clave
scripts/configure-llm --provider gemini          # salta la pregunta de proveedor
scripts/configure-llm --remove --provider gemini # borra la línea de la clave
scripts/configure-llm --env-file PATH            # por defecto: <repo>/.env
```
No existe ninguna opción que reciba la clave como argumento. Si se pasa un argumento posicional desconocido, error sin repetirlo en pantalla (por si era una clave pegada por error).

## Flujo interactivo
1. Lista numerada de proveedores con su estado (`configured` / `not set`).
2. Pregunta el proveedor. `ollama` no necesita clave: lo dice y termina.
3. Lee la clave con `getpass.getpass("API key (input hidden): ")`. Exige un TTY en stdin; si no lo hay, solo acepta la clave por stdin con `--stdin` (para automatizar: `pass show x | scripts/configure-llm --provider gemini --stdin`). Nunca la imprime, ni completa ni enmascarada, salvo los 4 últimos caracteres en la confirmación si mide 12 o más.
4. Valida: `^[A-Za-z0-9._~+/=-]{8,400}$` (sin espacios, comillas ni `#`, para que la línea sea válida a la vez para `docker compose` y para el shell). Si ya había una clave, pide confirmación para sustituirla (rotación).
5. Pregunta opcional, por defecto No: "Also make <label> the active provider via environment? This locks the provider in the Settings page." Si sí: escribe `RESUMATCH_LLM_PROVIDER`, opcionalmente `RESUMATCH_LLM_MODEL`, y para proveedores remotos muestra el texto de privacidad y solo con un "yes" explícito escribe `RESUMATCH_LLM_REMOTE_CONSENT=1`. Si no: indica que el proveedor se elige en Settings.
6. Mensaje final fijo: "Saved to .env (mode 600). Restart the app to apply: `make dev`, or `docker compose up -d` for Docker."

## Escritura de `.env`
- Si no existe, se crea copiando `.env.example`.
- Se conservan todas las demás líneas, comentarios y orden; se sustituye la línea `VAR=` existente o se añade al final. `--remove` elimina la línea.
- Escritura atómica: archivo temporal en el mismo directorio creado con `os.open(tmp, O_WRONLY|O_CREAT|O_EXCL, 0o600)`, `fsync`, `os.replace`. El resultado queda siempre en `0600`, aunque el anterior fuera más abierto (se avisa).
- Se niega a escribir si `.env` es un enlace simbólico o si `git ls-files --error-unmatch .env` indica que está versionado.
- `--status` lee `.env` y avisa si los permisos no son `0600` o si falta `.env` en `.gitignore`. Nunca muestra valores.

## Carga de `.env`
- **Nativo**: `scripts/dev.sh` añade, antes de lanzar uvicorn, `if [ -f .env ]; then set -a; . ./.env; set +a; fi`. La validación del punto 4 garantiza que las líneas escritas por el CLI son seguras para `source`.
- **Docker**: el servicio `backend` añade
  ```yaml
  env_file:
    - path: .env
      required: false
  extra_hosts:
    - "host.docker.internal:host-gateway"
  ```
  `env_file` pasa todas las `RESUMATCH_*_API_KEY` sin enumerarlas (la `.env` junto al compose solo sirve para interpolar, no llega al contenedor por sí sola). La forma con `required: false` necesita Docker Compose ≥ 2.24: verificar y documentar la versión mínima. `extra_hosts` hace que `host.docker.internal` resuelva en Linux (en Docker Desktop ya existe).
- En `environment:` se quitan `RESUMATCH_LLM_PROVIDER`, `_URL`, `_MODEL` y `_ALLOW_REMOTE` (llegan por `env_file` si el usuario las define; sus valores por defecto actuales bloquearían la UI). Consecuencia: con Ollama en Docker el usuario pone `http://host.docker.internal:11434` como Base URL en Settings; la ayuda de ese campo lo indica.
- `.env.example`: se quitan las cuatro líneas `RESUMATCH_LLM_*` activas y se añaden comentadas, junto a un bloque comentado con las diez variables de clave vacías y el texto "Real keys go in .env (gitignored, chmod 600), never in this file. Use `make configure-llm`."
- `smoke.sh`: `GET /api/v1/settings/llm` responde 200 y el cuerpo no contiene ningún valor de las variables `RESUMATCH_*_API_KEY` del entorno del script.
- `Makefile`: `configure-llm:` → `scripts/configure-llm`; añadir a `.PHONY`.

## Criterios de aceptación
1. Tras `make configure-llm` y reiniciar, Settings muestra "Key found" para ese proveedor, en nativo y en Docker.
2. La clave no aparece en la salida del script, en `ps`, ni en el historial del shell.
3. `.env` queda en `0600` y el resto de sus líneas no cambia (diff de una línea).
4. `--status` nunca muestra un valor.

## Casos de prueba (pytest, `tmp_path`, `getpass` parcheado)
- Crear desde `.env.example`; actualizar línea existente; añadir nueva; `--remove`; contenido restante idéntico byte a byte.
- Modo resultante `0600` partiendo de `0644`.
- Clave con espacio, comilla o `#` → rechazada sin eco. Argumento posicional → error sin eco.
- Enlace simbólico → se niega. Sin TTY y sin `--stdin` → error claro.
- La salida capturada (stdout y stderr) nunca contiene la clave marcador.
- Tabla del script == registro.
