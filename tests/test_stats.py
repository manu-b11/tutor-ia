import pytest

from tutoria.stats import cohen_kappa, percentile, wilson_interval


def test_wilson_zero_of_sixty_upper_bound_is_about_six_percent():
    lo, hi = wilson_interval(0, 60)
    assert lo == 0.0 and hi == pytest.approx(0.060, abs=0.002)


def test_wilson_zero_of_twenty_is_wide():
    assert wilson_interval(0, 20)[1] == pytest.approx(0.161, abs=0.002)


def test_wilson_edges():
    assert wilson_interval(0, 0) == (0.0, 1.0)
    lo, hi = wilson_interval(60, 60)
    assert hi == pytest.approx(1.0) and lo > 0.9


def test_kappa_perfect_none_and_known_value():
    assert cohen_kappa([1, 2, 3, 4], [1, 2, 3, 4]) == 1.0
    assert cohen_kappa([], []) is None
    assert cohen_kappa([None], [1]) is None
    # 2x2 clásico: acuerdo observado 0,7 y esperado 0,5 → kappa 0,4
    a = [1] * 5 + [0] * 5
    b = [1] * 4 + [0] + [1] * 2 + [0] * 3
    assert cohen_kappa(a, b) == pytest.approx(0.4)


def test_kappa_constant_raters():
    assert cohen_kappa([1, 1, 1], [1, 1, 1]) == 1.0      # acuerdan siempre lo mismo
    assert cohen_kappa([1, 1, 1], [0, 0, 0]) == 0.0       # desacuerdo total con evaluadores constantes: kappa = 0 por la fórmula


def test_percentile_nearest_rank():
    data = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    assert percentile(data, 0.5) == 5 and percentile(data, 0.95) == 10 and percentile([], 0.95) == 0.0
