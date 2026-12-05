"""Genera códigos de acceso para repartir a los estudiantes.

Uso:
    python -m tutoria.codes --n 30

Los códigos no se guardan. Usa el mismo TUTORIA_AUTH_SECRET en el servidor.
"""
from __future__ import annotations

import argparse
import sys

from .auth import generate_code
from .config import DEFAULT_AUTH_SECRET, Settings


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--n", type=int, default=30, help="cantidad de códigos (por defecto 30)")
    args = parser.parse_args()
    if args.n < 1:
        parser.error("--n debe ser al menos 1")

    settings = Settings()
    if settings.auth_secret == DEFAULT_AUTH_SECRET:
        print(
            "Aviso: TUTORIA_AUTH_SECRET no está definido; se usa el secreto de desarrollo. "
            "En producción define uno propio.",
            file=sys.stderr,
        )
    for _ in range(args.n):
        print(generate_code(settings.auth_secret))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
