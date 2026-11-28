# Despliegue en Render (stack ligero)

## Qué cambia respecto al paper

El paper establece **ChromaDB** como base vectorial y **embeddings multilingües**
(`sentence-transformers`) para el RAG. En esta variante de Render se usa
`TUTORIA_RETRIEVER=tfidf`:

- La recuperación pasa a ser **léxica** (TF-IDF con `scikit-learn`) sobre el mismo
  material Markdown de `data/material/`.
- Se eliminan `torch` y `sentence-transformers` del runtime de Render.
- `chromadb` se mantiene instalado solo porque `tutoria/retrieval.py` lo importa a
  nivel de módulo; en modo `tfidf` no se usa para recuperar.
- No hay embeddings semánticos ni búsqueda multilingüe. La recuperación puede fallar
  en paráfrasis o preguntas conceptuales que no compartan vocabulario con el material.
- El resto de la arquitectura no cambia: FastAPI, SQLite, políticas pedagógicas,
  ética/onboarding, metacognición, trazabilidad y panel docente.

Para volver al stack del paper: usar `Dockerfile` + `requirements.txt`,
`TUTORIA_RETRIEVER=chroma` y un plan con al menos 2 GB de RAM.

## Despliegue

1. Sube el repositorio a GitHub.
2. En Render: **New → Blueprint** y selecciona el repo (detecta `render.yaml`).
3. Render crea el servicio `tutor-ia` con `Dockerfile.render`, plan `free` y
   healthcheck en `/health`.
4. Genera valores automáticos para `TUTORIA_SALT` y `TUTORIA_TEACHER_TOKEN`.
5. Ajusta en el panel las variables que necesites (`TUTORIA_LLM`, `TUTORIA_LLM_*`,
   `TUTORIA_REQUIRE_ONBOARDING`, `TUTORIA_METACOGNITION`).

La URL pública se genera automáticamente como `https://<servicio>.onrender.com`.

## Persistencia

El filesystem de Render es efímero. Si necesitas conservar la SQLite entre deploys:

- Añade un disco persistente.
- Monta en `/var/data` (no en `/app/data`, porque taparía `material/`, `chroma/` y
  `exercises.json`).
- Define `TUTORIA_DB=/var/data/tutoria.db`.

## Cuándo subir de plan

El plan `free` tiene 512 MB de RAM y se duerme por inactividad. Si el contenedor
muere por OOM o los arranques en frío son demasiado lentos, cambia a
`0.5c-512mb` (siempre encendido, 512 MB) o `1c-2g` (2 GB).
