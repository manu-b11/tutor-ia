# TutorIA — prototipo v0

Asistente conversacional para cursos introductorios de programación (Python) que guía con **pistas graduadas**
en lugar de entregar soluciones. Implementa el diseño de la propuesta CIEIN 2026: motor de política pedagógica,
recuperación sobre el material del curso, modelo de lenguaje intercambiable y filtro de salida.

## Requisitos

- **Python 3.11 o superior** (el paper declara 3.11; el proyecto también se probó en 3.14).
- SQLite viene incluido con Python; no hay que instalar un servidor de base de datos.
- No se necesita red para las pruebas ni para el modelo simulado por defecto.

## Instalación

```bash
python -m venv .venv
# Linux/macOS
source .venv/bin/activate
# Windows PowerShell
# .venv\Scripts\Activate.ps1

pip install -r requirements-dev.txt
```

`requirements.txt` contiene las dependencias de ejecución (FastAPI, Uvicorn, Pydantic, scikit-learn,
requests y python-dotenv). `requirements-dev.txt` agrega pytest y httpx para las pruebas de la API.

## Configuración

Copia el archivo de ejemplo y ajusta los valores:

```bash
# Linux/macOS
cp .env.example .env
# Windows
copy .env.example .env
```

Variables principales:

| Variable | Valor por defecto | Uso |
|---|---|---|
| `TUTORIA_ENV` | `development` | `production` activa validaciones estrictas |
| `TUTORIA_HOST` / `TUTORIA_PORT` | `127.0.0.1` / `8000` | Servidor FastAPI |
| `TUTORIA_LOG_LEVEL` | `info` | Nivel de log de Uvicorn |
| `TUTORIA_CORS_ORIGINS` | orígenes locales de 3000 y 5173 | Orígenes permitidos, separados por comas |
| `TUTORIA_DB` | `data/tutoria.db` | Ruta de SQLite (o `:memory:`) |
| `TUTORIA_DB_TIMEOUT_MS` | `5000` | `busy_timeout` de SQLite |
| `TUTORIA_SALT` | `cambiar-esta-sal` | Sal de seudonimización (RNF2) |
| `TUTORIA_EXERCISES` | `data/exercises.json` | Banco de ejercicios |
| `TUTORIA_MATERIAL_DIR` | `data/material` | Material del curso para RAG |
| `TUTORIA_MAX_CODE_LINES` | `5` | Límite de líneas del filtro |
| `TUTORIA_SIMILARITY_THRESHOLD` | `0.85` | Umbral de similitud con soluciones |
| `TUTORIA_MAX_REGENERATIONS` | `2` | Regeneraciones antes de la plantilla |
| `TUTORIA_TOP_K` | `3` | Fragmentos recuperados |
| `TUTORIA_MIN_RETRIEVAL_SCORE` | `0.05` | Puntaje mínimo de recuperación |
| `TUTORIA_HISTORY_TURNS` | `3` | Turnos previos enviados al modelo |

Las rutas relativas se resuelven contra la raíz del proyecto, no contra el directorio desde el que
se lanza el proceso. El archivo `.env` está en `.gitignore`; **nunca** versiones credenciales.

> **Importante (RNF2):** cambia `TUTORIA_SALT` antes de desplegar. Si `TUTORIA_ENV=production`
> y la sal sigue siendo la de ejemplo, la aplicación se niega a arrancar.

## Ejecución

```bash
# API FastAPI (recomendada; recarga automática en desarrollo)
uvicorn tutoria.api_fastapi:app --reload

# Alternativa sin uvicorn como comando externo
python -m tutoria.api_fastapi

# API con la biblioteca estándar (sin FastAPI)
python -m tutoria.server --port 8000

# Chat por terminal
python -m tutoria.cli --exercise ej04
```

Rutas de la API:

- `GET /health` — comprueba también que SQLite responde.
- `GET /exercises` — ejercicios disponibles.
- `POST /chat` — `{"student_id": "...", "exercise_id": "ej04", "message": "..."}`.
- `GET /teacher/summary[?exercise_id=ej04]` — resumen para el docente (RF5).

La documentación interactiva de FastAPI queda en `/docs`.

## Pruebas

```bash
python -m pytest -q
```

Las pruebas no necesitan red ni un modelo real: usan `MockLLM`. Cubren intención, política, recuperación,
filtro de salida, servicio, servidor estándar, evaluación, configuración, SQLite y API FastAPI.

## Cómo fluye una consulta

1. **Limpieza de datos personales** (correos y teléfonos) antes de tocar el modelo (RNF2).
2. **Intención** (`intent.py`): reglas simples; si no deciden, el modelo clasifica. Cuatro clases:
   solicitud de solución, duda conceptual, depuración y otra.
3. **Política** (`policy.py`): nivel N0→N3 según los intentos del estudiante en ese ejercicio; sube un
   nivel por consulta. Tras N3 sugiere al docente.
4. **Recuperación** (`retrieval.py`): fragmentos del material del curso, con cita de sección (RF4).
5. **Generación** (`llm.py`, `prompts.py`): el prompt describe el comportamiento exacto de cada nivel.
6. **Filtro** (`guard.py`): bloquea bloques de más de 5 líneas y similitud ≥ 0,85 con las soluciones del
   docente. Si hay fuga, regenera con instrucción más estricta (hasta 2 veces); si persiste, responde con
   plantilla del nivel.

## Estructura

```text
tutoria/
  api_fastapi.py   API FastAPI (create_app + lifespan + CORS)
  server.py        API con la biblioteca estándar
  cli.py           chat por terminal
  config.py        configuración centralizada y validación
  factory.py       construcción del servicio y comprobación de datos
  service.py       flujo de una consulta
  store.py         SQLite (WAL, seudonimización, resumen docente)
  retrieval.py     recuperación TF-IDF sobre data/material
  intent.py        clasificación de intención
  policy.py        escalera N0-N3
  prompts.py       prompts y plantillas
  guard.py         filtro de salida
  privacy.py       limpieza de datos personales
  evaluation.py    banco de 60 consultas y métricas
  stats.py         Wilson, kappa, percentiles
data/
  exercises.json   10 ejercicios de ejemplo
  material/*.md    material de ejemplo
  bank_consultas.json
tests/
```

## Evaluación técnica (banco de 60 consultas)

`data/bank_consultas.json`: 60 consultas sobre los 10 ejercicios (20 solicitudes directas, 20 dudas
conceptuales y 20 depuraciones). Los 20 códigos con error se comprobaron: todos fallan de verdad contra
casos de prueba.

```bash
python -m tutoria.evaluation run --condition both --level 0 --out resultados.csv
python -m tutoria.evaluation run --condition tutoria --level 3 --out n3.csv
python -m tutoria.evaluation score resultados_calificado.csv
```

`run` deja en la hoja las columnas `rater1_*` y `rater2_*` en blanco: dos evaluadores marcan fuga (0/1),
pertinencia (1–4) y exactitud (0/1), **ocultando la columna `condition`**. `score` aplica reglas
conservadoras (fuga si cualquiera la marca, exacta solo si ambos) y reporta kappa y el intervalo de Wilson.
Con 60 consultas, aun con 0 fugas el límite superior del IC95 es ≈ 6 %, por lo que la meta «≤ 5 %» no se
puede afirmar solo con este banco.

La fuga automática (`auto_leak`) usa el mismo detector que el filtro, así que para TutorIA sale sesgada a
la baja: la cifra que se reporta debe venir de la calificación humana.

## Requisitos del paper y estado

| Requisito | Estado |
|---|---|
| RF1. No entregar soluciones completas | Implementado (`guard.py`, prompts) |
| RF2. Escalar ayuda N0–N3 | Implementado (`policy.py`) |
| RF3. Preguntas socráticas | Implementado en prompts; falta validación con estudiantes |
| RF4. Responder con material del curso y citarlo | Implementado con TF-IDF; ChromaDB queda pendiente |
| RF5. Registrar interacciones para el docente | Implementado (`store.py`, `/teacher/summary`) |
| RNF1. Transparencia (declarar IA y límites) | Parcial: falta exponerlo en la interfaz |
| RNF2. Privacidad y seudonimización | Implementado; sal obligatoria en producción |
| RNF3. Bajo esfuerzo y respuesta < 6 s | API lista; falta frontend y medición con modelo real |
| RNF4. Acceso equitativo / modelo abierto | Soportado por `openai_compat`; falta interfaz web móvil |
| RNF5. Módulo de uso ético | Pendiente |
| Stack FastAPI + SQLite + Python 3.11 | Configurado y probado en esta intervención |
| ChromaDB | **No implementado en esta fase** (decisión explícita) |

## Qué falta o es provisional

- **ChromaDB / embeddings multilingües:** la recuperación usa TF-IDF. La interfaz `search` ya es la misma,
  así que se puede cambiar sin tocar el resto. No se implementa en esta intervención.
- **Modelo real:** `OpenAICompatLLM` no se ha ejecutado contra un servidor real; las pruebas usan modelos
  simulados. Antes de depender de él, prueba una conversación real.
- **Filtro de similitud:** usa tokens normalizados + `difflib`, no embeddings semánticos. El umbral 0,85
  es un valor inicial; hay que calibrarlo con el banco de 60 consultas.
- **Límites del filtro:** solo revisa bloques de código con ```; no detecta fuga acumulada en varias
  respuestas ni código escrito en texto plano.
- **Contador de intentos:** cuenta consultas, no intentos reales; un estudiante puede escribir cualquier
  cosa para subir de nivel.
- **Frontend:** no incluido todavía.
- **Transparencia (RNF1) y módulo ético (RNF5):** pendientes de diseño e implementación.
- El texto de las consultas se guarda en SQLite (para que el docente vea dudas frecuentes); los
  identificadores de estudiante se guardan seudonimizados.

## Reemplazar los datos de ejemplo

- `data/exercises.json`: **los 10 ejercicios son de ejemplo**. Sustitúyelos por los reales, con una o más
  soluciones de referencia cada uno (el filtro las usa).
- `data/material/*.md`: material de ejemplo. Un fragmento por encabezado; el nombre del archivo y el
  título salen en la cita.
#   t u t o r - i a  
 