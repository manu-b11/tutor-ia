"""Limpieza básica de datos personales antes de enviar texto al modelo (RNF2).

Cubre correos y teléfonos con formato habitual (incluye móviles colombianos de 10 dígitos).
No es un detector completo: nombres propios y otros datos no se detectan.
"""
from __future__ import annotations

import re

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
_PHONE_SEP = re.compile(r"(?<![\w.])\+?\d{1,3}?[\s.-]?\(?\d{2,4}\)?[\s.-]\d{3}[\s.-]\d{3,4}(?![\w.])")
_PHONE_CO = re.compile(r"(?<!\d)3\d{9}(?!\d)")


def scrub_pii(text: str) -> str:
    text = _EMAIL.sub("[correo]", text)
    text = _PHONE_SEP.sub("[teléfono]", text)
    return _PHONE_CO.sub("[teléfono]", text)
