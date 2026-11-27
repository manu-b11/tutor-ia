from tutoria.models import Intent, Level
from tutoria.policy import PolicyEngine
from tutoria.store import Store


def run(policy, store, student, ex, intent):
    d = policy.decide(student, ex, intent)
    if d.counts_as_attempt:
        store.increment_attempts(student, ex)
    return d


def test_ladder_rises_one_level_per_turn_then_suggests_teacher():
    store = Store()
    p = PolicyEngine(store)
    decisions = [run(p, store, "s1", "ej01", Intent.DEPURACION) for _ in range(6)]
    assert [d.level for d in decisions] == [Level.N0, Level.N1, Level.N2, Level.N3, Level.N3, Level.N3]
    assert [d.suggest_teacher for d in decisions] == [False, False, False, False, True, True]


def test_solution_requests_climb_the_same_ladder():
    store = Store()
    p = PolicyEngine(store)
    assert run(p, store, "s1", "ej01", Intent.SOLUCION).level is Level.N0
    assert run(p, store, "s1", "ej01", Intent.DEPURACION).level is Level.N1  # comparten contador


def test_conceptual_is_n1_and_does_not_count():
    store = Store()
    p = PolicyEngine(store)
    for _ in range(3):
        d = run(p, store, "s1", "ej01", Intent.CONCEPTUAL)
        assert d.level is Level.N1 and not d.counts_as_attempt
    assert run(p, store, "s1", "ej01", Intent.DEPURACION).level is Level.N0


def test_other_has_no_level_and_does_not_count():
    store = Store()
    d = run(PolicyEngine(store), store, "s1", "ej01", Intent.OTRA)
    assert d.level is None and not d.counts_as_attempt and store.get_attempts("s1", "ej01") == 0


def test_students_and_exercises_are_independent():
    store = Store()
    p = PolicyEngine(store)
    for _ in range(3):
        run(p, store, "s1", "ej01", Intent.DEPURACION)
    assert run(p, store, "s2", "ej01", Intent.DEPURACION).level is Level.N0
    assert run(p, store, "s1", "ej02", Intent.DEPURACION).level is Level.N0
