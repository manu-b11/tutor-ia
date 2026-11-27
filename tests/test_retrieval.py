from tutoria.config import Settings
from tutoria.retrieval import Chunk, TfidfRetriever, split_markdown


def retriever():
    return TfidfRetriever.from_dir(Settings().material_dir)


def test_split_markdown_by_headings():
    chunks = split_markdown("doc", "# Título\n\n## A\ntexto a\n\n## B\ntexto b\n")
    assert [c.section for c in chunks] == ["A", "B"]


def test_search_finds_relevant_section_and_cites_it():
    hit, score = retriever().search("cómo funciona range en un for", k=1)[0]
    assert hit.source == "03_bucles" and score > 0.05
    assert hit.citation.startswith("03_bucles › ")


def test_accents_do_not_matter():
    a = retriever().search("sintaxis dos puntos if", k=1)[0][0]
    b = retriever().search("sintáxis dos púntos if", k=1)[0][0]
    assert a == b


def test_irrelevant_query_returns_nothing():
    assert retriever().search("xyzqw plmokn", k=3) == []


def test_empty_inputs_are_safe():
    assert TfidfRetriever([]).search("algo") == []
    assert retriever().search("   ") == []
    assert isinstance(Chunk("a", "b", "c").citation, str)
