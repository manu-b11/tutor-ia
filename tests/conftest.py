import pytest

from tutoria.config import Settings
from tutoria.factory import build_service
from tutoria.llm import MockLLM
from tutoria.store import Store


@pytest.fixture(autouse=True)
def _entorno_de_prueba(monkeypatch):
    """Las pruebas no dependen del .env local del desarrollador."""
    monkeypatch.setenv("TUTORIA_METACOGNITION", "0")
    monkeypatch.setenv("TUTORIA_REQUIRE_ONBOARDING", "0")


@pytest.fixture
def settings():
    # Las pruebas de servicio usan el respaldo TF-IDF para no descargar el modelo
    # de embeddings en cada ejecución. ChromaDB se prueba aparte con embeddings
    # deterministas y se valida manualmente con el modelo multilingüe real.
    return Settings(db_path=":memory:", pseudonym_salt="sal-de-prueba", retriever_backend="tfidf")


@pytest.fixture
def make_service(settings):
    def _make(llm=None):
        llm = llm or MockLLM()
        return build_service(settings=settings, llm=llm, store=Store(":memory:")), llm
    return _make
