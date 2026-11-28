# TutorIA — prototipo v0.2

Asistente conversacional para cursos introductorios de programación (Python) que guía con **pistas graduadas** en lugar de entregar soluciones. Implementa el diseño de la propuesta CIEIN 2026: motor de política pedagógica, recuperación sobre el material del curso (ChromaDB), modelo de lenguaje intercambiable y filtro de salida. Incluye la interfaz web del estudiante, el panel docente y el módulo de uso ético.

---

## Despliegue público

| Recurso | URL |
| --- | --- |
| Interfaz del estudiante | <https://tutor-ia-oxwe.onrender.com/app/> |
| Panel docente | <https://tutor-ia-oxwe.onrender.com/app/docente.html> |
| Documentación de la API | <https://tutor-ia-oxwe.onrender.com/docs> |
| Estado del servicio | <https://tutor-ia-oxwe.onrender.com/health> |
| Panel de Render | <https://dashboard.render.com/web/srv-dc55ilui0phs73cg1vag> |

El servicio corre en **Render** (plan Free, Docker con `Dockerfile.render`) y usa **Qwen** (`qwen/qwen3.8-27b`) servido por **Groq** mediante `TUTORIA_LLM=openai_compat`. La recuperación en producción es **TF-IDF** (`TUTORIA_RETRIEVER=tfidf`); las diferencias respecto al stack del paper están documentadas en [`RENDER.md`](RENDER.md).

Limitaciones del plan Free:

- El servicio se duerme por inactividad; el primer acceso tras un periodo de reposo puede tardar entre 30 y 60 segundos.
- El sistema de archivos es efímero: la base SQLite (`data/tutoria.db`) se pierde en cada deploy o reinicio. Para conservarla, añade un disco persistente y define `TUTORIA_DB=/var/data/tutoria.db` (ver [`RENDER.md`](RENDER.md)).
- El token del panel docente está en Render → servicio `tutor-ia` → *Environment* → `TUTORIA_TEACHER_TOKEN`.

---

## Qué incluye

| Requisito o componente | Dónde está |
| --- | --- |
| RF1 · No entregar soluciones completas | `tutoria/guard.py` (filtro de salida), `tutoria/prompts.py` |
| RF2 · Escalera de pistas N0–N3 | `tutoria/policy.py` |
| RF3 · Preguntas socráticas y reflexión | `tutoria/prompts.py`; cierre y reflexión en `tutoria/service.py` |
| RF4 · Respuestas basadas en el material (RAG con ChromaDB) | `tutoria/retrieval.py`, `data/material/` |
| RF5 · Registro de interacciones y panel docente | `tutoria/store.py`, `tutoria/progress.py`, `tutoria/web/docente.html` |
| RNF1 · Transparencia | módulo inicial y aviso en la interfaz |
| RNF2 · Privacidad (seudonimización y limpieza de datos personales) | `tutoria/store.py`, `tutoria/privacy.py` |
| RNF3 · Interfaz simple | `tutoria/web/` |
| RNF4 · Acceso desde el celular y modelo abierto opcional | interfaz responsiva; `TUTORIA_LLM=openai_compat` con Ollama |
| RNF5 · Módulo de uso ético y alfabetización en IA | `tutoria/ethics.py`, `data/material/10_uso_etico_ia.md` |
| Detección de errores conceptuales | `tutoria/misconceptions.py` |
| Mapa de conocimientos y ruta personalizada | `tutoria/concepts.py`, `tutoria/progress.py` |
| Evaluación técnica (Fase A) | `tutoria/evaluation.py`, `data/bank_consultas.json` |

### Material del curso (`data/material/`)

- `01` a `06`: guías por tema (variables, condicionales, bucles, funciones, cadenas y listas, errores comunes).
- `07_metodo_resolucion.md`: guía de cinco pasos para resolver un ejercicio.
- `08_trazas_y_depuracion.md`: cómo hacer una traza y errores de lógica frecuentes.
- `09_rubricas.md`: rúbricas de evaluación de los 10 ejercicios. No contienen soluciones.
- `10_uso_etico_ia.md`: uso responsable de la IA.

Todo el material se indexa en ChromaDB al arrancar. Si un archivo cambia, el índice se reconstruye solo.

### Funcionalidades pedagógicas

- **Errores conceptuales.** Cuando el estudiante pega código o un mensaje de error, TutorIA busca la causa probable. Detecta 15 casos: asignación (`=`) en lugar de comparación (`==`), acumulador reiniciado dentro del ciclo o sin valor inicial, producto que empieza en 0, `range` que no incluye el último valor, `return` dentro del ciclo, `while` que no cambia su condición, `print` en lugar de `return`, recursión sin caso base, y errores de sintaxis, nombre, tipo, división por cero e índice. Desde el nivel N1 agrega una **pregunta** sobre el concepto, nunca la corrección.
- **Reflexión de cierre.** Si el estudiante dice que ya lo resolvió (o pulsa *Ya lo resolví*), TutorIA le pregunta qué falló, qué aprendió y dónde aplicaría la idea. La respuesta queda guardada en su progreso.
- **Mapa de conocimientos y ruta.** Cada ejercicio está ligado a conceptos (`concepts` en `data/exercises.json`). El estudiante ve qué temas domina, cuáles están en progreso y cuáles necesitan práctica, con material y ejercicios recomendados.
- **Panel docente.** Muestra datos agregados del grupo: niveles de pista usados, errores conceptuales más frecuentes, temas que necesitan refuerzo, actividad por ejercicio y dudas recientes. No muestra identificadores.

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

- Estudiante: <http://127.0.0.1:8000/>
- Panel docente: <http://127.0.0.1:8000/docente>
- Documentación de la API: <http://127.0.0.1:8000/docs>

Flujo del estudiante: ingresa con su código, completa el módulo de uso responsable (tres preguntas), elige un ejercicio y conversa con TutorIA. En la pestaña *Mi progreso* ve su mapa de conocimientos y su ruta recomendada.

Si `TUTORIA_TEACHER_TOKEN` tiene un valor, el panel docente lo pide antes de mostrar los datos.

### Modelo de lenguaje

Por defecto se usa un **modelo simulado** (`TUTORIA_LLM=mock`) con respuestas fijas por nivel. Sirve para probar el flujo sin red, pero no da respuestas reales.

Para respuestas reales con un modelo abierto local (Ollama):

```bash
ollama pull llama3.1
# en .env
TUTORIA_LLM=openai_compat
TUTORIA_LLM_BASE_URL=http://localhost:11434/v1
TUTORIA_LLM_MODEL=llama3.1
```

Con una API comercial compatible con OpenAI se cambian la URL, el modelo y `TUTORIA_LLM_API_KEY`. Por ejemplo, con Qwen servido por Groq (configuración usada en producción):

```bash
TUTORIA_LLM=openai_compat
TUTORIA_LLM_BASE_URL=https://api.groq.com/openai/v1
TUTORIA_LLM_MODEL=qwen/qwen3.8-27b
TUTORIA_LLM_API_KEY=tu_clave_de_groq
```

### Chat por terminal

```bash
python -m tutoria.cli --exercise ej04 --student demo
```

### Servidor sin dependencias

`python -m tutoria.server` expone las mismas rutas JSON con la biblioteca estándar, pero sin la interfaz web.

---

## Evaluación técnica (Fase A)

```bash
# 1. Ejecutar las 60 consultas con TutorIA y con la línea base (mismo modelo, sin guardarraíles)
python -m tutoria.evaluation run --condition both --out resultados.csv

# 2. Dos evaluadores califican la hoja (ocultando la columna "condition")

# 3. Calcular las métricas de la Tabla 5 del paper
python -m tutoria.evaluation score resultados_calificado.csv
```

Con el modelo simulado, las métricas de fuga y latencia no son válidas. Ejecuta la evaluación con el modelo real.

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
| `TUTORIA_LLM` | `mock` u `openai_compat` | `mock` |
| `TUTORIA_RETRIEVER` | `chroma` (principal) o `tfidf` (sin internet) | `chroma` |
| `TUTORIA_REQUIRE_ONBOARDING` | exige el módulo de uso ético antes del chat | `false` (`true` en `.env.example`) |
| `TUTORIA_TEACHER_TOKEN` | clave del panel docente; obligatoria en producción | vacía |
| `TUTORIA_SALT` | sal de seudonimización; cámbiala antes de desplegar | valor de ejemplo |
| `TUTORIA_MAX_CODE_LINES` | líneas máximas de código por bloque | `5` |
| `TUTORIA_SIMILARITY_THRESHOLD` | umbral de similitud con la solución | `0.85` |

## Estructura

```
tutoria/
  api_fastapi.py     API e interfaz web (servidor principal)
  server.py          API JSON con la biblioteca estándar
  service.py         flujo de una consulta
  intent.py          clasificación de la intención
  policy.py          escalera de pistas
  retrieval.py       RAG con ChromaDB (y TF-IDF de respaldo)
  guard.py           filtro de salida
  misconceptions.py  detector de errores conceptuales
  concepts.py        mapa de conceptos del curso
  progress.py        progreso del estudiante y panel docente
  ethics.py          módulo de uso ético
  store.py           SQLite seudonimizado
  evaluation.py      evaluación técnica
  web/               interfaz del estudiante y panel docente (HTML, CSS y JS sin dependencias)
data/
  exercises.json     10 ejercicios con conceptos y soluciones de referencia
  bank_consultas.json  60 consultas de prueba
  material/          guías, rúbricas y uso ético
tests/               163 pruebas
Dockerfile           imagen con el stack completo del paper (ChromaDB + embeddings)
Dockerfile.render    imagen ligera para Render (TF-IDF, sin torch)
requirements.txt     dependencias del stack completo
requirements-render.txt  dependencias del stack ligero
render.yaml          definición del servicio en Render
RENDER.md            diferencias respecto al paper y notas de despliegue
```
