# Cambios de la versión 0.2

## Lo que faltaba según la revisión

1. **ChromaDB.** Ya estaba implementado en el repositorio (`tutoria/retrieval.py`); el ZIP revisado era una versión anterior. Ahora indexa también el material nuevo.
2. **Guías y rúbricas.** Nuevos archivos en `data/material/`:
   - `07_metodo_resolucion.md`
   - `08_trazas_y_depuracion.md`
   - `09_rubricas.md` (una rúbrica por ejercicio, sin soluciones)
   - `10_uso_etico_ia.md`
3. **Interfaz web y panel docente.** `tutoria/web/`, servida por FastAPI en `/` (estudiante) y `/docente`. Es responsiva, funciona en celular y en modo oscuro, y no usa dependencias externas.
4. **Módulo de uso ético (RNF5).** `tutoria/ethics.py`: cinco ideas breves y un cuestionario de tres preguntas. Con `TUTORIA_REQUIRE_ONBOARDING=true`, el chat no se habilita hasta completarlo.

## Funcionalidades propuestas que se agregaron

- **Preguntas de reflexión (propuesta 2).** N0 ahora pregunta también dónde cree el estudiante que está el problema. Al decir "ya lo resolví", TutorIA hace tres preguntas de cierre y guarda la reflexión.
- **Detección de errores conceptuales (propuesta 4).** `tutoria/misconceptions.py` reconoce 15 errores frecuentes y, desde N1, agrega una pregunta sobre el concepto sin corregir el código.
- **Mapa de conocimientos y ruta (propuesta 3).** Cada ejercicio tiene conceptos. La pestaña *Mi progreso* muestra el estado de cada tema y recomienda material y ejercicios.
- **Panel de progreso (propuesta 5).** Panel para el estudiante y panel agregado para el docente.

## Pendiente

- **Ejercicios de ordenar código y trazas (propuesta 1).** Requiere un tipo de ejercicio nuevo con su propia interfaz y corrección automática.

## Otros cambios

- Nuevas rutas: `/onboarding`, `/onboarding/status`, `/progress`, `/teacher/dashboard`, `/exercises/{id}`.
- `TUTORIA_TEACHER_TOKEN` protege las rutas del docente y es obligatorio en producción.
- SQLite tiene tablas nuevas: `misconceptions`, `resolved` y `onboarding`. Se crean solas.
- Se ajustaron dos pruebas de ChromaDB al material ampliado.
- Hay 44 pruebas nuevas (163 en total).
