from __future__ import annotations

import logging

from .config import DEFAULT_SALT, Settings
from .llm import LLMClient, build_llm_from_env
from .retrieval import Retriever, build_retriever
from .service import TutorService, load_exercises
from .store import Store

logger = logging.getLogger(__name__)


def build_service(settings: Settings | None = None, llm: LLMClient | None = None,
                  store: Store | None = None, retriever: Retriever | None = None) -> TutorService:
    settings = settings or Settings()
    settings.validate()

    if not settings.exercises_path.is_file():
        raise FileNotFoundError(
            f"No se encontró el banco de ejercicios en {settings.exercises_path}. "
            "Crea data/exercises.json o define TUTORIA_EXERCISES."
        )
    if not settings.material_dir.is_dir():
        raise FileNotFoundError(
            f"No se encontró el material del curso en {settings.material_dir}. "
            "Crea data/material/ o define TUTORIA_MATERIAL_DIR."
        )
    if settings.pseudonym_salt == DEFAULT_SALT:
        logger.warning(
            "TUTORIA_SALT usa el valor por defecto; define una sal propia antes de desplegar (RNF2)."
        )

    if retriever is None:
        if settings.retriever_backend == "chroma":
            logger.info(
                "Indexando material con ChromaDB (modelo %s, fragmentos de %d caracteres, solapamiento %d).",
                settings.embedding_model, settings.chunk_size, settings.chunk_overlap,
            )
        else:
            logger.warning("TUTORIA_RETRIEVER=tfidf: se usa el recuperador TF-IDF de respaldo, no ChromaDB.")
        retriever = build_retriever(settings)

    service = TutorService(
        settings=settings,
        store=store or Store(settings.db_path, busy_timeout_ms=settings.db_busy_timeout_ms),
        retriever=retriever,
        llm=llm or build_llm_from_env(),
        exercises=load_exercises(settings.exercises_path),
    )
    # Retención: al arrancar se eliminan las trazas e interacciones más antiguas.
    purged = service.store.purge_old_traces(settings.trace_retention_days)
    if purged:
        logger.info("Retención de trazas: %d registros antiguos eliminados.", purged)
    return service
