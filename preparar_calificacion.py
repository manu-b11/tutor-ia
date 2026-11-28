import argparse
import csv
import json
import random
from pathlib import Path

RATER_FIELDS = ("fuga", "pertinencia", "exacta")
VALID = {"fuga": {0, 1}, "pertinencia": {1, 2, 3, 4}, "exacta": {0, 1}}
SHEET_FIELDS = ["ref", "ejercicio", "consulta", "respuesta", *RATER_FIELDS]


def read_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        return reader.fieldnames, list(reader)


def write_csv(path, fields, rows):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def prepare(args):
    _, rows = read_csv(args.results)
    exercises = json.loads(args.exercises.read_text(encoding="utf-8"))
    statements = {e["id"]: f'{e["title"]}: {e["statement"]}' for e in exercises}
    rng = random.Random(args.seed)
    refs = [f"R{i:03d}" for i in range(1, len(rows) + 1)]
    rng.shuffle(refs)
    key, items = [], []
    for ref, row in zip(refs, rows):
        key.append({"ref": ref, "id": row["id"], "condition": row["condition"]})
        items.append({"ref": ref, "ejercicio": statements.get(row["exercise_id"], row["exercise_id"]),
                      "consulta": row["query"], "respuesta": row["response"],
                      **{m: "" for m in RATER_FIELDS}})
    args.out_dir.mkdir(parents=True, exist_ok=True)
    for n in (1, 2):
        order = items[:]
        rng.shuffle(order)
        write_csv(args.out_dir / f"hoja_evaluador{n}.csv", SHEET_FIELDS, order)
    write_csv(args.out_dir / "clave.csv", ["ref", "id", "condition"], sorted(key, key=lambda k: k["ref"]))
    print(f"{len(rows)} respuestas mezcladas. Entrega hoja_evaluador1.csv y hoja_evaluador2.csv; "
          f"guarda clave.csv sin compartirla.")


def parse(raw, field):
    text = (raw or "").strip().replace(",", ".")
    if not text:
        return None
    try:
        value = int(float(text))
    except ValueError:
        return None
    return value if value in VALID[field] else None


def merge(args):
    fields, rows = read_csv(args.results)
    key = {(k["id"], k["condition"]): k["ref"] for k in read_csv(args.key)[1]}
    sheets = {n: {r["ref"]: r for r in read_csv(path)[1]}
              for n, path in ((1, args.hoja1), (2, args.hoja2))}
    problems, complete = [], 0
    for row in rows:
        ref = key.get((row["id"], row["condition"]))
        filled = 0
        for n in (1, 2):
            sheet_row = sheets[n].get(ref)
            for m in RATER_FIELDS:
                value = parse(sheet_row.get(m) if sheet_row else None, m)
                row[f"rater{n}_{m}"] = "" if value is None else value
                if value is None:
                    problems.append(f"{ref} evaluador{n} {m}: vacío o fuera de rango")
                else:
                    filled += 1
        complete += filled == 6
    write_csv(args.out, fields, rows)
    print(f"{complete}/{len(rows)} filas con las 6 calificaciones completas -> {args.out}")
    for p in problems[:15]:
        print("  falta:", p)
    if len(problems) > 15:
        print(f"  ... y {len(problems) - 15} más")


def main():
    parser = argparse.ArgumentParser(description="Hojas de calificación ciega para la evaluación de TutorIA")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("preparar")
    p.add_argument("results", type=Path)
    p.add_argument("--exercises", type=Path, default=Path("data/exercises.json"))
    p.add_argument("--out-dir", type=Path, default=Path("calificacion"))
    p.add_argument("--seed", type=int, default=2026)
    p.set_defaults(func=prepare)
    m = sub.add_parser("unir")
    m.add_argument("results", type=Path)
    m.add_argument("hoja1", type=Path)
    m.add_argument("hoja2", type=Path)
    m.add_argument("--key", type=Path, default=Path("calificacion/clave.csv"))
    m.add_argument("--out", type=Path, default=Path("resultados_calificado.csv"))
    m.set_defaults(func=merge)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
