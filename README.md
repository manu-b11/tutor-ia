# TutorIA — prototipo v0

Asistente conversacional para cursos introductorios de programación (Python) que guía con **pistas graduadas** en lugar de entregar soluciones. Implementa el diseño de la propuesta CIEIN 2026: motor de política pedagógica, recuperación sobre el material del curso, modelo de lenguaje intercambiable y filtro de salida.

---

## Requisitos

- **Python 3.11 o superior** (el paper declara 3.11; el proyecto también se probó en 3.14).
- **SQLite** viene incluido con Python; no hay que instalar un servidor de base de datos.
- No se necesita red para las pruebas ni para el modelo simulado por defecto.

---

## Instalación

```bash
python -m venv .venv

# Linux/macOS
source .venv/bin/activate

# Windows PowerShell
.venv\Scripts\Activate.ps1

pip install -r requirements-dev.txt
