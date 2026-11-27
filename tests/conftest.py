import pytest

from tutoria.config import Settings
from tutoria.factory import build_service
from tutoria.llm import MockLLM
from tutoria.store import Store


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
