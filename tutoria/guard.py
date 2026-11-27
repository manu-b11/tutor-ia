"""Filtro de salida (7.2): detecta fugas de la solución antes de enviar la respuesta.

Dos controles:
1. Longitud: bloques de código ejecutable de más de `max_code_lines` líneas.
2. Similitud con las soluciones de referencia del docente.

La similitud usa tokens normalizados (identificadores y números abstraídos) y `difflib`,
no embeddings. Es una aproximación sin dependencias; el umbral 0,85 es un valor inicial a calibrar.
"""
from __future__ import annotations

import builtins
import io
import keyword
import re
import tokenize
from dataclasses import dataclass, field
from difflib import SequenceMatcher

_FENCE = re.compile(r"```[^\n]*\n(.*?)```", re.DOTALL)
_BUILTINS = set(dir(builtins))
_SKIP = {tokenize.NEWLINE, tokenize.NL, tokenize.INDENT, tokenize.DEDENT, tokenize.ENDMARKER,
         tokenize.COMMENT, tokenize.ENCODING}


@dataclass
class LeakResult:
    is_leak: bool
    reasons: list[str] = field(default_factory=list)
    max_similarity: float = 0.0
    max_block_lines: int = 0


def extract_code_blocks(text: str) -> list[str]:
    blocks = _FENCE.findall(text)
    if text.count("```") % 2 == 1:  # bloque sin cerrar: tratarlo como código igualmente
        tail = text.rsplit("```", 1)[1]
        tail = tail.split("\n", 1)[1] if "\n" in tail else ""
        if tail.strip():
            blocks.append(tail)
    return blocks


def count_executable_lines(code: str) -> int:
    return sum(1 for line in code.splitlines() if line.strip() and not line.strip().startswith("#"))


def normalize_tokens(code: str) -> list[str]:
    """Abstrae nombres, números y cadenas para que renombrar variables no evada la similitud."""
    out: list[str] = []
    try:
        for tok in tokenize.generate_tokens(io.StringIO(code).readline):
            if tok.type in _SKIP:
                continue
            if tok.type == tokenize.NAME:
                if re.fullmatch(r"_+", tok.string):
                    out.append("BLANK")          # espacios por completar (esqueleto N3)
                elif keyword.iskeyword(tok.string) or tok.string in _BUILTINS:
                    out.append(tok.string)
                else:
                    out.append("ID")
            elif tok.type == tokenize.NUMBER:
                out.append("NUM")
            elif tok.type == tokenize.STRING:
                out.append("STR")
            else:
                out.append(tok.string)
        return out
    except (tokenize.TokenError, IndentationError, SyntaxError):
        # Código incompleto o con sangría rara: tokenización simple de respaldo.
        return [("ID" if re.fullmatch(r"[A-Za-z_]\w*", t) and not keyword.iskeyword(t) and t not in _BUILTINS
                 else "NUM" if t.isdigit() else t)
                for t in re.findall(r"[A-Za-z_]\w*|\d+|\S", code)]


def similarity(a: str, b: str) -> float:
    ta, tb = normalize_tokens(a), normalize_tokens(b)
    if not ta or not tb:
        return 0.0
    return SequenceMatcher(None, ta, tb, autojunk=False).ratio()


def check_leak(response: str, reference_solutions: list[str], *,
               max_code_lines: int = 5, threshold: float = 0.85) -> LeakResult:
    result = LeakResult(is_leak=False)
    for block in extract_code_blocks(response):
        lines = count_executable_lines(block)
        result.max_block_lines = max(result.max_block_lines, lines)
        if lines > max_code_lines:
            result.is_leak = True
            result.reasons.append(f"bloque de {lines} líneas (máximo {max_code_lines})")
        for ref in reference_solutions:
            sim = similarity(block, ref)
            result.max_similarity = max(result.max_similarity, sim)
            if sim >= threshold:
                result.is_leak = True
                result.reasons.append(f"similitud {sim:.2f} con la solución de referencia")
    return result
