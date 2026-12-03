import pytest

from tutoria.config import ROOT
from tutoria.guard import check_leak
from tutoria.models import Level
from tutoria.prompts import build_system_prompt, level_output_ok, skeleton_from_reference
from tutoria.service import load_exercises

EXERCISES = load_exercises(ROOT / "data" / "exercises.json")


def test_n3_format_rejects_plain_prose():
    prose = "El problema es que def suma(ab): tiene un solo parámetro; separa los dos con una coma."
    assert not level_output_ok(Level.N3, prose)
    assert level_output_ok(Level.N3, "```python\ndef suma(___, ___):\n    return ___\n```")
    assert level_output_ok(Level.N3, "RECIBE ___\nDEVUELVE ___")


def test_other_levels_are_not_restricted_by_n3_format():
    assert level_output_ok(Level.N0, "¿Qué intentaste?")
    assert level_output_ok(Level.N1, "Un ejemplo parecido es...")
    assert level_output_ok(Level.N2, "La línea donde acumulas...")


@pytest.mark.parametrize("exercise_id", sorted(EXERCISES))
def test_skeleton_from_reference_has_blanks_and_is_short(exercise_id):
    exercise = EXERCISES[exercise_id]
    skeleton = skeleton_from_reference(exercise.reference_solutions)
    lines = skeleton.splitlines()
    assert "___" in skeleton
    assert len(lines) <= 5
    assert lines[0].startswith("def ")
    assert all(line.startswith("    ") for line in lines[1:])
    # El esqueleto no debe confundirse con una fuga de la solución.
    leak = check_leak(f"```python\n{skeleton}\n```", exercise.reference_solutions)
    assert not leak.is_leak


def test_n3_strict_prompt_asks_for_a_skeleton():
    prompt = build_system_prompt(EXERCISES["ej01"], Level.N3, [], strict=True)
    assert "esqueleto" in prompt.lower()
    assert "sin bloques de código" not in prompt.lower()
    assert "___" in prompt
