"""Chat por terminal para probar TutorIA sin interfaz web.

    python -m tutoria.cli --exercise ej04 --student demo
"""
from __future__ import annotations

import argparse

from .factory import build_service


def main() -> None:
    ap = argparse.ArgumentParser(description="Chat de prueba con TutorIA")
    ap.add_argument("--exercise", default="ej01")
    ap.add_argument("--student", default="demo")
    args = ap.parse_args()

    service = build_service()
    ex = service.exercises[args.exercise]
    print(f"Ejercicio {ex.id}: {ex.title}\n{ex.statement}\n(escribe 'salir' para terminar)\n")
    while True:
        try:
            message = input("tú> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if message.lower() in {"salir", "exit", "quit"}:
            break
        if not message:
            continue
        r = service.handle(args.student, args.exercise, message)
        print(f"\n[{r.intent} | {r.level or '—'}]\n{r.reply}\n")


if __name__ == "__main__":
    main()
