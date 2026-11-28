"""Módulo inicial de uso ético y alfabetización en IA (RNF5).

Antes de usar TutorIA, el estudiante lee cinco ideas breves y responde tres
preguntas. Debe acertar todas; si falla alguna, ve la explicación y puede
intentarlo otra vez. El resultado se guarda con el identificador seudonimizado.
"""
from __future__ import annotations

ONBOARDING = {
    "title": "Antes de empezar: uso responsable de TutorIA",
    "sections": [
        {"heading": "TutorIA es una IA",
         "text": "TutorIA es un asistente de inteligencia artificial generativa. No es una persona ni reemplaza al "
                 "docente o al monitor. Puede equivocarse: contrasta lo que diga con el material del curso."},
        {"heading": "No entrega soluciones",
         "text": "TutorIA te guía con preguntas y pistas por niveles: primero te pregunta qué intentaste, luego "
                 "explica el concepto, después señala dónde mirar y, como máximo, te da un esqueleto para completar. "
                 "Nunca te dará el código completo del ejercicio."},
        {"heading": "Integridad académica",
         "text": "Entregar como propio un código generado por una IA, sin entenderlo ni declararlo, es una falta de "
                 "integridad académica. Si usas IA en una tarea, sigue las reglas del curso."},
        {"heading": "Privacidad",
         "text": "No escribas datos personales en el chat. Tus consultas se guardan con un identificador "
                 "seudonimizado para que el docente vea las dudas frecuentes del grupo."},
        {"heading": "Cuándo pedir ayuda humana",
         "text": "Si después de las pistas sigues bloqueado, TutorIA te sugerirá hablar con el docente o el monitor. "
                 "Hacerlo es parte del aprendizaje."},
    ],
    "quiz": [
        {"id": "q1",
         "question": "Le pides a TutorIA el código completo de un ejercicio. ¿Qué hará?",
         "options": ["Te da el código para que lo copies",
                     "Te guía con preguntas y pistas, sin darte la solución completa",
                     "Te niega cualquier ayuda"],
         "answer": 1,
         "explanation": "TutorIA nunca entrega la solución completa: te ayuda a construir el razonamiento con pistas graduadas."},
        {"id": "q2",
         "question": "TutorIA te explica algo que contradice el material del curso. ¿Qué haces?",
         "options": ["Le creo a TutorIA porque es una IA",
                     "Lo contrasto con el material y, si sigo con dudas, pregunto al docente",
                     "Ignoro el material del curso"],
         "answer": 1,
         "explanation": "Una IA puede equivocarse aunque suene segura. El material y el docente son tu referencia."},
        {"id": "q3",
         "question": "¿Qué información NO debes escribir en el chat?",
         "options": ["El mensaje de error de tu código",
                     "Tu número de documento, teléfono o correo personal",
                     "Lo que intentaste y lo que esperabas que pasara"],
         "answer": 1,
         "explanation": "Los datos personales no son necesarios para aprender. El código y el error sí ayudan."},
    ],
}


def public_content() -> dict:
    """Contenido del módulo sin las respuestas correctas."""
    return {
        "title": ONBOARDING["title"],
        "sections": ONBOARDING["sections"],
        "quiz": [{"id": q["id"], "question": q["question"], "options": q["options"]} for q in ONBOARDING["quiz"]],
    }


def evaluate(answers: dict[str, int]) -> dict:
    """Califica las respuestas. Se aprueba con todas correctas."""
    feedback = []
    score = 0
    for q in ONBOARDING["quiz"]:
        chosen = answers.get(q["id"])
        correct = chosen == q["answer"]
        score += int(correct)
        feedback.append({"id": q["id"], "correct": correct, "explanation": q["explanation"]})
    total = len(ONBOARDING["quiz"])
    return {"score": score, "total": total, "passed": score == total, "feedback": feedback}
