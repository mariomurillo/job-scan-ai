# Plan 13b. Claves por variables de entorno, ajustes persistentes y resolución por escaneo

## Objetivo
Leer las claves de API **solo de variables de entorno** (una por proveedor), guardar en SQLite los ajustes no secretos y resolverlos en cada escaneo (env > DB > valores por defecto), de modo que la UI cambie de proveedor sin reiniciar.

## Prerrequisitos
13a y 13a2. Lo consumen 13c (API) y 14a (UI).

## Decisión cerrada: claves solo en el entorno
- No hay cifrado, ni dependencia `cryptography`, ni tabla `llm_secrets`, ni `secret.key`, ni entrada de claves por la web. `backend/pyproject.toml` no cambia.
- Una variable por proveedor (`ProviderInfo.key_env`, regla de nombres en 13a): `RESUMATCH_GEMINI_API_KEY`, `RESUMATCH_ANTHROPIC_API_KEY`, `RESUMATCH_OPENAI_API_KEY`, `RESUMATCH_OPENROUTER_API_KEY`, `RESUMATCH_MISTRAL_API_KEY`, `RESUMATCH_GROQ_API_KEY`, `RESUMATCH_DEEPSEEK_API_KEY`, `RESUMATCH_XAI_API_KEY`, `RESUMATCH_AZURE_OPENAI_API_KEY`, `RESUMATCH_COMPAT_API_KEY`.
- Varias pueden estar definidas a la vez: por eso la UI puede cambiar de proveedor sin reinicio. **Añadir, cambiar o quitar una clave exige reiniciar la app o el contenedor** (el proceso lee el entorno al arrancar).
- Las claves viven en `.env` en texto plano (modo `0600`, en `.gitignore`, fuera de `data/` y por tanto fuera de las copias de seguridad). Límite honesto a documentar (plan 15): quien pueda leer `.env` o el entorno del proceso (`docker inspect`, `/proc/<pid>/environ`) tiene las claves.

## Archivos
```
backend/app/llm/keys.py            # KeyStore (solo lectura del entorno)
backend/app/llm/settings_store.py  # ajustes en DB y resolve()
backend/app/db/models.py           # (editar) LlmSetting, LlmProviderSetting
backend/app/config.py              # (editar) variables de abajo
backend/app/main.py                # (editar) app.state.llm_keys
backend/app/services/scan_service.py  # (editar) usar resolve()
backend/tests/llm/test_keys.py  test_settings_store.py
```

## KeyStore
```python
class KeyStore:
    def __init__(self, environ: Mapping[str, str]) -> None   # copia solo las variables key_env del registro
    def get(self, provider: str) -> SecretStr | None
    def configured(self, provider: str) -> bool
    def hint(self, provider: str) -> str | None   # "…" + últimos 4; None si la clave tiene menos de 12 caracteres
    def all_values(self) -> frozenset[str]        # solo para RedactFilter (13c)
```
- Se construye una vez en `create_app` con `os.environ` y se guarda en `app.state.llm_keys`. Los tests inyectan un dict.
- Valor vacío o solo espacios = no definida. Se recortan espacios y comillas envolventes. Una clave con saltos de línea, no ASCII o de más de 400 caracteres se ignora con un aviso en el log que nombra la variable, nunca el valor.
- No existe método de escritura. Las claves **no** son campos de `Settings` (así no aparecen en su `repr` ni en volcados de configuración).

## Tablas (nuevas; las crea `create_all`)
```sql
CREATE TABLE llm_settings (
  id INTEGER PRIMARY KEY CHECK (id = 1),      -- fila única
  provider TEXT NOT NULL DEFAULT 'none',
  updated_at TEXT NOT NULL
);
CREATE TABLE llm_provider_settings (
  provider TEXT PRIMARY KEY,
  model TEXT, base_url TEXT,
  extra_json TEXT,           -- campos extra no secretos, p. ej. {"api_version":"..."}
  consent_at TEXT,           -- NULL = sin consentimiento
  consent_target TEXT,       -- host para el que se dio
  updated_at TEXT NOT NULL
);
```
El consentimiento se anula si cambia el host de `base_url`. Ninguna columna guarda secretos: `jobscan.db` y sus copias nunca contienen claves.

## Variables de entorno no secretas (config.py)
`llm_provider`, `llm_url` y `llm_model` pasan a `str | None = None` (cadena vacía = no definida). Si están definidas, ganan sobre la DB y la UI las muestra bloqueadas:
- `RESUMATCH_LLM_PROVIDER`: fija el proveedor activo.
- `RESUMATCH_LLM_MODEL`, `RESUMATCH_LLM_URL`: aplican **solo al proveedor activo**.
- `RESUMATCH_LLM_REMOTE_CONSENT` (por defecto `0`): `1` equivale al consentimiento cuando el proveedor viene del entorno (despliegues sin UI). `RESUMATCH_LLM_ALLOW_REMOTE=1` es alias por compatibilidad con el plan 11.
- `RESUMATCH_LLM_SETTINGS_UI` (por defecto `1`): `0` desactiva los endpoints de escritura.

## Resolución
```python
class ResolvedLlm(BaseModel):
    provider: str; model: str; base_url: str; extra: dict[str, str]
    api_key: SecretStr | None
    is_remote: bool; consent: bool
    source: dict[str, Literal["env", "db", "default"]]   # provider, model, base_url
    usable: bool
    reason: Literal["key_missing","consent_required","blocked_url","model_required","url_required"] | None

def resolve(db, settings: Settings, keys: KeyStore) -> ResolvedLlm
```
Orden por campo: entorno > fila en DB > registro. La clave sale siempre de `keys`. `usable` es falso si falta la clave en un proveedor `required`, falta consentimiento en un destino remoto, falta modelo o URL obligatorios, o `guard_url` bloquea la URL. `get_extractor(resolved)` construye el adaptador; `none` o `usable == False` → `NullExtractor`; id desconocido → `NullExtractor` y aviso en el log (como en el plan 11).

## Cambios en scan_service
`create_scan` llama a `resolve(db, settings, keys)` en cada petición (dos lecturas; **sin caché**: un cambio en la UI aplica al siguiente escaneo). Si `usable` es falso con proveedor distinto de `none`, se añade el aviso `llm_not_configured` y no se llama a nadie. Los routers pasan `Settings` y `KeyStore` desde `request.app.state`. La separación `_extract_llm`/`_apply_llm` es del plan 14b.

## Criterios de aceptación
1. Sin filas y sin variables: proveedor `none`, golden sin cambios.
2. Con dos claves en el entorno, cambiar el proveedor en DB afecta al siguiente escaneo sin reiniciar.
3. `repr()` y `model_dump_json()` de `Settings`, `ResolvedLlm` y `KeyStore` no contienen ninguna clave.
4. Proveedor activo sin su variable → `usable=False`, `reason="key_missing"`, aviso `llm_not_configured`.
5. Los bytes de `jobscan.db` no contienen ninguna clave del entorno.

## Casos de prueba
- `KeyStore`: definida, vacía, con comillas, con salto de línea (ignorada + aviso sin valor), de 8 caracteres (`hint is None`), de 40 (`hint == "…" + últimos 4`).
- `resolve`: matriz env/DB/defecto por campo; `RESUMATCH_LLM_MODEL` no afecta a un proveedor inactivo.
- Remoto sin consentimiento → `consent_required`; `RESUMATCH_LLM_REMOTE_CONSENT=1` con proveedor de env → usable.
- `ollama` en `http://host.docker.internal:11434` → `is_remote=False`, usable sin consentimiento (13c).
- Cambio de host en `base_url` → consentimiento anulado. `azure_openai` sin `base_url` → `url_required`.
