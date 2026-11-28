"""Mapa de conocimientos del curso: conceptos y la sección del material que los explica."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Concept:
    id: str
    name: str
    material: str   # cita en el formato de los fragmentos del RAG: "archivo › sección"


CONCEPTS: dict[str, Concept] = {c.id: c for c in [
    Concept("variables", "Variables y tipos de datos", "01_variables_y_tipos › Tipos básicos"),
    Concept("operadores", "Operadores aritméticos", "01_variables_y_tipos › Operadores aritméticos"),
    Concept("condicionales", "Condicionales y comparaciones", "02_condicionales › Comparaciones"),
    Concept("ciclos", "Ciclos for, while y range", "03_bucles › El bucle for y range"),
    Concept("acumuladores", "Acumuladores y contadores", "03_bucles › Acumuladores"),
    Concept("funciones", "Funciones, parámetros y return", "04_funciones › Parámetros y return"),
    Concept("recursion", "Recursión", "04_funciones › Recursión"),
    Concept("cadenas", "Cadenas de texto", "05_cadenas_y_listas › Cadenas de texto"),
    Concept("listas", "Listas", "05_cadenas_y_listas › Listas"),
    Concept("depuracion", "Lectura de errores y depuración", "08_trazas_y_depuracion › Leer un mensaje de error"),
]}

# Orden en que se recorre el curso (para presentar el mapa y la ruta).
CONCEPT_ORDER = ["variables", "operadores", "condicionales", "ciclos", "acumuladores",
                 "funciones", "recursion", "cadenas", "listas", "depuracion"]


def concept_name(concept_id: str) -> str:
    concept = CONCEPTS.get(concept_id)
    return concept.name if concept else concept_id
