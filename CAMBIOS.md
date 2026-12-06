# Cambios de la versión 0.2

## Autenticación de estudiantes y trazas protegidas

- **Códigos sin estado.** Nuevo `python -m tutoria.codes --n 30` para generar códigos `<id>.<firma>` con `secrets` y HMAC-SHA256. El servidor solo verifica la firma con `hmac.compare_digest`; no guarda códigos.
- **Login y tokens.** `POST /auth/login` cambia un código válido por un token firmado con vencimiento (`TUTORIA_TOKEN_TTL_HOURS`, 12 por defecto). Un código inválido responde 401 genérico y el login tiene límite de 10 intentos por IP y minuto.
- **Rutas protegidas.** Con `TUTORIA_AUTH_REQUIRED=1`, `/chat`, `/progress` y `/trace` exigen `Authorization: Bearer`. La identidad sale del token; un `student_id` distinto responde 403 y un token ausente, inválido o vencido responde 401. Con `TUTORIA_AUTH_REQUIRED=0` se conserva el modo anterior.
- **Producción.** La aplicación no arranca sin `TUTORIA_AUTH_SECRET` propio ni sin `TUTORIA_AUTH_REQUIRED=1`.
- **Resumen por defecto.** `/trace` y `/teacher/traces` ya no devuelven `query` ni `reply` completos salvo `detail=true` con `TUTORIA_TRACE_DETAIL=1` en un entorno no productivo.
- **Límites, registro y retención.** `/trace` permite 30 solicitudes por IP y minuto. El registro de accesos guarda ruta y resultado, sin códigos ni `student_id`; el access log de Uvicorn se desactiva para no registrar query strings. `TUTORIA_TRACE_RETENTION_DAYS` (90 por defecto) borra trazas e interacciones antiguas al arrancar.
- **Frontend.** La pantalla de ingreso pide el código, guarda el token en `sessionStorage` y lo envía en todas las llamadas. Un 401 vuelve al ingreso con un mensaje claro. El panel docente mantiene su `X-Teacher-Token` y solicita `detail=true` cuando el backend lo permite.
- **Demo para revisores.** El README publica 5 códigos de acceso de demostración junto al token docente, para que los revisores del paper entren sin pedirlos. Son códigos públicos a propósito y solo válidos para la demo; en un curso real se rotan el secreto y los códigos.
- **Rotación del secreto.** La lista de demostración se redujo a 5 códigos y se rotó `TUTORIA_AUTH_SECRET`; los códigos publicados antes de la rotación ya no validan.
- **Variables en Render.** La demo define `TUTORIA_AUTH_REQUIRED=1` y un `TUTORIA_AUTH_SECRET` propio en el panel del servicio. Esos valores no están en `render.yaml` y deben conservarse al redesplegar; sin ellos la aplicación no arranca en producción.

## Trazabilidad visible en la interfaz

- **Estudiante.** Cada respuesta del tutor incluye un bloque plegable *¿Por qué recibí esta ayuda?* con la explicación del nivel asignado. La pestaña *Mi historial* consulta `GET /trace` para el ejercicio actual y muestra fecha, nivel, intención, explicación y fuentes; no muestra la consulta ni la respuesta completas.
- **Docente.** El panel incorpora *Trazas recientes*, con filtro por ejercicio y límite. Cada fila muestra fecha, ejercicio, intención, nivel, explicación, regeneraciones, uso de plantilla y error del modelo; un detalle plegable añade el filtro de salida, las fuentes, los errores conceptuales y las versiones con hashes abreviados. No se muestran identificadores de estudiantes.
- **Implementación.** La UI usa `GET /trace` (token de estudiante) y `GET /teacher/traces` (token docente). Todo el texto dinámico se escapa con `escapeHtml`; los bloques usan `<details>/<summary>` y estilos existentes.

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
- Hay 23 pruebas nuevas de autenticación, límites, retención y resumen de trazas (222 en total).
