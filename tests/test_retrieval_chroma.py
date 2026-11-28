import hashlib
import math
import re

import pytest
from chromadb.api.types import Documents, EmbeddingFunction, Embeddings

from tutoria.config import ROOT, Settings
from tutoria.llm import MockLLM
from tutoria.retrieval import (ChromaRetriever, TfidfRetriever, build_retriever, load_markdown_chunks,
                               split_markdown)
from tutoria.service import TutorService, load_exercises
from tutoria.store import Store


class HashingEmbeddingFunction(EmbeddingFunction):
    """Embedding determinista para pruebas, sin descargar modelos.

    No pretende ser semántico: comparte dimensiones entre palabras iguales,
    suficiente para verificar indexación, metadatos y búsqueda en ChromaDB.
    """

    def __init__(self, dimension: int = 256):
        self.dimension = dimension

    def __call__(self, input: Documents) -> Embeddings:
        vectors = []
        for text in input:
            vector = [0.0] * self.dimension
            for token in re.findall(r"[a-záéíóúñü0-9_]+", text.lower()):
                digest = hashlib.sha256(token.encode("utf-8")).digest()
                vector[int.from_bytes(digest[:4], "big") % self.dimension] += 1.0
            norm = math.sqrt(sum(value * value for value in vector)) or 1.0
            vectors.append([value / norm for value in vector])
        return vectors


@pytest.fixture
def chunks():
    return load_markdown_chunks(ROOT / "data" / "material", chunk_size=800, chunk_overlap=120)


def test_markdown_chunking_splits_long_sections_with_overlap():
    text = "# Título\n\n## Sección\n\n" + " ".join(f"palabra{i}" for i in range(300))
    chunks = split_markdown("doc", text, chunk_size=200, chunk_overlap=40)
    assert len(chunks) > 1
    assert all(chunk.section == "Sección" for chunk in chunks)
    assert [chunk.chunk_index for chunk in chunks] == list(range(len(chunks)))
    assert all(len(chunk.text) <= 200 for chunk in chunks)
    assert chunks[0].text.split()[-1] in chunks[1].text


def test_chroma_indexes_chunks_and_preserves_metadata(chunks):
    retriever = ChromaRetriever(chunks, embedding_function=HashingEmbeddingFunction())
    try:
        assert retriever.count == len(chunks)
        hits = retriever.search("cómo funciona range en un for", k=3, min_score=0.0)
        assert hits
        # Con el material ampliado (guías y rúbricas) la sección de bucles debe estar entre los primeros resultados.
        best, score = next((chunk, sc) for chunk, sc in hits if chunk.source == "03_bucles")
        assert best.citation.startswith("03_bucles › ")
        assert best.path == "03_bucles.md"
        assert isinstance(best.chunk_index, int)
        assert 0.0 <= score <= 1.0
    finally:
        retriever.close()


def test_chroma_search_filters_by_minimum_score(chunks):
    retriever = ChromaRetriever(chunks, embedding_function=HashingEmbeddingFunction())
    try:
        assert retriever.search("xyzqw plmokn", k=3, min_score=0.99) == []
        assert retriever.search("   ", k=3, min_score=0.0) == []
    finally:
        retriever.close()


def test_chroma_persists_and_reuses_index(tmp_path, chunks):
    path = tmp_path / "chroma"
    retriever = ChromaRetriever(
        chunks, embedding_function=HashingEmbeddingFunction(), persist_directory=path,
        collection_name="tutoria_test", fingerprint="huella-1",
    )
    count = retriever.count
    retriever.close()

    reopened = ChromaRetriever(
        chunks, embedding_function=HashingEmbeddingFunction(), persist_directory=path,
        collection_name="tutoria_test", fingerprint="huella-1",
    )
    try:
        assert reopened.count == count
    finally:
        reopened.close()


def test_chroma_rebuilds_when_material_changes(tmp_path, chunks):
    path = tmp_path / "chroma"
    retriever = ChromaRetriever(
        chunks, embedding_function=HashingEmbeddingFunction(), persist_directory=path,
        collection_name="tutoria_test", fingerprint="huella-1",
    )
    old_count = retriever.count
    retriever.close()

    changed = chunks + [split_markdown("nuevo", "## Nueva sección\n\nContenido nuevo.")[0]]
    rebuilt = ChromaRetriever(
        changed, embedding_function=HashingEmbeddingFunction(), persist_directory=path,
        collection_name="tutoria_test", fingerprint="huella-2",
    )
    try:
        assert rebuilt.count == old_count + 1
    finally:
        rebuilt.close()


def test_chroma_integrates_with_tutor_service(chunks):
    settings = Settings(db_path=":memory:", pseudonym_salt="sal-de-prueba", retriever_backend="tfidf")
    retriever = ChromaRetriever(chunks, embedding_function=HashingEmbeddingFunction())
    service = TutorService(
        settings=settings,
        store=Store(":memory:"),
        retriever=retriever,
        llm=MockLLM(),
        exercises=load_exercises(settings.exercises_path),
    )
    try:
        reply = service.handle("ana", "ej04", "¿cómo funciona range en un for?")
        assert reply.sources
        assert any(source.startswith("03_bucles") for source in reply.sources)
        assert "Material del curso:" in reply.reply
    finally:
        service.close()


def test_build_retriever_uses_tfidf_when_explicitly_configured():
    settings = Settings(retriever_backend="tfidf")
    assert isinstance(build_retriever(settings), TfidfRetriever)


def test_build_retriever_uses_chroma_with_injected_embeddings(tmp_path):
    settings = Settings(
        retriever_backend="chroma",
        chroma_dir=tmp_path / "chroma",
        chunk_size=800,
        chunk_overlap=120,
    )
    retriever = build_retriever(settings, embedding_function=HashingEmbeddingFunction())
    try:
        assert isinstance(retriever, ChromaRetriever)
        assert retriever.count > 0
    finally:
        retriever.close()
