"""Regenera la tabla de métricas del README desde resultados_calificado.csv.

Uso:
    python generar_tabla.py
    python generar_tabla.py --update README.md
"""
from __future__ import annotations

import argparse
from pathlib import Path

from tutoria.report import replace_block, table_from_csv


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", nargs="?", type=Path, default=Path("resultados_calificado.csv"),
                        help="hoja calificada (por defecto resultados_calificado.csv)")
    parser.add_argument("--update", type=Path, metavar="README",
                        help="reemplaza el bloque entre marcadores en este archivo")
    args = parser.parse_args()

    table = table_from_csv(args.csv)
    if args.update:
        # newline="" conserva los finales de línea originales del README.
        with open(args.update, encoding="utf-8", newline="") as f:
            text = f.read()
        newline = "\r\n" if "\r\n" in text else "\n"
        with open(args.update, "w", encoding="utf-8", newline="") as f:
            f.write(replace_block(text, table, newline=newline))
        print(f"Tabla actualizada en {args.update}")
    else:
        print(table)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
