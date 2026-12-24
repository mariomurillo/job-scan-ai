# Plan 12. Entorno local, Docker y operación

## Objetivo
Dejar la aplicación lista para usarse a diario en local: imágenes Docker reproducibles, arranque con un comando, datos persistentes, copias de seguridad y documentación de uso. El plan 01 crea versiones mínimas de `Dockerfile`, `docker-compose.yml` y `Makefile`; este plan las endurece y completa.

## Prerrequisitos
Plan 01. Puede ejecutarse en paralelo con los planes 02 a 09; la verificación final necesita el plan 02.

## Archivos
```
backend/Dockerfile            # (reescribir) multi-etapa
backend/.dockerignore
frontend/Dockerfile           # (reescribir) multi-etapa
frontend/.dockerignore
frontend/nginx.conf
docker-compose.yml            # (reescribir)
docker-compose.dev.yml        # recarga en caliente
.env.example
scripts/
├── dev.sh                    # arranca backend y frontend nativos; mata ambos al salir
├── backup.sh                 # copia data/ a backups/<fecha>.tar.gz
├── restore.sh
├── reset-data.sh             # borra data/ previa confirmación
└── smoke.sh                  # prueba de humo contra compose
Makefile                      # (editar) objetivos nuevos
README.md                     # (editar) guía de uso
```

## Imágenes

**backend/Dockerfile**
- Etapa `builder`: `python:3.12-slim`; crea un venv en `/opt/venv`; `pip install .` (sin extras de desarrollo).
- Etapa final: `python:3.12-slim`; copia `/opt/venv` y `app/`; usuario sin privilegios `app` (uid 1000); `ENV RESUMATCH_DATA_DIR=/data`; `VOLUME /data`; `EXPOSE 8000`.
- `CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]`. Dentro del contenedor escucha en `0.0.0.0`; el aislamiento lo da la publicación del puerto en `127.0.0.1`.
- `HEALTHCHECK` con `python -c` que pide `/api/v1/health`.

**frontend/Dockerfile**
- Etapa `build`: `node:18-alpine`; `npm ci`; `npm run build`.
- Etapa final: `nginx:alpine` con `dist/` y `nginx.conf`.

**frontend/nginx.conf**
- `location /api/ { proxy_pass http://backend:8000; client_max_body_size 6m; }`
- `location / { try_files $uri /index.html; }` (rutas de la SPA).
- Caché larga para `/assets/` (nombres con hash) y `no-cache` para `index.html`.
- Cabeceras: `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, y una CSP `default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:`.

## Compose
```yaml
# docker-compose.yml (forma esperada)
services:
  backend:
    build: ./backend
    ports: ["127.0.0.1:${BACKEND_PORT:-8000}:8000"]
    volumes: ["./data:/data"]
    environment:
      RESUMATCH_DATA_DIR: /data
      RESUMATCH_CORS_ORIGINS: '["http://localhost:${FRONTEND_PORT:-5173}","http://127.0.0.1:${FRONTEND_PORT:-5173}"]'
    restart: unless-stopped
  frontend:
    build: ./frontend
    ports: ["127.0.0.1:${FRONTEND_PORT:-5173}:80"]
    depends_on:
      backend: {condition: service_healthy}
    restart: unless-stopped
```
- Los puertos se publican solo en `127.0.0.1`. No hay ningún otro servicio.
- `docker-compose.dev.yml`: monta el código fuente, ejecuta `uvicorn --reload` y `vite --host 0.0.0.0`; se usa con `docker compose -f docker-compose.yml -f docker-compose.dev.yml up`.
- `.env.example`: `BACKEND_PORT`, `FRONTEND_PORT`, `RESUMATCH_LLM_PROVIDER=none`. Ningún secreto.
- Permisos: documentar que `./data` debe pertenecer al uid 1000, o usar `user: "${UID}:${GID}"`.

## Scripts y Makefile
| Objetivo | Acción |
|---|---|
| `make dev` | `scripts/dev.sh` (nativo; comprueba que los puertos 8000 y 5173 estén libres y da un mensaje claro si no) |
| `make docker-up` / `docker-down` | compose en segundo plano / parar |
| `make docker-dev` | compose con el archivo de desarrollo |
| `make logs` | `docker compose logs -f` |
| `make backup` | `scripts/backup.sh` |
| `make restore FILE=...` | `scripts/restore.sh` |
| `make reset-data` | `scripts/reset-data.sh` |

- `backup.sh`: usa `sqlite3 data/jobscan.db ".backup ..."` si el binario existe (copia consistente con WAL); si no, exige que la app esté parada. Empaqueta la base y `uploads/` en `backups/resumatch-YYYYmmdd-HHMMSS.tar.gz`. `backups/` va en `.gitignore`.
- `restore.sh`: se niega a ejecutarse si el backend responde en `/health`; guarda una copia de `data/` actual antes de sobrescribir.
- Todos los scripts: `set -euo pipefail`, rutas relativas a la raíz del repo, sin `sudo`.

## Registro y observabilidad mínima
- El backend registra una línea por petición (método, ruta, estado, milisegundos) y **nunca** el texto del CV ni del JD.
- Cada escaneo registra `scan_id`, duración por etapa (`parse`, `analyze`, `match`, `checks`) y `match_rate`.
- Nivel configurable con `RESUMATCH_LOG_LEVEL` (por defecto `INFO`).

## README.md de la raíz (contenido)
Requisitos; arranque rápido con Docker (3 comandos); arranque nativo; dónde se guardan los datos; copias de seguridad; variables de entorno (tabla); solución de problemas (puerto ocupado, permisos de `data/`, PDF escaneado, Python 3.14 sin wheels → usar Docker); aviso de privacidad (todo es local).

## Criterios de aceptación
1. En una máquina con solo Docker: `cp .env.example .env && docker compose up --build -d` deja la app en `http://localhost:5173` y un escaneo completo funciona.
2. `docker compose down && docker compose up -d` conserva el historial.
3. Los puertos no son accesibles desde otra máquina de la red (`docker compose ps` muestra `127.0.0.1:`).
4. El contenedor del backend no corre como root (`docker compose exec backend id -u` → `1000`).
5. Subir un PDF de 5 MB funciona a través de nginx; uno de 7 MB devuelve 413.
6. Recargar el navegador en `/history` y en `/scans/<id>` funciona (sin 404 de nginx).
7. `make backup`, luego `make reset-data`, luego `make restore FILE=...` recupera los escaneos.
8. Imagen final del backend menor que 400 MB y del frontend menor que 80 MB.
9. Los logs de un escaneo no contienen texto del CV (comprobado con un marcador único en un test).

## Casos de prueba
- `backend/tests/test_logging.py`: escaneo con el marcador `ZZUNIQUEMARKERZZ` en el CV; el log capturado no lo contiene y sí contiene `scan_id`.
- `scripts/smoke.sh`: levanta compose, espera a `health`, crea un CV de texto y un escaneo con `curl`, verifica HTTP 201 y que `match_rate` es un entero, reinicia los contenedores y verifica que `GET /scans` devuelve 1 elemento. Sale con código distinto de cero si algo falla.
- Verificación manual documentada de los criterios 3, 5 y 6.
