# 00. Visión general del producto

Nombre de trabajo: **ResuMatch**. Herramienta local, monousuario, que compara un CV con una descripción de puesto (JD) y entrega un reporte con un match rate y recomendaciones para pasar filtros ATS.

## 1. Alcance

### Funciones de Jobscan que se replican

| # | Función | Comportamiento observado en Jobscan (público) | En ResuMatch |
|---|---|---|---|
| F1 | Entrada del CV | Subir PDF o DOCX, o pegar texto | Igual. Límite 5 MB, máx. 50 000 caracteres de texto |
| F2 | Entrada del JD | Pegar texto de la oferta; opcionalmente empresa y URL | Pegar texto (mín. 100 caracteres). Campos opcionales `job_title`, `company` |
| F3 | Match rate | Porcentaje 0 a 100; objetivo 75 %+ | Entero 0 a 100 con bandas: < 50 `low`, 50 a 74 `medium`, >= 75 `high` |
| F4 | Hard skills | Tabla skill, veces en CV, veces en JD; faltantes marcados | Igual, con resaltado de contexto |
| F5 | Soft skills | Igual que hard skills, peso menor | Igual |
| F6 | Other keywords | Jerga y palabras frecuentes, impacto bajo | Igual |
| F7 | Excluir skill | Enlace "Report" quita un skill y sube el match rate | Botón "Exclude"; recalcula en servidor |
| F8 | Searchability | Contacto, resumen, encabezados de sección, título del puesto, fechas, educación, tipo de archivo | Checks `searchability.*` (plan 06) |
| F9 | Recruiter tips | Resultados medibles, palabras a evitar, conteo de palabras, presencia web, nivel del puesto | Checks `recruiter.*` (plan 06). No afectan el match rate |
| F10 | Formatting | Fuentes, tablas, columnas, imágenes, encabezado/pie; solo en archivos subidos | Checks `formatting.*` (plan 06) |
| F11 | Contexto de keyword | Clic en un skill muestra dónde aparece en CV y JD | Panel con texto del CV y JD resaltado |
| F12 | Historial | Lista de escaneos con puntaje y estado (Saved, Applied, Interviewing, Offer) | Igual, más `rejected` y borrado |
| F13 | Re-escaneo | Editar y volver a escanear hasta llegar a 75 % | Botón "Rescan" que precarga el formulario con el CV y JD anteriores |

### No-objetivos (explícitos)

- Cuentas, login, planes, pagos, límites de escaneos.
- AI Optimize / reescritura con LLM, generador de cartas, LinkedIn optimizer, constructor de CV, extensión de navegador, job tracker completo, buscador de empleos.
- Detección del ATS concreto de una empresa y tips por ATS.
- "Predicted skills" (skills comunes del sector que no están en el JD).
- Ortografía y gramática.
- OCR de PDFs escaneados (se detecta y se avisa, no se resuelve).
- Idiomas distintos del inglés en la taxonomía (ver sección 5).
- Despliegue en la nube, multiusuario, HTTPS.

### MVP frente a posterior

| MVP (planes 01 a 10) | Posterior |
|---|---|
| F1 a F13 | Hook LLM para extracción de skills (plan 11, opcional) |
| Taxonomía inglesa embebida (aprox. 600 hard skills, 80 soft skills) | Taxonomía en español; editor de taxonomía en UI |
| SQLite, un solo usuario implícito | Exportar reporte a PDF |
| Docker Compose y modo dev nativo | Comparar dos escaneos lado a lado |

## 2. Flujos de usuario

### U1. Nuevo escaneo
1. El usuario abre `/` (ScanPage). Ve dos paneles: "Resume" y "Job description".
2. En "Resume" arrastra un PDF/DOCX o pega texto. También puede elegir un CV guardado (los subidos antes).
3. En "Job description" pega el texto. Opcional: título del puesto y empresa.
4. Pulsa "Scan". El botón está deshabilitado hasta que ambas entradas sean válidas.
5. El backend procesa y responde con el reporte. El frontend navega a `/scans/:id`.
6. Errores (archivo no soportado, PDF sin texto, JD corto) se muestran junto al campo, sin perder lo ya escrito.

### U2. Leer el reporte
1. Cabecera: medidor circular con el match rate, banda de color, título y empresa.
2. Columna izquierda: resumen por categoría con barra de progreso (Searchability, Hard skills, Soft skills, Recruiter tips, Formatting) y número de problemas.
3. Cuerpo: una sección por categoría. Cada check muestra icono de estado, título, mensaje y, si aplica, recomendación.
4. Tablas de skills: columnas Skill, Resume, Job description; los faltantes muestran una X. Clic en una fila abre el panel de contexto con resaltado.
5. "Exclude" en una fila la quita del cálculo; el medidor se actualiza.

### U3. Historial
1. `/history` lista escaneos (fecha, título, empresa, match rate, estado).
2. Se puede cambiar el estado desde un desplegable, abrir el reporte, re-escanear o borrar.

### U4. Re-escaneo
1. Desde un reporte, "Rescan" abre ScanPage con el JD precargado y el mismo CV seleccionado.
2. El usuario sube una versión nueva del CV o edita el texto y escanea. Se crea un escaneo nuevo con `parent_scan_id` apuntando al anterior.

## 3. Requisitos no funcionales

- Todo local. Ninguna petición saliente en tiempo de ejecución.
- Escaneo de un CV de 2 páginas en menos de 2 s en un portátil normal.
- Determinismo: mismas entradas y misma versión de taxonomía producen el mismo reporte (salvo `id` y fechas).
- Privacidad: los archivos se guardan en `data/uploads/` y se borran al borrar el CV.
- Accesibilidad básica: navegación por teclado, contraste AA, el estado no depende solo del color.
- Navegadores: Chrome y Firefox actuales. Diseño usable desde 1024 px; degradación correcta a 375 px.

## 4. Cómo se decide qué es un skill

Sin LLM. Un término del JD es skill si coincide con la taxonomía local (canónico o alias). Lo que no coincide pero es frecuente y relevante pasa a "other keywords" mediante un extractor estadístico (plan 04). Esto es la mayor diferencia de calidad esperable frente a Jobscan y se mitiga con una taxonomía amplia y con el hook del plan 11.

## 5. Supuestos

1. Idioma de CV y JD: inglés. Un texto en otro idioma se procesa igual, pero encontrará pocos skills; se emite el aviso `language_not_supported` si menos del 20 % de los tokens son stopwords inglesas (heurística del plan 04).
2. Un solo usuario; no hay autenticación. El backend escucha solo en `127.0.0.1`.
3. Los pesos del match rate son propios (Jobscan no los publica) y viven en `backend/app/scoring/weights.py`.
4. Los formatos `.doc` (binario antiguo), `.odt`, `.rtf` y las imágenes no se soportan; se responde 415.

## 6. Preguntas abiertas

1. ¿Se quiere soporte de español en la taxonomía dentro del MVP? (Supuesto actual: no.)
2. ¿Nombre final del producto y línea visual? (Supuesto: "ResuMatch", diseño propio sobrio.)
3. ¿Se desea paridad más fina con el reporte real? Requeriría que el usuario grabe una sesión propia autenticada y la analice (ver nota de REA en `.agents/README.md`).
4. ¿El hook LLM (plan 11) debe apuntar a un modelo local (Ollama) o a una API? El plan lo deja como interfaz, sin proveedor.
5. ¿Hace falta exportar el reporte (PDF) en el MVP? (Supuesto: no.)
