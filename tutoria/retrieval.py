"""Recuperación sobre el material del curso (RF4).

El paper establece **ChromaDB** como base vectorial para RAG. La implementación
principal de este módulo es `ChromaRetriever`, que:

- fragmenta el material Markdown por secciones y, si hace falta, por tamaño;
- genera embeddings multilingües con `sentence-transformers`;
- persiste documentos y metadatos en ChromaDB;
- devuelve fragmentos con su cita (archivo › sección) y puntaje de similitud.

`TfidfRetriever` se conserva solo como compatibilidad temporal y como opción
explícita de respaldo (`TUTORIA_RETRIEVER=tfidf`) para entornos sin acceso al
modelo de embeddings. El valor por defecto es ChromaDB.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import chromadb
from chromadb.config import Settings as ChromaSettings
from sklearn.feature_extraction.text import TfidfVectorizer

# ---------------------------------------------------------------------------
# Fragmentación
# ---------------------------------------------------------------------------

# sklearn no trae stopwords en español; lista mínima suficiente para material corto.
SPANISH_STOPWORDS = [
    "a", "al", "algo", "como", "con", "cual", "cuando", "de", "del", "el", "ella", "en", "es", "esta",
    "este", "esto", "la", "las", "lo", "los", "me", "mi", "muy", "no", "para", "pero", "por", "que",
    "se", "si", "sin", "son", "su", "sus", "te", "un", "una", "uno", "y", "ya", "yo", "tu",
]

_HEADING = re.compile(r"^(#{1,6})\s+(.*)$", re.MULTILINE)


@dataclass(frozen=True)
class Chunk:
    source: str       # nombre del archivo, p. ej. "03_bucles"
    section: str      # título de la sección
    text: str
    chunk_index: int = 0
    path: str = ""    # ruta relativa del archivo, para trazabilidad

    @property
    def citation(self) -> str:
        return f"{self.source} › {self.section}"


def _split_text(text: str, chunk_size: int, chunk_overlap: int) -> list[str]:
    """Divide un texto largo respetando párrafos, líneas, frases y espacios."""
    if len(text) <= chunk_size:
        return [text.strip()] if text.strip() else []

    pieces: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        if end < len(text):
            # Busca un corte natural sin quedarse con un fragmento demasiado corto.
            floor = start + max(1, chunk_size // 2)
            for separator in ("\n\n", "\n", ". ", " "):
                cut = text.rfind(separator, floor, end)
                if cut != -1:
                    end = cut + len(separator)
                    break
        piece = text[start:end].strip()
        if piece:
            pieces.append(piece)
        if end >= len(text):
            break
        start = max(end - chunk_overlap, start + 1)
    return pieces


def split_markdown(source: str, text: str, *, chunk_size: int = 800,
                   chunk_overlap: int = 120, path: str = "") -> list[Chunk]:
    """Un fragmento por encabezado; los cuerpos largos se subdividen con solapamiento."""
    matches = list(_HEADING.finditer(text))
    if not matches:
        body = text.strip()
        return [
            Chunk(source, source, piece, index, path)
            for index, piece in enumerate(_split_text(body, chunk_size, chunk_overlap))
        ]

    chunks: list[Chunk] = []
    for i, match in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        section = match.group(2).strip()
        body = text[match.end():end].strip()
        if not body:
            continue
        full_text = f"{section}\n{body}"
        for index, piece in enumerate(_split_text(full_text, chunk_size, chunk_overlap)):
            chunks.append(Chunk(source, section, piece, index, path))
    return chunks


def load_markdown_chunks(directory: Path, *, chunk_size: int = 800,
                         chunk_overlap: int = 120) -> list[Chunk]:
    chunks: list[Chunk] = []
    for file_path in sorted(Path(directory).glob("*.md")):
        chunks.extend(split_markdown(
            file_path.stem,
            file_path.read_text(encoding="utf-8"),
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            path=file_path.name,
        ))
    return chunks


def material_fingerprint(directory: Path, *, chunk_size: int, chunk_overlap: int,
                         embedding_model: str) -> str:
    """Huella del material y de la configuración de indexación.

    Permite reutilizar la colección persistente si nada cambió y reconstruirla
    cuando cambia un documento, el tamaño de fragmento o el modelo.
    """
    digest = hashlib.sha256()
    digest.update(f"{chunk_size}|{chunk_overlap}|{embedding_model}".encode("utf-8"))
    for file_path in sorted(Path(directory).glob("*.md")):
        digest.update(file_path.name.encode("utf-8"))
        digest.update(file_path.read_bytes())
    return digest.hexdigest()[:16]


def _chunk_id(chunk: Chunk) -> str:
    raw = f"{chunk.source}|{chunk.section}|{chunk.chunk_index}|{chunk.text}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Interfaz de recuperación
# ---------------------------------------------------------------------------

class Retriever(Protocol):
    def search(self, query: str, k: int = 3, min_score: float = 0.05) -> list[tuple[Chunk, float]]: ...


# ---------------------------------------------------------------------------
# ChromaDB (implementación principal)
# ---------------------------------------------------------------------------

def build_embedding_function(settings):
    """Crea la función de embeddings multilingües configurada.

    El paper exige embeddings multilingües, pero no fija un modelo concreto.
    El valor por defecto es `paraphrase-multilingual-MiniLM-L12-v2`, un modelo
    de 384 dimensiones que cubre español e inglés.
    """
    try:
        from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction
    except ImportError as exc:  # pragma: no cover - depende del entorno
        raise RuntimeError(
            "Faltan dependencias para embeddings multilingües. "
            "Instala requirements.txt (sentence-transformers)."
        ) from exc

    return SentenceTransformerEmbeddingFunction(
        model_name=settings.embedding_model,
        device=settings.embedding_device,
        normalize_embeddings=True,
    )


class ChromaRetriever:
    """Recuperador semántico persistente sobre ChromaDB."""

    def __init__(self, chunks: list[Chunk], *, embedding_function,
                 persist_directory: str | Path | None = None,
                 collection_name: str = "tutoria_material",
                 fingerprint: str | None = None,
                 embedding_model: str = "",
                 chunk_size: int = 800,
                 chunk_overlap: int = 120,
                 batch_size: int = 100):
        self.chunks = list(chunks)
        self.embedding_function = embedding_function
        self.collection_name = collection_name
        self.embedding_model = embedding_model
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.fingerprint = fingerprint or self._fingerprint_from_chunks()
        self._batch_size = max(1, batch_size)

        client_settings = ChromaSettings(anonymized_telemetry=False)
        if persist_directory is None:
            self._client = chromadb.EphemeralClient(settings=client_settings)
        else:
            Path(persist_directory).mkdir(parents=True, exist_ok=True)
            self._client = chromadb.PersistentClient(
                path=str(persist_directory), settings=client_settings
            )

        self._collection = self._prepare_collection()

    def _fingerprint_from_chunks(self) -> str:
        digest = hashlib.sha256()
        digest.update(f"{self.chunk_size}|{self.chunk_overlap}|{self.embedding_model}".encode("utf-8"))
        for chunk in self.chunks:
            digest.update(_chunk_id(chunk).encode("utf-8"))
            digest.update(chunk.text.encode("utf-8"))
        return digest.hexdigest()[:16]

    def _collection_metadata(self) -> dict:
        return {
            "hnsw:space": "cosine",
            "tutoria_fingerprint": self.fingerprint,
            "embedding_model": self.embedding_model,
            "chunk_size": self.chunk_size,
            "chunk_overlap": self.chunk_overlap,
        }

    def _prepare_collection(self):
        metadata = self._collection_metadata()
        collection = self._client.get_or_create_collection(
            name=self.collection_name,
            embedding_function=self.embedding_function,
            metadata=metadata,
        )
        existing = collection.metadata or {}
        stale = existing.get("tutoria_fingerprint") != self.fingerprint
        if not stale and collection.count() != len(self.chunks):
            stale = True
        if stale:
            self._client.delete_collection(self.collection_name)
            collection = self._client.create_collection(
                name=self.collection_name,
                embedding_function=self.embedding_function,
                metadata=metadata,
            )
        if collection.count() == 0 and self.chunks:
            self._add_chunks(collection)
        return collection

    def _add_chunks(self, collection) -> None:
        for start in range(0, len(self.chunks), self._batch_size):
            batch = self.chunks[start:start + self._batch_size]
            collection.add(
                ids=[_chunk_id(chunk) for chunk in batch],
                documents=[chunk.text for chunk in batch],
                metadatas=[
                    {
                        "source": chunk.source,
                        "section": chunk.section,
                        "citation": chunk.citation,
                        "chunk_index": chunk.chunk_index,
                        "path": chunk.path or chunk.source,
                    }
                    for chunk in batch
                ],
            )

    @property
    def count(self) -> int:
        return self._collection.count()

    def search(self, query: str, k: int = 3, min_score: float = 0.05) -> list[tuple[Chunk, float]]:
        if not query.strip() or k < 1 or self.count == 0:
            return []

        n_results = min(k, self.count)
        result = self._collection.query(
            query_texts=[query],
            n_results=n_results,
            include=["documents", "metadatas", "distances"],
        )
        documents = (result.get("documents") or [[]])[0]
        metadatas = (result.get("metadatas") or [[]])[0]
        distances = (result.get("distances") or [[]])[0]

        hits: list[tuple[Chunk, float]] = []
        for document, metadata, distance in zip(documents, metadatas, distances):
            if document is None or metadata is None:
                continue
            # Chroma con espacio coseno devuelve distancia = 1 - similitud.
            score = max(0.0, min(1.0, 1.0 - float(distance)))
            if score < min_score:
                continue
            chunk = Chunk(
                source=str(metadata.get("source", "")),
                section=str(metadata.get("section", "")),
                text=document,
                chunk_index=int(metadata.get("chunk_index", 0)),
                path=str(metadata.get("path", "")),
            )
            hits.append((chunk, score))
        return sorted(hits, key=lambda item: item[1], reverse=True)

    def close(self) -> None:
        close = getattr(self._client, "close", None)
        if callable(close):
            close()


def build_retriever(settings, *, embedding_function=None) -> Retriever:
    """Construye el recuperador configurado (ChromaDB por defecto)."""
    if settings.retriever_backend == "tfidf":
        return TfidfRetriever.from_dir(settings.material_dir)

    chunks = load_markdown_chunks(
        settings.material_dir,
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
    )
    embedding_function = embedding_function or build_embedding_function(settings)
    fingerprint = material_fingerprint(
        settings.material_dir,
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
        embedding_model=settings.embedding_model,
    )
    return ChromaRetriever(
        chunks,
        embedding_function=embedding_function,
        persist_directory=settings.chroma_dir,
        collection_name=settings.chroma_collection,
        fingerprint=fingerprint,
        embedding_model=settings.embedding_model,
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
    )


# ---------------------------------------------------------------------------
# TF-IDF legado (solo respaldo explícito)
# ---------------------------------------------------------------------------

class TfidfRetriever:
    """Recuperador TF-IDF conservado para compatibilidad y respaldo sin red.

    No es el sistema principal: `build_retriever` usa ChromaDB salvo que
    `TUTORIA_RETRIEVER=tfidf`.
    """

    def __init__(self, chunks: list[Chunk]):
        self.chunks = chunks
        self._vec = TfidfVectorizer(strip_accents="unicode", lowercase=True,
                                    ngram_range=(1, 2), stop_words=SPANISH_STOPWORDS)
        self._matrix = self._vec.fit_transform([c.text for c in chunks]) if chunks else None

    @classmethod
    def from_dir(cls, directory: Path) -> "TfidfRetriever":
        return cls(load_markdown_chunks(directory))

    def search(self, query: str, k: int = 3, min_score: float = 0.05) -> list[tuple[Chunk, float]]:
        if self._matrix is None or not query.strip():
            return []
        scores = (self._matrix @ self._vec.transform([query]).T).toarray().ravel()
        ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:k]
        return [(self.chunks[i], float(scores[i])) for i in ranked if scores[i] >= min_score]
