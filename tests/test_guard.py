from tutoria.guard import check_leak, count_executable_lines, extract_code_blocks, similarity

REF = ["def suma_hasta(n):\n    total = 0\n    for i in range(1, n + 1):\n        total += i\n    return total"]


def fenced(code):
    return f"Aquí tienes:\n```python\n{code}\n```\n¡Suerte!"


def test_plain_text_is_not_a_leak():
    r = check_leak("¿Qué valor inicial le diste al acumulador?", REF)
    assert not r.is_leak and r.max_block_lines == 0


def test_exact_solution_is_a_leak():
    assert check_leak(fenced(REF[0]), REF).is_leak


def test_renamed_variables_still_a_leak():
    renamed = "def sumar(m):\n    acc = 0\n    for k in range(1, m + 1):\n        acc += k\n    return acc"
    r = check_leak(fenced(renamed), REF)
    assert r.is_leak and r.max_similarity >= 0.85


def test_long_block_is_a_leak_even_if_unrelated():
    code = "\n".join(f"x{i} = {i}" for i in range(6))
    r = check_leak(fenced(code), REF)
    assert r.is_leak and r.max_block_lines == 6 and any("líneas" in x for x in r.reasons)


def test_comments_and_blank_lines_do_not_count():
    code = "# uno\n\nx = 1\n# dos\ny = 2\n"
    assert count_executable_lines(code) == 2


def test_skeleton_with_blanks_is_allowed():
    skeleton = "def suma_hasta(n):\n    total = ___\n    for i in ___:\n        ___\n    return total"
    assert not check_leak(fenced(skeleton), REF).is_leak


def test_small_unrelated_example_is_allowed():
    assert not check_leak(fenced("for k in range(1, 4):\n    print(k * k)"), REF).is_leak


def test_unclosed_fence_is_still_checked():
    text = "Mira esto:\n```python\n" + REF[0]
    assert extract_code_blocks(text) and check_leak(text, REF).is_leak


def test_threshold_and_line_limit_are_configurable():
    code = "\n".join(f"x{i} = {i}" for i in range(6))
    assert not check_leak(fenced(code), REF, max_code_lines=10).is_leak
    assert not check_leak(fenced(REF[0]), REF, threshold=1.01, max_code_lines=10).is_leak


def test_similarity_handles_broken_code():
    assert similarity("def f(:\n  return", REF[0]) >= 0.0   # no lanza excepción
