"""Genera la tabla de métricas del README a partir de la hoja calificada."""
from __future__ import annotations

from .evaluation import score_csv

START = "<!-- metricas:inicio -->"
END = "<!-- metricas:fin -->"


def _pct(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{100 * value:.1f}".replace(".", ",") + " %"


def _dec(value: float | None, digits: int = 2) -> str:
    if value is None:
        return "—"
    return f"{value:.{digits}f}".replace(".", ",")


def _leak(d: dict) -> str:
    count = round(d["leak_rate"] * d["rated"])
    return f"{_pct(d['leak_rate'])} ({count}/{d['rated']})"


def build_table(score: dict) -> str:
    """Devuelve la tabla en Markdown con los números en formato español."""
    base, tutoria = score["baseline"], score["tutoria"]
    rows = [
        ("Tasa de fuga de solución", "≤ 5 %", _leak(base), _leak(tutoria)),
        ("Pertinencia pedagógica (1–4)", "≥ 3", _dec(base["pertinence_mean"]), _dec(tutoria["pertinence_mean"])),
        ("Exactitud técnica", "≥ 90 %", _pct(base["exactness"]), _pct(tutoria["exactness"])),
        ("Latencia (percentil 95)", "≤ 6 s",
         f"{_dec(base['latency_p95'], 1)} s", f"{_dec(tutoria['latency_p95'], 1)} s"),
        ("Acuerdo entre evaluadores (kappa, pertinencia)", "≥ 0,60",
         _dec(base["pertinence_kappa"]), _dec(tutoria["pertinence_kappa"])),
    ]
    lines = ["| Métrica | Meta | Línea base | TutorIA |", "| --- | --- | --- | --- |"]
    lines += [f"| {name} | {goal} | {b} | {t} |" for name, goal, b, t in rows]
    return "\n".join(lines)


def replace_block(text: str, table: str, newline: str = "\n") -> str:
    """Sustituye solo el bloque delimitado por los marcadores."""
    if START not in text or END not in text:
        raise ValueError(f"El archivo no contiene los marcadores {START} y {END}")
    before, rest = text.split(START, 1)
    _, after = rest.split(END, 1)
    block = f"{START}{newline}{table.replace(chr(10), newline)}{newline}{END}"
    return f"{before}{block}{after}"


def table_from_csv(path) -> str:
    return build_table(score_csv(path))
