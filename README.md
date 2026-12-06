# TutorIA

**Asistente conversacional para cursos introductorios de programación (Python) que guía con pistas graduadas en lugar de entregar la solución.**

TutorIA combina un motor de política pedagógica, recuperación sobre el material del curso, un modelo de lenguaje intercambiable y un filtro de salida contra soluciones completas. Incluye una interfaz web para el estudiante, un panel para el docente y un módulo de uso ético de la IA. Este repositorio contiene el prototipo (v0.2) descrito en el artículo *TutorIA: diseño de un asistente de inteligencia artificial generativa con guardarraíles pedagógicos para la enseñanza de programación en educación superior* (CIEIN 2026).

Proyecto del Grupo de Investigación GIISTA, Tecnológico de Antioquia – Institución Universitaria (Medellín, Colombia).

## Contenido

1. [Probar la demo](#probar-la-demo)
2. [Cómo funciona](#cómo-funciona)
3. [Funcionalidades](#funcionalidades)
4. [Ejecutar en local](#ejecutar-en-local)
5. [API](#api)
6. [Privacidad y seguridad](#privacidad-y-seguridad)
7. [Evaluación técnica](#evaluación-técnica)
8. [Despliegue](#despliegue)
9. [Estructura del repositorio](#estructura-del-repositorio)
10. [Estado y trabajo futuro](#estado-y-trabajo-futuro)
11. [Cómo citar](#cómo-citar)

---

## Probar la demo

| Recurso | URL |
| --- | --- |
| Interfaz del estudiante | https://tutor-ia-oxwe.onrender.com/app/ |
| Panel docente | https://tutor-ia-oxwe.onrender.com/app/docente.html |
| Documentación de la API | https://tutor-ia-oxwe.onrender.com/docs |
| Estado del servicio | https://tutor-ia-oxwe.onrender.com/health |

**Como estudiante.** Entra a la interfaz del estudiante e ingresa uno de estos códigos de demostración. Cada código se cambia por un token de 12 horas.

```text
mg43yaytuc.KENa8ksMVTTRlc0URl5F
4kkwkvf88k.OSVUq4oLynTOrHhujDFr
mouxm7dp84.aAXjrTZE0ALp5XT6E0d6
r58btvqohj.WPCQMjv1r7bsBZKe_QKP
s8r2a4y7x9.OidwtxvlsLEP7770y7VR
```

Estos códigos son públicos a propósito y solo sirven para la demostración; pueden renovarse sin previo aviso. Para un curso real, deben generarse códigos propios (ver [Despliegue](#despliegue)). Después de ingresar, completa el módulo de uso responsable, elige un ejercicio y conversa con TutorIA.

**Como docente.** El panel docente pide un token. Para la demo es:

```text
tutoria-demo-2026
```

El panel muestra datos agregados y trazas sin identificadores de estudiantes.

**Qué esperar de la demo.**

- El servicio corre en un plan gratuito y se duerme por inactividad: el primer acceso puede tardar entre 30 y 60 segundos.
- Los datos de uso no se conservan entre reinicios del servicio.
- Usa el modelo **Qwen** (`qwen/qwen3.8-27b`) servido por **Groq**, y una recuperación **TF-IDF** en lugar de ChromaDB por las restricciones de memoria del plan gratuito. Las diferencias frente al diseño del artículo están en [`RENDER.md`](RENDER.md).
- La latencia puede ser alta: en la evaluación, el percentil 95 fue de 72,3 s (ver [Evaluación técnica](#evaluación-técnica)).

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

## Funcionalidades

### Requisitos del artículo y dónde se implementan

| Requisito | Dónde está |
| --- | --- |
| RF1 · No entregar soluciones completas | `tutoria/guard.py`, `tutoria/prompts.py` |
| RF2 · Escalera de pistas N0–N3 | `tutoria/policy.py` |
| RF3 · Preguntas socráticas | `tutoria/prompts.py`, `tutoria/service.py` |
| RF4 · Respuestas basadas en el material (RAG) | `tutoria/retrieval.py`, `data/material/` |
| RF5 · Registro de interacciones y panel docente | `tutoria/store.py`, `tutoria/progress.py`, `tutoria/web/docente.html` |
| RF6 · Andamiaje metacognitivo | `tutoria/metacognition.py` |
| RNF1 · Transparencia | módulo inicial y aviso en la interfaz |
| RNF2 · Privacidad (seudonimización) | `tutoria/store.py`, `tutoria/privacy.py` |
| RNF3 · Interfaz simple | `tutoria/web/` |
| RNF4 · Acceso desde el celular y modelo abierto opcional | interfaz responsiva; `TUTORIA_LLM=openai_compat` con Ollama |
| RNF5 · Módulo de uso ético y alfabetización en IA | `tutoria/ethics.py`, `data/material/10_uso_etico_ia.md` |
| RNF6 a RNF9 · Trazabilidad, explicabilidad, versionado y disponibilidad | `tutoria/trazabilidad.py`, `tutoria/service.py` |

### Funcionalidades pedagógicas

- **Errores conceptuales.** Cuando el estudiante pega código o un mensaje de error, TutorIA busca la causa probable con reglas y análisis sintáctico (AST), sin ejecutar el código. Detecta 15 casos: asignación (`=`) en lugar de comparación (`==`), acumulador reiniciado dentro del ciclo o sin valor inicial, producto que empieza en 0, `range` que no incluye el último valor, `return` dentro del ciclo, `while` que no cambia su condición, `print` en lugar de `return`, recursión sin caso base, y errores de sintaxis, nombre, tipo, división por cero e índice. Desde N1 agrega una **pregunta** sobre el concepto, nunca la corrección.
- **Reflexión de cierre.** Si el estudiante dice que ya lo resolvió (o pulsa *Ya lo resolví*), TutorIA le pregunta qué falló, qué aprendió y dónde aplicaría la idea. La respuesta queda guardada en su progreso.
- **Andamiaje metacognitivo** (apagado por defecto en el código; se activa con `TUTORIA_METACOGNITION=1` y está activo en la demo). Antes de subir a N2 o N3 pide al estudiante qué intentó, qué esperaba y qué observó. La reflexión se puede omitir escribiendo «omitir» y una razón, que queda registrada. Al cerrar el ejercicio pregunta qué cambió y cómo comprobaría la solución con otro caso. El almacén calcula la relación entre la reflexión, el nivel de pista, la resolución y la transferencia.
- **Trazabilidad** (siempre activa). Un fallo del modelo no cuenta como intento; cada interacción guarda su traza; el sistema explica por qué asignó un nivel; y se versionan los prompts, las reglas, la taxonomía de errores, el grafo de conceptos y los ejercicios (hashes por grupo), conservando la versión usada en cada interacción.
- **Trazabilidad visible.** Bajo cada respuesta, el estudiante puede abrir *¿Por qué recibí esta ayuda?* y leer la explicación del nivel asignado. La pestaña *Mi historial* lista, para el ejercicio actual, la fecha, el nivel, la intención, la explicación y las fuentes de cada interacción, con un resumen corto de la consulta. El panel docente incluye *Trazas recientes*, con filtro por ejercicio y un detalle plegable del filtro de salida, las fuentes, los errores conceptuales y las versiones abreviadas. Ninguna de estas vistas muestra identificadores de estudiantes.
- **Mapa de conocimientos y ruta.** Cada ejercicio está ligado a conceptos (`concepts` en `data/exercises.json`). El estudiante ve qué temas domina, cuáles están en progreso y cuáles necesitan práctica, con material y ejercicios recomendados.
- **Panel docente.** Datos agregados del grupo: niveles de pista usados, errores conceptuales más frecuentes, temas que necesitan refuerzo, actividad por ejercicio, dudas recientes, trazas explicadas y estadísticas de metacognición.
- **Módulo de uso ético.** Cinco ideas breves y un cuestionario de tres preguntas. Con `TUTORIA_REQUIRE_ONBOARDING=true`, el chat no se habilita hasta completarlo.

### Material del curso (`data/material/`)

- `01` a `06`: guías por tema (variables, condicionales, bucles, funciones, cadenas y listas, errores comunes).
- `07_metodo_resolucion.md`: guía de cinco pasos para resolver un ejercicio.
- `08_trazas_y_depuracion.md`: cómo hacer una traza y errores de lógica frecuentes.
- `09_rubricas.md`: rúbricas de los 10 ejercicios, sin soluciones.
- `10_uso_etico_ia.md`: uso responsable de la IA.

Todo el material se indexa al arrancar. Con ChromaDB, si un archivo cambia, el índice se reconstruye solo.

---

## Ejecutar en local

**Requisitos.** Python 3.11 o superior. SQLite viene incluido con Python. La primera vez que se usa ChromaDB se descarga el modelo de embeddings `paraphrase-multilingual-MiniLM-L12-v2` (unos 470 MB); sin conexión, usa `TUTORIA_RETRIEVER=tfidf`.

**Instalación.**

```bash
python -m venv .venv

# Linux/macOS
source .venv/bin/activate

# Windows PowerShell
.venv\Scripts\Activate.ps1

pip install -r requirements-dev.txt
cp .env.example .env      # en Windows: copy .env.example .env
```

**Ejecución.**

```bash
python -m tutoria.api_fastapi
```

- Estudiante: http://127.0.0.1:8000/
- Panel docente: http://127.0.0.1:8000/docente
- Documentación de la API: http://127.0.0.1:8000/docs

**Flujo del estudiante.** Ingresa con su código de acceso, completa el módulo de uso responsable, elige un ejercicio y conversa con TutorIA. Bajo cada respuesta puede abrir *¿Por qué recibí esta ayuda?*; en *Mi progreso* ve su mapa de conocimientos y su ruta recomendada, y en *Mi historial* un resumen de las trazas del ejercicio actual. El frontend guarda el token en `sessionStorage` y lo envía como `Authorization: Bearer` en cada llamada; si una llamada devuelve 401, vuelve a la pantalla de ingreso. En desarrollo, con `TUTORIA_AUTH_REQUIRED=0`, no se pide código.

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

API compatible con OpenAI (configuración de la demo, Qwen servido por Groq):

```bash
TUTORIA_LLM=openai_compat
TUTORIA_LLM_BASE_URL=https://api.groq.com/openai/v1
TUTORIA_LLM_MODEL=qwen/qwen3.8-27b
TUTORIA_LLM_API_KEY=tu_clave
```

### Otras formas de uso

- **Terminal:** `python -m tutoria.cli --exercise ej04 --student demo`
- **Servidor sin dependencias:** `python -m tutoria.server` expone las mismas rutas JSON con la biblioteca estándar, sin la interfaz web.

### Pruebas

```bash
pytest
```

Las pruebas no necesitan red: ChromaDB se prueba con embeddings deterministas y el servicio con el recuperador TF-IDF.

### Configuración

Todas las variables están en `.env.example`. Las principales:

| Variable | Uso | Valor por defecto |
| --- | --- | --- |
| `TUTORIA_ENV` | `development` o `production` | `development` |
| `TUTORIA_LLM` | `mock` u `openai_compat` | `mock` |
| `TUTORIA_LLM_BASE_URL`, `TUTORIA_LLM_MODEL`, `TUTORIA_LLM_API_KEY` | Conexión al modelo de lenguaje | — |
| `TUTORIA_RETRIEVER` | `chroma` (principal) o `tfidf` (sin internet, ligero) | `chroma` |
| `TUTORIA_METACOGNITION` | `1` activa el andamiaje metacognitivo | `0` |
| `TUTORIA_REQUIRE_ONBOARDING` | Exige el módulo de uso ético antes del chat | `true` en `.env.example` |
| `TUTORIA_TEACHER_TOKEN` | Clave del panel docente; obligatoria en producción | vacía |
| `TUTORIA_AUTH_REQUIRED` | Exige token de estudiante en `/chat`, `/progress` y `/trace`; obligatoria en producción | `0` |
| `TUTORIA_AUTH_SECRET` | Secreto para firmar códigos y tokens; obligatorio y propio en producción | valor de ejemplo |
| `TUTORIA_TOKEN_TTL_HOURS` | Vigencia del token de estudiante, en horas | `12` |
| `TUTORIA_LOGIN_RATE_LIMIT` | Intentos de login por IP y minuto | `10` |
| `TUTORIA_TRACE_RATE_LIMIT` | Solicitudes a `/trace` por IP y minuto | `30` |
| `TUTORIA_TRACE_DETAIL` | Permite `detail=true` en trazas (se ignora en producción) | `0` |
| `TUTORIA_TRACE_RETENTION_DAYS` | Días que se conservan trazas e interacciones; se purgan al arrancar | `90` |
| `TUTORIA_SALT` | Sal de seudonimización; en producción la app no arranca con la de ejemplo | valor de ejemplo |
| `TUTORIA_DB` | Ruta de la base SQLite | `data/tutoria.db` |
| `TUTORIA_MAX_CODE_LINES` | Líneas máximas de código por bloque | `5` |
| `TUTORIA_SIMILARITY_THRESHOLD` | Umbral de similitud con la solución | `0.85` |
| `TUTORIA_MAX_REGENERATIONS` | Regeneraciones antes de usar la plantilla | `2` |
| `TUTORIA_TOP_K` | Fragmentos recuperados por consulta | `3` |

---

## API

| Método | Ruta | Uso |
| --- | --- | --- |
| `GET` | `/health` | Estado del servicio |
| `GET` | `/exercises`, `/exercises/{exercise_id}` | Lista y detalle de ejercicios |
| `POST` | `/auth/login` | Cambia el código de acceso por un token de estudiante |
| `POST` | `/chat` | Envía un mensaje al tutor (requiere Bearer con la autenticación activa) |
| `GET` / `POST` | `/onboarding`, `/onboarding/status` | Módulo de uso ético |
| `GET` | `/progress` | Mapa de conocimientos y ruta del estudiante (requiere Bearer) |
| `GET` | `/trace` | Resumen de las trazas del estudiante (requiere Bearer); `detail=true` solo si `TUTORIA_TRACE_DETAIL=1` |
| `GET` | `/teacher/summary`, `/teacher/dashboard` | Datos agregados del grupo (requieren token docente) |
| `GET` | `/teacher/traces` | Trazas sin identificadores, con filtro por ejercicio y límite (requieren token docente) |

Con la autenticación activa, la identidad sale del token: si el cuerpo o la consulta envían otro `student_id` se responde 403, y un token ausente, inválido o vencido responde 401. El login y `/trace` tienen límites de tasa por IP. Con `TUTORIA_AUTH_REQUIRED=0` (solo desarrollo y pruebas), `/chat`, `/progress` y `/trace` aceptan `student_id` sin token. La documentación interactiva completa está en `/docs`.

---

## Privacidad y seguridad

- **Seudonimización.** Los identificadores de estudiante se seudonimizan con sal (`TUTORIA_SALT`) y se limpian datos personales en las consultas.
- **Acceso de estudiantes.** Cada estudiante recibe un código de acceso con la forma `<id>.<firma>`: el id es aleatorio y la firma es un HMAC-SHA256 del id con `TUTORIA_AUTH_SECRET`. El servidor no guarda los códigos, solo verifica la firma con `hmac.compare_digest`. El código se cambia por un token firmado con vencimiento, y la identidad sale del token, no de un `student_id` que el cliente pueda elegir.
- **Panel docente.** Usa un token distinto (`X-Teacher-Token`) y muestra solo datos agregados y trazas sin identificadores.
- **Trazas.** Por defecto, `/trace` y `/teacher/traces` devuelven solo metadatos y un resumen, sin el texto completo de la consulta ni de la respuesta. El detalle requiere `detail=true` y `TUTORIA_TRACE_DETAIL=1` en un entorno que no sea producción.
- **Registros.** El registro de accesos guarda fecha, ruta y resultado, nunca el código, el token ni el `student_id`. El access log de Uvicorn está desactivado para que las query strings no queden en los logs.
- **Retención.** Las trazas e interacciones más antiguas que `TUTORIA_TRACE_RETENTION_DAYS` se eliminan al arrancar.
- **Claves.** No se almacenan claves ni tokens en el repositorio; se definen como variables de entorno.

---

## Evaluación técnica

Se compararon dos condiciones sobre las mismas 60 consultas (data/bank_consultas.json): **TutorIA** completo y una **línea base** que es el mismo modelo sin política de pistas, sin recuperación y sin filtro. Las 120 respuestas se calificaron a ciegas por dos evaluadores; las hojas y la clave están en `calificacion/`.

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

**Limitaciones.** Las 60 consultas corresponden al nivel N0, por lo que no se probaron N2 y N3 ni la reflexión previa. El intervalo de confianza de la fuga de TutorIA llega a 6,0 %, así que con esta muestra no se puede afirmar que cumpla la meta del 5 %. La latencia no cumple la meta. La línea base no incluye una instrucción de evitar soluciones, por lo que la comparación mide el sistema completo y no aísla el aporte del filtro. Los detalles están en el artículo.

**Reproducir la evaluación.**

```bash
# 1. Ejecutar las 60 consultas con TutorIA y con la línea base (mismo modelo, sin guardarraíles)
python -m tutoria.evaluation run --condition both --out resultados.csv

# 2. Dos evaluadores califican la hoja (ocultando la columna "condition")

# 3. Calcular las métricas de la Tabla 6 del artículo
python -m tutoria.evaluation score resultados_calificado.csv
```

Con el modelo simulado, las métricas de fuga y latencia no son válidas: la evaluación debe ejecutarse con el modelo real.

---

## Despliegue

La demo corre en **Render** (plan gratuito, Docker con `Dockerfile.render`), con recuperación TF-IDF y sin torch para caber en 512 MB de memoria. Las diferencias frente al stack completo del artículo (ChromaDB y embeddings multilingües) están en [`RENDER.md`](RENDER.md).

**Variables obligatorias en producción.** La aplicación no arranca sin ellas:

```text
TUTORIA_ENV=production
TUTORIA_AUTH_REQUIRED=1
TUTORIA_AUTH_SECRET=<valor aleatorio largo y secreto>
TUTORIA_TEACHER_TOKEN=<clave del panel docente>
TUTORIA_SALT=<sal propia>
```

**Códigos de estudiante.** Se generan con el mismo `TUTORIA_AUTH_SECRET` del servidor:

```bash
python -m tutoria.codes --n 30
```

Para un curso real, conviene entregar un código por estudiante por un canal privado y no publicarlos. Si un código se filtra, basta cambiar `TUTORIA_AUTH_SECRET` y generar códigos nuevos: los anteriores dejan de funcionar.

**Persistencia.** En el plan gratuito el sistema de archivos es efímero y la base SQLite (`data/tutoria.db`) se pierde en cada despliegue o reinicio. Para conservarla se necesita un disco persistente y `TUTORIA_DB=/var/data/tutoria.db` (ver `RENDER.md`).

---

## Estructura del repositorio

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
  codes.py           generador de códigos (python -m tutoria.codes --n 30)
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
Dockerfile           imagen con el stack completo (ChromaDB + embeddings)
Dockerfile.render    imagen ligera para Render (TF-IDF, sin torch)
requirements.txt     dependencias del stack completo
requirements-render.txt  dependencias del stack ligero
render.yaml          definición del servicio en Render
RENDER.md            diferencias respecto al artículo y notas de despliegue
CAMBIOS.md           registro de cambios
```

---

## Estado y trabajo futuro

Este es un prototipo de investigación (v0.2). Está pensado para un curso introductorio de Python y todavía no se ha validado con estudiantes. Está previsto:

- Ejercicios de ordenar bloques (Parsons) y de trazas de ejecución.
- Grafo de conocimiento con prerrequisitos y modelo del estudiante con dominio estimado e incertidumbre.
- Diagnóstico de errores con ejecución del código en un entorno aislado (sandbox), taxonomía editable y revisión docente.
- Analíticas del proceso de aprendizaje ampliadas, con filtros y tamaño mínimo de grupo.
- Recuperación espaciada e intercalado de conceptos y errores resueltos.
- Piloto con estudiantes para medir el efecto del andamiaje metacognitivo y del asistente en el aprendizaje.
- Reducción de la latencia (medición por etapas, reintentos acotados y un plan de modelo dedicado o inferencia local).

## Cómo citar

Mejía Consuegra, V., Bolivar Sanchez, M., & Urrea Correa, B. A. (2026). *TutorIA: diseño de un asistente de inteligencia artificial generativa con guardarraíles pedagógicos para la enseñanza de programación en educación superior*. CIEIN 2026.

## Autoras y contacto

Valentina Mejía Consuegra · Manuela Bolivar Sanchez · Bibiana Astrid Urrea Correa.
Grupo de Investigación GIISTA, Tecnológico de Antioquia – Institución Universitaria, Medellín, Colombia.
