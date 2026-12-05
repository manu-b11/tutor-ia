"""Códigos de acceso y tokens firmados para estudiantes (sin estado).

Un código tiene la forma ``<id>.<firma>``. El id es aleatorio y la firma es un
HMAC-SHA256 del id con ``TUTORIA_AUTH_SECRET``. El servidor no guarda códigos:
solo verifica la firma. El login cambia el código por un token firmado con
vencimiento, que es lo que viaja en ``Authorization: Bearer <token>``.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time

CODE_ALPHABET = "abcdefghijkmnopqrstuvwxyz23456789"  # sin caracteres ambiguos
CODE_ID_LENGTH = 10
SIGNATURE_LENGTH = 20


def _sign(secret: str, value: str) -> str:
    digest = hmac.new(secret.encode("utf-8"), value.encode("utf-8"), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")[:SIGNATURE_LENGTH]


def generate_code(secret: str, *, id_length: int = CODE_ID_LENGTH) -> str:
    """Genera un código nuevo. El id se puede usar como identificador del estudiante."""
    student_id = "".join(secrets.choice(CODE_ALPHABET) for _ in range(id_length))
    return f"{student_id}.{_sign(secret, student_id)}"


def verify_code(code: str | None, secret: str) -> str | None:
    """Devuelve el id si la firma es válida; None si el código es inválido."""
    if not isinstance(code, str):
        return None
    code = code.strip()
    if code.count(".") != 1:
        return None
    student_id, signature = code.split(".", 1)
    if not (6 <= len(student_id) <= 32):
        return None
    if any(char not in CODE_ALPHABET for char in student_id):
        return None
    if not hmac.compare_digest(signature, _sign(secret, student_id)):
        return None
    return student_id


def issue_token(student_id: str, secret: str, ttl_hours: float) -> str:
    """Crea un token firmado con el id del estudiante y su vencimiento."""
    payload = {
        "sub": student_id,
        "exp": int(time.time() + float(ttl_hours) * 3600),
    }
    raw = base64.urlsafe_b64encode(
        json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).decode("ascii").rstrip("=")
    return f"{raw}.{_sign(secret, raw)}"


def verify_token(token: str | None, secret: str) -> dict | None:
    """Valida la firma y el vencimiento. Devuelve las claims o None."""
    if not isinstance(token, str):
        return None
    token = token.strip()
    if token.count(".") != 1:
        return None
    raw, signature = token.split(".", 1)
    if not hmac.compare_digest(signature, _sign(secret, raw)):
        return None
    try:
        padded = raw + "=" * (-len(raw) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")))
    except (ValueError, TypeError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict):
        return None
    student_id, expires = payload.get("sub"), payload.get("exp")
    if not isinstance(student_id, str) or not student_id:
        return None
    if not isinstance(expires, int) or expires <= time.time():
        return None
    return payload
