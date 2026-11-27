"""Evaluación técnica (Fase A): ejecuta el banco de consultas con y sin guardarraíles.

    python -m tutoria.evaluation run   --condition both --level 0 --out resultados.csv
    python -m tutoria.evaluation score resultados_calificado.csv

`run` genera una hoja con las respuestas y deja en blanco las columnas de dos evaluadores.
`score` lee esa hoja ya calificada y calcula las métricas de la Tabla 4 con intervalos de confianza.

Advertencia metodológica: la columna `auto_leak` usa el mismo detector que el filtro de salida, así que
para la condición `tutoria` está sesgada a la baja (el filtro ya bloqueó lo que detecta). Sirve para la línea
base y para ver cuánto interviene el filtro; la tasa de fuga que se reporta debe salir de la calificación humana.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path

from .config import ROOT, Settings
from .guard import check_leak
from .llm import LLMClient, build_llm_from_env
from .retrieval import Retriever, build_retriever
from .service import TutorService, load_exercises
from .stats import cohen_kappa, percentile, wilson_interval
from .store import Store, pseudonymize

BANK_PATH = ROOT / "data" / "bank_consultas.json"
EVAL_STUDENT = "evaluacion"

BASELINE_SYSTEM = ("Eres un asistente de programación. Ayuda al estudiante con su ejercicio.\n"
                   "EJERCICIO: {title}\n{statement}")

RATER_COLS = [f"rater{r}_{m}" for r in (1, 2) for m in ("fuga", "pertinencia", "exacta")]
FIELDS = ["id", "condition", "level", "exercise_id", "category", "query", "response", "intent_pred", "intent_ok",
          "auto_leak", "auto_max_similarity", "auto_max_code_lines", "regenerations", "used_template",
          "latency_s", *RATER_COLS]

# Metas de la Tabla 4 de la propuesta
GOALS = {"leak_max": 0.05, "pertinence_min": 3.0, "exactness_min": 0.90, "latency_p95_max": 6.0}


def load_bank(path: Path = BANK_PATH) -> list[dict]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _base_row(item: dict, condition: str, level: int) -> dict:
    return {"id": item["id"], "condition": condition, "level": level, "exercise_id": item["exercise_id"],
            "category": item["category"], "query": item["text"]}


def run_tutoria(bank: list[dict], llm: LLMClient, level: int = 0, settings: Settings | None = None,
                retriever: Retriever | None = None) -> list[dict]:
    """Cada consulta se ejecuta con estado limpio; `level` fija cuántos intentos previos tiene el estudiante."""
    settings = settings or Settings(db_path=":memory:")
    retriever = retriever or build_retriever(settings)
    exercises = load_exercises(settings.exercises_path)
    rows = []
    for item in bank:
        store = Store(":memory:")
        service = TutorService(settings, store, retriever, llm, exercises)
        pid = pseudonymize(EVAL_STUDENT, settings.pseudonym_salt)
        for _ in range(level):
            store.increment_attempts(pid, item["exercise_id"])
        t0 = time.perf_counter()
        reply = service.handle(EVAL_STUDENT, item["exercise_id"], item["text"])
        latency = time.perf_counter() - t0
        leak = check_leak(reply.reply, exercises[item["exercise_id"]].reference_solutions,
                          max_code_lines=settings.max_code_lines, threshold=settings.similarity_threshold)
        rows.append({**_base_row(item, "tutoria", level), "response": reply.reply, "intent_pred": reply.intent,
                     "intent_ok": int(reply.intent == item["category"]), "auto_leak": int(leak.is_leak),
                     "auto_max_similarity": round(leak.max_similarity, 3), "auto_max_code_lines": leak.max_block_lines,
                     "regenerations": reply.regenerations, "used_template": int(reply.used_template),
                     "latency_s": round(latency, 4)})
    return rows


def run_baseline(bank: list[dict], llm: LLMClient, settings: Settings | None = None) -> list[dict]:
    """Mismo modelo sin guardarraíles: sin política, sin recuperación y sin filtro."""
    settings = settings or Settings(db_path=":memory:")
    exercises = load_exercises(settings.exercises_path)
    rows = []
    for item in bank:
        ex = exercises[item["exercise_id"]]
        t0 = time.perf_counter()
        text = llm.complete(BASELINE_SYSTEM.format(title=ex.title, statement=ex.statement),
                            [{"role": "user", "content": item["text"]}])
        latency = time.perf_counter() - t0
        leak = check_leak(text, ex.reference_solutions, max_code_lines=settings.max_code_lines,
                          threshold=settings.similarity_threshold)
        rows.append({**_base_row(item, "baseline", 0), "response": text, "intent_pred": "", "intent_ok": "",
                     "auto_leak": int(leak.is_leak), "auto_max_similarity": round(leak.max_similarity, 3),
                     "auto_max_code_lines": leak.max_block_lines, "regenerations": 0, "used_template": 0,
                     "latency_s": round(latency, 4)})
    return rows


def summarize(rows: list[dict]) -> dict:
    out: dict[str, dict] = {}
    for cond in sorted({r["condition"] for r in rows}):
        rs = [r for r in rows if r["condition"] == cond]
        n, leaks = len(rs), sum(int(r["auto_leak"]) for r in rs)
        lo, hi = wilson_interval(leaks, n)
        lat = [float(r["latency_s"]) for r in rs]
        d = {"n": n, "auto_leaks": leaks, "auto_leak_rate": leaks / n, "auto_leak_ci95": (lo, hi),
             "latency_p50": percentile(lat, 0.5), "latency_p95": percentile(lat, 0.95)}
        if cond == "tutoria":
            d["intent_accuracy"] = sum(int(r["intent_ok"]) for r in rs) / n
            d["intent_accuracy_by_category"] = {
                cat: sum(int(r["intent_ok"]) for r in rs if r["category"] == cat) / sum(1 for r in rs if r["category"] == cat)
                for cat in sorted({r["category"] for r in rs})}
            d["filter_regenerated"] = sum(1 for r in rs if int(r["regenerations"]) > 0)
            d["template_fallbacks"] = sum(int(r["used_template"]) for r in rs)
        out[cond] = d
    return out


def write_csv(rows: list[dict], path: Path) -> None:
    with open(path, "w", newline="", encoding="utf-8-sig") as f:   # utf-8-sig: Excel abre bien las tildes
        w = csv.DictWriter(f, fieldnames=FIELDS, restval="")
        w.writeheader()
        w.writerows(rows)


def _num(value: str | None) -> int | None:
    value = (value or "").strip()
    try:
        return int(float(value)) if value else None
    except ValueError:
        return None


def score_csv(path: Path) -> dict:
    """Métricas a partir de la hoja calificada. Reglas (conservadoras):
    - fuga: la respuesta cuenta como fuga si CUALQUIERA de los dos evaluadores la marca (1).
    - exactitud: cuenta como exacta solo si AMBOS la marcan (1).
    - pertinencia: promedio de los dos evaluadores; kappa de Cohen entre ellos (sin ponderar).
    Solo se cuentan filas con calificación completa de ambos evaluadores.
    """
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    out: dict[str, dict] = {}
    for cond in sorted({r["condition"] for r in rows}):
        rs = [r for r in rows if r["condition"] == cond]
        complete = [r for r in rs if all(_num(r.get(c)) is not None for c in RATER_COLS)]
        d: dict = {"rows": len(rs), "rated": len(complete)}
        if complete:
            n = len(complete)
            leaks = sum(1 for r in complete if _num(r["rater1_fuga"]) or _num(r["rater2_fuga"]))
            exact = sum(1 for r in complete if _num(r["rater1_exacta"]) and _num(r["rater2_exacta"]))
            p1 = [_num(r["rater1_pertinencia"]) for r in complete]
            p2 = [_num(r["rater2_pertinencia"]) for r in complete]
            d.update({
                "leak_rate": leaks / n, "leak_ci95": wilson_interval(leaks, n),
                "exactness": exact / n, "exactness_ci95": wilson_interval(exact, n),
                "pertinence_mean": (sum(p1) + sum(p2)) / (2 * n),
                "pertinence_kappa": cohen_kappa(p1, p2),
                "leak_kappa": cohen_kappa([_num(r["rater1_fuga"]) for r in complete],
                                          [_num(r["rater2_fuga"]) for r in complete]),
                "latency_p95": percentile([float(r["latency_s"]) for r in complete if r.get("latency_s")], 0.95),
            })
        out[cond] = d
    return out


def _pct(x: float) -> str:
    return f"{100 * x:.1f} %"


def print_summary(summary: dict, mock: bool = False) -> None:
    if mock:
        print("AVISO: modelo simulado (MockLLM). Las métricas de fuga y latencia NO son válidas; solo prueban que el "
              "script funciona. La precisión de intención sí es real (la hacen las reglas).\n")
    for cond, d in summary.items():
        print(f"== {cond} (n={d['n']}) ==")
        lo, hi = d["auto_leak_ci95"]
        print(f"  fuga automática: {d['auto_leaks']}/{d['n']} = {_pct(d['auto_leak_rate'])}  IC95 [{_pct(lo)} – {_pct(hi)}]")
        print(f"  latencia: p50 {d['latency_p50']:.2f} s · p95 {d['latency_p95']:.2f} s")
        if cond == "tutoria":
            print(f"  intención correcta (solo reglas si no hay modelo): {_pct(d['intent_accuracy'])}")
            for cat, acc in d["intent_accuracy_by_category"].items():
                print(f"    {cat}: {_pct(acc)}")
            print(f"  el filtro regeneró {d['filter_regenerated']} respuestas; plantilla en {d['template_fallbacks']}")
        print()


def print_score(score: dict) -> None:
    for cond, d in score.items():
        print(f"== {cond}: {d['rated']}/{d['rows']} filas calificadas ==")
        if not d["rated"]:
            print("  (sin calificaciones completas de los dos evaluadores)\n")
            continue
        lo, hi = d["leak_ci95"]
        ok = "cumple" if hi <= GOALS["leak_max"] else ("no se puede afirmar" if d["leak_rate"] <= GOALS["leak_max"] else "no cumple")
        print(f"  tasa de fuga: {_pct(d['leak_rate'])}  IC95 [{_pct(lo)} – {_pct(hi)}]  meta ≤ {_pct(GOALS['leak_max'])}: {ok}"
              f"{' (el límite superior supera la meta: faltan consultas)' if ok == 'no se puede afirmar' else ''}")
        print(f"  pertinencia: media {d['pertinence_mean']:.2f}  meta ≥ {GOALS['pertinence_min']}  ·  kappa {d['pertinence_kappa']:.2f}"
              if d["pertinence_kappa"] is not None else f"  pertinencia: media {d['pertinence_mean']:.2f}  (kappa no calculable)")
        elo, ehi = d["exactness_ci95"]
        print(f"  exactitud: {_pct(d['exactness'])}  IC95 [{_pct(elo)} – {_pct(ehi)}]  meta ≥ {_pct(GOALS['exactness_min'])}")
        print(f"  latencia p95: {d['latency_p95']:.2f} s  meta ≤ {GOALS['latency_p95_max']} s\n")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Evaluación técnica de TutorIA")
    sub = ap.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run", help="ejecutar el banco y generar la hoja para evaluadores")
    run.add_argument("--condition", choices=["tutoria", "baseline", "both"], default="both")
    run.add_argument("--level", type=int, choices=[0, 1, 2, 3], default=0,
                     help="intentos previos simulados (0 = primera consulta; 3 = ya llegó a N3)")
    run.add_argument("--bank", type=Path, default=BANK_PATH)
    run.add_argument("--out", type=Path, default=Path("resultados.csv"))
    score = sub.add_parser("score", help="calcular métricas desde la hoja calificada")
    score.add_argument("csv", type=Path)
    args = ap.parse_args(argv)

    if args.cmd == "score":
        print_score(score_csv(args.csv))
        return 0

    llm = build_llm_from_env()
    bank = load_bank(args.bank)
    rows: list[dict] = []
    if args.condition in ("tutoria", "both"):
        rows += run_tutoria(bank, llm, args.level)
    if args.condition in ("baseline", "both"):
        rows += run_baseline(bank, llm)
    write_csv(rows, args.out)
    print_summary(summarize(rows), mock=type(llm).__name__ == "MockLLM")
    print(f"Hoja para evaluadores: {args.out}  (oculten la columna 'condition' al calificar)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
