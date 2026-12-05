"""Registro de accesos sin códigos ni identificadores de estudiantes."""
from __future__ import annotations

import logging

logger = logging.getLogger("tutoria.access")


def log_access(route: str, status: int) -> None:
    """Registra ruta y resultado; nunca el código, el token ni el student_id."""
    logger.info("access route=%s status=%s", route, int(status))
