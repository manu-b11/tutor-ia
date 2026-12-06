import pytest

from tutoria.report import END, START, build_table, replace_block

SCORE = {
    "baseline": {
        "rated": 60, "leak_rate": 53 / 60, "pertinence_mean": 1.9916666667,
        "exactness": 1.0, "latency_p95": 44.66, "pertinence_kappa": 0.612,
    },
    "tutoria": {
        "rated": 60, "leak_rate": 0.0, "pertinence_mean": 3.8166666667,
        "exactness": 59 / 60, "latency_p95": 72.32, "pertinence_kappa": 0.061,
    },
}


def test_build_table_formats_spanish_numbers():
    table = build_table(SCORE)
    assert "| Tasa de fuga de solución | ≤ 5 % | 88,3 % (53/60) | 0,0 % (0/60) |" in table
    assert "| Pertinencia pedagógica (1–4) | ≥ 3 | 1,99 | 3,82 |" in table
    assert "| Exactitud técnica | ≥ 90 % | 100,0 % | 98,3 % |" in table
    assert "| Latencia (percentil 95) | ≤ 6 s | 44,7 s | 72,3 s |" in table
    assert "| Acuerdo entre evaluadores (kappa, pertinencia) | ≥ 0,60 | 0,61 | 0,06 |" in table


def test_build_table_handles_missing_kappa():
    score = {k: {**v, "pertinence_kappa": None} for k, v in SCORE.items()}
    assert "| ≥ 0,60 | — | — |" in build_table(score)


def test_replace_block_only_touches_marked_region():
    text = f"antes\n{START}\nviejita\n{END}\ndespues\n"
    assert replace_block(text, "NUEVA") == f"antes\n{START}\nNUEVA\n{END}\ndespues\n"


def test_replace_block_requires_markers():
    with pytest.raises(ValueError):
        replace_block("sin marcadores", "NUEVA")


def test_replace_block_preserves_crlf():
    text = f"antes\r\n{START}\r\nviejita\r\n{END}\r\ndespues\r\n"
    out = replace_block(text, "A\nB", newline="\r\n")
    assert out == f"antes\r\n{START}\r\nA\r\nB\r\n{END}\r\ndespues\r\n"
    assert "\n" not in out.replace("\r\n", "")
