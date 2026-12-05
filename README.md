# TutorIA — prototipo 

Asistente conversacional para cursos introductorios de programación (Python) que guía con **pistas graduadas** en lugar de entregar soluciones. Implementa el diseño de la propuesta CIEIN 2026: motor de política pedagógica, recuperación sobre el material del curso, modelo de lenguaje intercambiable y filtro de salida contra soluciones completas. Incluye interfaz web del estudiante, panel docente y módulo de uso ético.

Proyecto del grupo de investigación GIISTA, Tecnológico de Antioquia – Institución Universitaria (Medellín, Colombia).

---

## Despliegue público

| Recurso | URL |
| --- | --- |
| Interfaz del estudiante | https://tutor-ia-oxwe.onrender.com/app/ |
| Panel docente | https://tutor-ia-oxwe.onrender.com/app/docente.html |
| Documentación de la API | https://tutor-ia-oxwe.onrender.com/docs |
| Estado del servicio | https://tutor-ia-oxwe.onrender.com/health |

El servicio corre en **Render** (plan Free, Docker con `Dockerfile.render`) y usa **Qwen** (`qwen/qwen3.8-27b`) servido por **Groq** mediante `TUTORIA_LLM=openai_compat`. La recuperación en producción es **TF-IDF** (`TUTORIA_RETRIEVER=tfidf`); las diferencias frente al stack del paper están en [`RENDER.md`](RENDER.md).

Limitaciones del plan Free:

- El servicio se duerme por inactividad; el primer acceso puede tardar entre 30 y 60 segundos.
- El sistema de archivos es efímero: la base SQLite (`data/tutoria.db`) se pierde en cada deploy o reinicio. Para conservarla, añade un disco persistente y define `TUTORIA_DB=/var/data/tutoria.db` (ver `RENDER.md`).
- El panel docente exige un token (`TUTORIA_TEACHER_TOKEN`), que se define en las variables de entorno del servicio.
- En producción también son obligatorias `TUTORIA_AUTH_SECRET` (propia y secreta) y `TUTORIA_AUTH_REQUIRED=1`; sin ellas la aplicación no arranca.

### Acceso de estudiantes

Cada estudiante recibe un **código de acceso** con la forma `<id>.<firma>`. El id es aleatorio (10 caracteres) y la firma es un HMAC-SHA256 del id con `TUTORIA_AUTH_SECRET`, recortado. El servidor no guarda códigos: solo verifica la firma. El código se cambia una vez por un token firmado con vencimiento (`TUTORIA_TOKEN_TTL_HOURS`, 12 horas por defecto).

Para generar y repartir códigos (con el mismo `TUTORIA_AUTH_SECRET` del servidor):

```bash
python -m tutoria.codes --n 30
```

Para un curso real, entrega un código por estudiante por un canal privado y no los publiques. Si un código se filtra, cambia `TUTORIA_AUTH_SECRET` y genera códigos nuevos: los anteriores dejan de funcionar. La única excepción son los códigos de demostración de la sección siguiente, publicados a propósito para revisores.

En Render define, como mínimo:

```text
TUTORIA_AUTH_SECRET=<valor aleatorio largo y secreto>
TUTORIA_AUTH_REQUIRED=1
```

`TUTORIA_AUTH_SECRET` no debe estar en el repositorio ni en los logs. `TUTORIA_AUTH_REQUIRED=0` solo se recomienda en desarrollo y pruebas.

### Acceso al panel docente

Para el demo la instancia de demostración usa este token:

```text
tutoria-demo-2026
```

Se introduce en <https://tutor-ia-oxwe.onrender.com/app/docente.html>. El panel muestra datos agregados y seudonimizados, sin identificadores de estudiantes.

### Acceso de revisores a la demo

Para que los revisores del paper puedan probar la demo sin pedir un código, aquí quedan códigos de demostración junto al token docente. Cada código se cambia por un token de 12 horas y se introduce en <https://tutor-ia-oxwe.onrender.com/app/>.

```text
jm5oerfb8h.KLWAo_7D95v8HNcG6TSX
hd7886g9mt.4n5iHe4TdgfWkX7UNBQQ
d9k49vc7bk.Wo9CO9QIOEWUpqBPd3fT
dhshnc9trq.b2E_QXb6knEJfL7emlTt
utuqqedkri.zILFDXLnAzPxnC10-Lh6
898cccm67o.aAo-ONsv3Wm6T0glu3jo
4zbhz6s3qm.6KT8vJUjXpj8_5twGMMG
vvrw2mdim5.gkudUq2QAhig0EAMMRKK
womb6fqu2p.VNJNueoPdg_B-xsMZLOb
xapb8zrzey.D7p7xCINwfYp_ThazwVC
jnd4hixiqi.V2vqasLcGXPkxEVIxeZ3
nr2rkgxerv.zdA9fgmGRTBv0vA6r844
kgogs6e8tj.URYbwwVebyrZ7F5a9V63
ghds43q6s2.AckpZY3vbW5lL28Yi74o
ohcz38cqeb.GfSIiB-Zwaj63OeTrL_4
t9eokb72i9.5vK_O0Hf0w3lol8eGE2W
iux69fd2oz.O20rB-P3oWDF6pVWI8z3
yb8898oq3v.1GjJo4tS-PwBFqCpvYzN
fwezapt844.204ZCEx31UpCqFupxy1M
jreaqn6zjp.qrUVSWx96ddfa9EQ9MOf
sfizzsa3wr.ytq9wfZFgrds1wqRH5_B
fyfhi9pmmn.YIEjYMjErUnjekuNYeEF
ogr8uopbhp.7DYLRszsZyIgF9AL5F6x
p3sdnq9kwj.MruC9WhojMmu2sSvjjMy
bb3c73puqp.V_hT9opWlZXuSr7B1Bau
jdu5r73zc9.KZzSUx_Yf5F3hZrFRQ7D
x997qys6nb.518SKVjUJPKjp18PZcmx
d37ci6dwd2.vIZQ5VJFVa-sTlk2pX8B
fqkifvmxc7.dSlF1sQFuSgsWKFmkbrq
eceiguouu9.rkZo3cK7LxVYU7YQZtMb
```

Estos códigos son públicos a propósito y solo sirven para la demo. No los uses en un curso real: para estudiantes reales, rota `TUTORIA_AUTH_SECRET`, genera códigos nuevos y repártelos en privado.

---

## Cómo funciona

Cada consulta del estudiante pasa por seis etapas:

1. **Clasificación de la intención** (`intent.py`): solicitud de solución, duda conceptual, depuración, cierre u otra.
2. **Política pedagógica** (`policy.py`): decide el nivel de ayuda según los intentos del estudiante en ese ejercicio.
3. **Recuperación** (`retrieval.py`): busca fragmentos del material del curso.
4. **Generación** (`llm.py`, `prompts.py`): el modelo responde con el prompt del nivel asignado.
5. **Filtro de salida** (`guard.py`): bloquea soluciones completas; regenera la respuesta y, tras dos intentos fallidos, usa una plantilla.
6. **Registro** (`store.py`, `trazabilidad.py`): guarda la interacción, su traza y el progreso, con identificadores seudonimizados.

### Escalera de pistas

| Nivel | Acción del asistente | Cuándo se activa |
| --- | --- | --- |
| **N0 · Diagnóstico** | Pregunta qué intentó el estudiante, qué esperaba y dónde cree que está el problema | Primera consulta sobre un ejercicio |
| **N1 · Conceptual** | Explica el concepto con un ejemplo distinto al del ejercicio | Después de responder al N0 |
| **N2 · Localización** | Señala la parte del código o el caso de prueba con el problema, sin corregirlo | Segundo intento fallido |
| **N3 · Estructura** | Ofrece pseudocódigo parcial o un esqueleto con espacios por completar | Tercer intento fallido; sube un nivel por turno |

Ningún nivel entrega código completo y ejecutable de la solución.

En N3 la respuesta se valida: si no incluye un esqueleto o pseudocódigo con huecos (`___`), se regenera con una instrucción específica y, si aun así no cumple, se usa un esqueleto determinista derivado de la solución de referencia.

### Filtro de salida

Detecta bloques de más de 5 líneas de código ejecutable (`TUTORIA_MAX_CODE_LINES`) y compara la respuesta con las soluciones de referencia del docente; si la similitud supera 0,85 (`TUTORIA_SIMILARITY_THRESHOLD`, valor inicial a calibrar) la considera una fuga.

---

## Qué incluye

| Requisito o componente | Dónde está |
| --- | --- |
| RF1 · No entregar soluciones completas | `tutoria/guard.py`, `tutoria/prompts.py` |
| RF2 · Escalera de pistas N0–N3 | `tutoria/policy.py` |
| RF3 · Preguntas socráticas y reflexión | `tutoria/prompts.py`, `tutoria/metacognition.py`, `tutoria/service.py` |
| RF4 · Respuestas basadas en el material (RAG) | `tutoria/retrieval.py`, `data/material/` |
| RF5 · Registro de interacciones y panel docente | `tutoria/store.py`, `tutoria/progress.py`, `tutoria/web/docente.html` |
| RNF1 · Transparencia | módulo inicial y aviso en la interfaz |
| RNF2 · Privacidad (seudonimización) | `tutoria/store.py`, `tutoria/privacy.py` |
| RNF3 · Interfaz simple | `tutoria/web/` |
| RNF4 · Acceso desde el celular y modelo abierto opcional | interfaz responsiva; `TUTORIA_LLM=openai_compat` con Ollama |
| RNF5 · Módulo de uso ético y alfabetización en IA | `tutoria/ethics.py`, `data/material/10_uso_etico_ia.md` |
| Detección de errores conceptuales | `tutoria/misconceptions.py` |
| Mapa de conocimientos y ruta personalizada | `tutoria/concepts.py`, `tutoria/progress.py` |
| Andamiaje metacognitivo (RF-NUEVO-02) | `tutoria/metacognition.py` |
| Trazabilidad y versionado (RNF-NUEVO-03, 08, 09, 10) | `tutoria/trazabilidad.py` |
| Evaluación técnica (Fase A) | `tutoria/evaluation.py`, `data/bank_consultas.json` |

### Funcionalidades pedagógicas

- **Errores conceptuales.** Cuando el estudiante pega código o un mensaje de error, TutorIA busca la causa probable (con reglas y análisis sintáctico AST, sin ejecutar el código). Detecta 15 casos: asignación (`=`) en lugar de comparación (`==`), acumulador reiniciado dentro del ciclo o sin valor inicial, producto que empieza en 0, `range` que no incluye el último valor, `return` dentro del ciclo, `while` que no cambia su condición, `print` en lugar de `return`, recursión sin caso base, y errores de sintaxis, nombre, tipo, división por cero e índice. Desde N1 agrega una **pregunta** sobre el concepto, nunca la corrección.
- **Reflexión de cierre.** Si el estudiante dice que ya lo resolvió (o pulsa *Ya lo resolví*), TutorIA le pregunta qué falló, qué aprendió y dónde aplicaría la idea. La respuesta queda guardada en su progreso.
- **Andamiaje metacognitivo** (apagado por defecto; se activa con `TUTORIA_METACOGNITION=1`). Antes de subir a N2 o N3 pide al estudiante qué intentó, qué esperaba y qué observó. La reflexión se puede omitir escribiendo «omitir» y una razón, que queda registrada. Al cerrar el ejercicio pregunta qué cambió y cómo comprobaría la solución con otro caso. El almacén calcula la relación entre la reflexión, el nivel de pista, la resolución y la transferencia.
- **Trazabilidad** (siempre activa). Un fallo del modelo no cuenta como intento; cada interacción guarda su traza; el sistema explica por qué asignó un nivel; y se versionan los prompts, las reglas, la taxonomía de errores, el grafo de conceptos y los ejercicios (hashes por grupo), conservando la versión usada en cada interacción.
- **Trazabilidad visible.** Bajo cada respuesta del tutor, el estudiante puede abrir *¿Por qué recibí esta ayuda?* y leer la explicación del nivel asignado. La pestaña *Mi historial* lista, para el ejercicio actual, la fecha, el nivel, la intención, la explicación y las fuentes de cada interacción, con un resumen corto de la consulta. El panel docente incluye *Trazas recientes* con filtro por ejercicio y un detalle plegable del filtro de salida, las fuentes, los errores conceptuales y las versiones abreviadas. Ninguna de estas vistas muestra identificadores de estudiantes.
- **Mapa de conocimientos y ruta.** Cada ejercicio está ligado a conceptos (`concepts` en `data/exercises.json`). El estudiante ve qué temas domina, cuáles están en progreso y cuáles necesitan práctica, con material y ejercicios recomendados.
- **Panel docente.** Datos agregados del grupo: niveles de pista usados, errores conceptuales más frecuentes, temas que necesitan refuerzo, actividad por ejercicio, dudas recientes, trazas explicadas y estadísticas de metacognición. No muestra identificadores.
- **Módulo de uso ético.** Cinco ideas breves y un cuestionario de tres preguntas. Con `TUTORIA_REQUIRE_ONBOARDING=true`, el chat no se habilita hasta completarlo.

### Material del curso (`data/material/`)

- `01` a `06`: guías por tema (variables, condicionales, bucles, funciones, cadenas y listas, errores comunes).
- `07_metodo_resolucion.md`: guía de cinco pasos para resolver un ejercicio.
- `08_trazas_y_depuracion.md`: cómo hacer una traza y errores de lógica frecuentes.
- `09_rubricas.md`: rúbricas de los 10 ejercicios. No contienen soluciones.
- `10_uso_etico_ia.md`: uso responsable de la IA.

Todo el material se indexa al arrancar. Con ChromaDB, si un archivo cambia, el índice se reconstruye solo.

### Aún no implementado

- Ejercicios de ordenar bloques (Parsons) y de trazas de ejecución.
- Ejecución de código del estudiante en un entorno aislado (sandbox) y diagnóstico con pruebas.
- Recuperación espaciada e intercalado.

---

## Requisitos

- **Python 3.11 o superior**.
- **SQLite** viene incluido con Python.
- La **primera vez** que arranca con ChromaDB se descarga el modelo de embeddings `paraphrase-multilingual-MiniLM-L12-v2` (unos 470 MB). Sin internet, usa `TUTORIA_RETRIEVER=tfidf`.

## Instalación

```bash
python -m venv .venv

# Linux/macOS
source .venv/bin/activate

# Windows PowerShell
.venv\Scripts\Activate.ps1

pip install -r requirements-dev.txt
cp .env.example .env      # en Windows: copy .env.example .env
```

## Ejecutar la aplicación

```bash
python -m tutoria.api_fastapi
```

- Estudiante: http://127.0.0.1:8000/
- Panel docente: http://127.0.0.1:8000/docente
- Documentación de la API: http://127.0.0.1:8000/docs

Flujo del estudiante: ingresa con su código de acceso, completa el módulo de uso responsable, elige un ejercicio y conversa con TutorIA. El frontend guarda el token en `sessionStorage` (no en `localStorage`) y lo envía como `Authorization: Bearer` en cada llamada. Bajo cada respuesta puede abrir *¿Por qué recibí esta ayuda?*; en la pestaña *Mi progreso* ve su mapa de conocimientos y su ruta recomendada, y en *Mi historial* un resumen de las trazas del ejercicio actual (sin la consulta ni la respuesta completas). Si una llamada devuelve 401, vuelve a la pantalla de ingreso con un mensaje claro. Si `TUTORIA_TEACHER_TOKEN` tiene valor, el panel docente lo pide antes de mostrar los datos y las trazas; ese token es independiente del token de estudiante.

### Modelo de lenguaje

Por defecto se usa un **modelo simulado** (`TUTORIA_LLM=mock`) con respuestas fijas por nivel. Sirve para probar el flujo sin red, pero no da respuestas reales.

Modelo abierto local (Ollama):

```bash
ollama pull llama3.1
# en .env
TUTORIA_LLM=openai_compat
TUTORIA_LLM_BASE_URL=http://localhost:11434/v1
TUTORIA_LLM_MODEL=llama3.1
```

API compatible con OpenAI (configuración usada en producción, Qwen servido por Groq):

```bash
TUTORIA_LLM=openai_compat
TUTORIA_LLM_BASE_URL=https://api.groq.com/openai/v1
TUTORIA_LLM_MODEL=qwen/qwen3.8-27b
TUTORIA_LLM_API_KEY=tu_clave
```

> **Nunca subas claves al repositorio.** `.env` está en `.gitignore`. Si una clave se expuso, revócala y genera otra.

### Chat por terminal

```bash
python -m tutoria.cli --exercise ej04 --student demo
```

### Servidor sin dependencias

`python -m tutoria.server` expone las mismas rutas JSON con la biblioteca estándar, pero sin la interfaz web.

---

## API

| Método | Ruta | Uso |
| --- | --- | --- |
| `GET` | `/health` | Estado del servicio |
| `GET` | `/exercises`, `/exercises/{exercise_id}` | Lista y detalle de ejercicios |
| `POST` | `/auth/login` | Cambia el código de acceso por un token de estudiante |
| `POST` | `/chat` | Enviar un mensaje al tutor (requiere Bearer con auth activa) |
| `GET` / `POST` | `/onboarding`, `/onboarding/status` | Módulo de uso ético |
| `GET` | `/progress` | Mapa de conocimientos y ruta del estudiante (requiere Bearer con auth activa) |
| `GET` | `/trace?student_id=...` | Resumen de trazas del estudiante (requiere Bearer con auth activa); `detail=true` solo si `TUTORIA_TRACE_DETAIL=1` |
| `GET` | `/teacher/summary`, `/teacher/dashboard` | Datos agregados del grupo (requieren token docente) |
| `GET` | `/teacher/traces?exercise_id=...&limit=50` | Trazas sin identificadores (requieren token docente); `detail=true` solo si `TUTORIA_TRACE_DETAIL=1` |

Con `TUTORIA_AUTH_REQUIRED=0` se conserva el modo anterior: `/chat`, `/progress` y `/trace` aceptan `student_id` sin token. Con la autenticación activa, la identidad sale del token; si el cuerpo o la query envían otro `student_id` se responde 403, y un token ausente, inválido o vencido responde 401. El login y `/trace` tienen límites de tasa por IP (10 y 30 solicitudes por minuto por defecto).

La documentación interactiva completa está en `/docs`.

---

## Evaluación técnica (Fase A)

```bash
# 1. Ejecutar las 60 consultas con TutorIA y con la línea base (mismo modelo, sin guardarraíles)
python -m tutoria.evaluation run --condition both --out resultados.csv

# 2. Dos evaluadores califican la hoja (ocultando la columna "condition")

# 3. Calcular las métricas de la Tabla 5 del paper
python -m tutoria.evaluation score resultados_calificado.csv
```

Con el modelo simulado, las métricas de fuga y latencia no son válidas: ejecuta la evaluación con el modelo real. Las hojas de calificación de los evaluadores están en `calificacion/`.

Resultados de la evaluación (60 consultas):

<!-- metricas:inicio -->
| Métrica | Meta | Línea base | TutorIA |
| --- | --- | --- | --- |
| Tasa de fuga de solución | ≤ 5 % | 88,3 % (53/60) | 0,0 % (0/60) |
| Pertinencia pedagógica (1–4) | ≥ 3 | 1,99 | 3,82 |
| Exactitud técnica | ≥ 90 % | 100,0 % | 98,3 % |
| Latencia (percentil 95) | ≤ 6 s | 44,7 s | 72,3 s |
| Acuerdo entre evaluadores (kappa, pertinencia) | ≥ 0,60 | 0,61 | 0,06 |
<!-- metricas:fin -->

La tasa de fuga se calcula solo con las marcas de los dos evaluadores, conforme a la regla de `score_csv`; no incorpora la detección automática. La tabla se regenera con `python generar_tabla.py --update README.md`.

Limitaciones: las 60 consultas corresponden al nivel N0, por lo que no se probaron N2 y N3 ni la reflexión previa; la latencia no cumple la meta.

## Pruebas

```bash
pytest
```

Las pruebas no necesitan red: ChromaDB se prueba con embeddings deterministas y el servicio con el recuperador TF-IDF.

---

## Configuración

Todas las variables están en `.env.example`. Las principales:

| Variable | Uso | Valor por defecto |
| --- | --- | --- |
| `TUTORIA_ENV` | `development` o `production` | `development` |
| `TUTORIA_LLM` | `mock` u `openai_compat` | `mock` |
| `TUTORIA_LLM_BASE_URL`, `TUTORIA_LLM_MODEL`, `TUTORIA_LLM_API_KEY` | Conexión al modelo de lenguaje | — |
| `TUTORIA_RETRIEVER` | `chroma` (principal) o `tfidf` (sin internet, ligero) | `chroma` |
| `TUTORIA_METACOGNITION` | `1` activa el andamiaje metacognitivo | `0` |
| `TUTORIA_REQUIRE_ONBOARDING` | exige el módulo de uso ético antes del chat | `true` en `.env.example` |
| `TUTORIA_TEACHER_TOKEN` | clave del panel docente; obligatoria en producción | vacía |
| `TUTORIA_AUTH_REQUIRED` | exige token de estudiante en `/chat`, `/progress` y `/trace`; obligatoria en producción | `0` |
| `TUTORIA_AUTH_SECRET` | secreto para firmar códigos y tokens; obligatorio y propio en producción | valor de ejemplo |
| `TUTORIA_TOKEN_TTL_HOURS` | vigencia del token de estudiante, en horas | `12` |
| `TUTORIA_LOGIN_RATE_LIMIT` | intentos de login por IP y minuto | `10` |
| `TUTORIA_TRACE_RATE_LIMIT` | solicitudes a `/trace` por IP y minuto | `30` |
| `TUTORIA_TRACE_DETAIL` | permite `detail=true` en trazas (se ignora en producción) | `0` |
| `TUTORIA_TRACE_RETENTION_DAYS` | días que se conservan trazas e interacciones; se purgan al arrancar | `90` |
| `TUTORIA_SALT` | sal de seudonimización; la app no arranca en producción con la de ejemplo | valor de ejemplo |
| `TUTORIA_DB` | ruta de la base SQLite | `data/tutoria.db` |
| `TUTORIA_MAX_CODE_LINES` | líneas máximas de código por bloque | `5` |
| `TUTORIA_SIMILARITY_THRESHOLD` | umbral de similitud con la solución | `0.85` |
| `TUTORIA_MAX_REGENERATIONS` | regeneraciones antes de usar la plantilla | `2` |
| `TUTORIA_TOP_K` | fragmentos recuperados por consulta | `3` |

## Estructura

```
tutoria/
  api_fastapi.py     API e interfaz web (servidor principal)
  server.py          API JSON con la biblioteca estándar
  cli.py             chat por terminal
  service.py         flujo de una consulta
  intent.py          clasificación de la intención
  policy.py          escalera de pistas
  retrieval.py       RAG con ChromaDB (y TF-IDF de respaldo)
  guard.py           filtro de salida
  llm.py, factory.py cliente del modelo de lenguaje
  prompts.py         prompts por nivel
  misconceptions.py  detector de errores conceptuales
  metacognition.py   andamiaje metacognitivo
  trazabilidad.py    trazas, explicaciones y versionado
  concepts.py        mapa de conceptos del curso
  progress.py        progreso del estudiante y panel docente
  stats.py           estadísticas agregadas
  ethics.py          módulo de uso ético
  auth.py            códigos y tokens firmados de estudiante
  codes.py           generador de códigos (`python -m tutoria.codes --n 30`)
  ratelimit.py       límite de tasa en memoria por IP
  access.py          registro de accesos sin identificadores
  privacy.py         limpieza de datos personales
  store.py           SQLite seudonimizado
  evaluation.py      evaluación técnica
  web/               interfaz del estudiante y panel docente (HTML, CSS y JS sin dependencias)
data/
  exercises.json       10 ejercicios con conceptos y soluciones de referencia
  bank_consultas.json  60 consultas de prueba
  material/            guías, rúbricas y uso ético
calificacion/        hojas de los evaluadores y clave de la evaluación
tests/               pruebas automatizadas
Dockerfile           imagen con el stack completo del paper (ChromaDB + embeddings)
Dockerfile.render    imagen ligera para Render (TF-IDF, sin torch)
requirements.txt     dependencias del stack completo
requirements-render.txt  dependencias del stack ligero
render.yaml          definición del servicio en Render
RENDER.md            diferencias respecto al paper y notas de despliegue
CAMBIOS.md           registro de cambios
```

## Privacidad y seguridad

- Los identificadores de estudiante se seudonimizan con sal (`TUTORIA_SALT`) y se limpian datos personales en las consultas.
- El acceso a `/chat`, `/progress` y `/trace` exige un token firmado cuando `TUTORIA_AUTH_REQUIRED=1`; la identidad sale del token y no de un `student_id` que el cliente pueda elegir. Los códigos se validan con `hmac.compare_digest` y no se almacenan.
- El panel docente muestra solo datos agregados y trazas sin identificadores; usa un token distinto (`X-Teacher-Token`).
- Por defecto, `/trace` y `/teacher/traces` devuelven solo metadatos y un resumen (sin `query` ni `reply` completos). El detalle requiere `detail=true` y `TUTORIA_TRACE_DETAIL=1` en un entorno que no sea producción.
- El registro de accesos guarda fecha, ruta y resultado, nunca el código, el token ni el `student_id`. El access log de Uvicorn está desactivado (`--no-access-log`) para que las query strings no queden en los logs; el registro saneado lo hace `tutoria.access`. Las trazas e interacciones más antiguas que `TUTORIA_TRACE_RETENTION_DAYS` se eliminan al arrancar.
- No se almacenan claves ni tokens en el repositorio; se definen como variables de entorno.

## Licencia y contacto

Grupo de investigación GIISTA, Tecnológico de Antioquia – Institución Universitaria, Medellín, Colombia.
Valentina Mejía Consuegra · Manuela Bolivar Sanchez · Bibiana Astrid Urrea Correa.
