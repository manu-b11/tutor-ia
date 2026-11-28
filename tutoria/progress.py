"""Progreso del estudiante, mapa de conocimientos y panel del docente (RF5).

Estado de cada concepto para un estudiante:
- necesita_practica: tuvo errores conceptuales de ese concepto en ejercicios que aún no resuelve,
  o llegó al nivel N3 en un ejercicio sin resolver que usa ese concepto.
- dominado: resolvió al menos un ejercicio que usa el concepto y no tiene errores pendientes en él.
- en_progreso: trabajó en ejercicios con ese concepto, pero todavía no los resuelve.
- sin_iniciar: no ha trabajado ningún ejercicio con ese concepto.

Con ese estado se arma una ruta personalizada: material recomendado y siguientes ejercicios.
"""
from __future__ import annotations

from .concepts import CONCEPT_ORDER, CONCEPTS, concept_name
from .misconceptions import catalog
from .models import Exercise, Level
from .store import Store

STATUS_LABELS = {
    "dominado": "Dominado",
    "en_progreso": "En progreso",
    "necesita_practica": "Necesita práctica",
    "sin_iniciar": "Sin iniciar",
}


def _level_label(level: int | None) -> str | None:
    return None if level is None else Level(int(level)).label


def student_progress(store: Store, exercises: dict[str, Exercise], student: str) -> dict:
    """Progreso de UN estudiante (identificador ya seudonimizado)."""
    activity = store.student_activity(student)
    titles = catalog()

    exercise_rows = []
    for ex in exercises.values():
        act = activity.get(ex.id, {})
        exercise_rows.append({
            "id": ex.id, "title": ex.title, "concepts": ex.concepts,
            "interactions": act.get("interactions", 0),
            "max_level": _level_label(act.get("max_level")),
            "resolved": bool(act.get("resolved", False)),
            "reflections": act.get("reflections", 0),
            "misconceptions": [
                {"tag": tag, "title": titles.get(tag, {}).get("title", tag), "count": info["count"]}
                for tag, info in act.get("misconceptions", {}).items()
            ],
        })

    concept_ids = [c for c in CONCEPT_ORDER if c in CONCEPTS]
    concepts = []
    for cid in concept_ids:
        related = [ex for ex in exercises.values() if cid in ex.concepts]
        worked = [ex for ex in related if ex.id in activity]
        resolved = [ex for ex in related if activity.get(ex.id, {}).get("resolved")]
        pending_errors = sum(
            info["count"]
            for ex_id, act in activity.items() if not act.get("resolved")
            for info in act.get("misconceptions", {}).values() if info["concept"] == cid
        )
        stuck = [ex for ex in worked
                 if not activity[ex.id].get("resolved") and (activity[ex.id].get("max_level") or 0) >= int(Level.N3)]
        if pending_errors or stuck:
            status = "necesita_practica"
        elif resolved:
            status = "dominado"
        elif worked:
            status = "en_progreso"
        else:
            status = "sin_iniciar"
        # Conceptos de errores (p. ej. depuración) que no están ligados a ejercicios solo se muestran si aparecen.
        if not related and not pending_errors:
            continue
        concepts.append({
            "id": cid, "name": concept_name(cid), "status": status, "status_label": STATUS_LABELS[status],
            "exercises_resolved": len(resolved), "exercises_total": len(related),
            "pending_errors": pending_errors, "material": CONCEPTS[cid].material,
        })

    recommendations = []
    for c in concepts:
        if c["status"] != "necesita_practica":
            continue
        practice = [ex.id for ex in exercises.values()
                    if c["id"] in ex.concepts and not activity.get(ex.id, {}).get("resolved")][:2]
        recommendations.append({
            "concept": c["id"], "name": c["name"], "material": c["material"], "next_exercises": practice,
            "reason": (f"Tuviste {c['pending_errors']} error(es) conceptual(es) relacionados con este tema."
                       if c["pending_errors"] else "Llegaste al nivel de pista más alto en un ejercicio con este tema."),
        })
    if not recommendations:
        nxt = next((ex for ex in exercises.values() if not activity.get(ex.id, {}).get("resolved")), None)
        if nxt is not None:
            recommendations.append({
                "concept": None, "name": "Siguiente ejercicio", "material": None, "next_exercises": [nxt.id],
                "reason": "Vas bien. Continúa con el siguiente ejercicio sin resolver.",
            })

    return {
        "exercises": exercise_rows,
        "concepts": concepts,
        "recommendations": recommendations,
        "totals": {
            "resolved": sum(1 for r in exercise_rows if r["resolved"]),
            "exercises": len(exercise_rows),
            "interactions": sum(r["interactions"] for r in exercise_rows),
            "reflections": sum(r["reflections"] for r in exercise_rows),
        },
    }


def teacher_dashboard(store: Store, exercises: dict[str, Exercise]) -> dict:
    """Información agregada del grupo. No incluye identificadores de estudiantes."""
    stats = store.group_stats()
    summary = store.summary()
    titles = catalog()

    per_exercise = []
    for ex in exercises.values():
        info = stats["per_exercise"].get(ex.id, {})
        per_exercise.append({
            "id": ex.id, "title": ex.title, "concepts": ex.concepts,
            "interactions": info.get("interactions", 0), "students": info.get("students", 0),
            "resolved": stats["resolved"].get(ex.id, 0), "reached_n3": stats["reached_n3"].get(ex.id, 0),
            "by_intent": summary["by_exercise"].get(ex.id, {}),
        })

    # Estudiantes que necesitan práctica en cada concepto.
    concept_needs: dict[str, int] = {}
    for student in store.students():
        for c in student_progress(store, exercises, student)["concepts"]:
            if c["status"] == "necesita_practica":
                concept_needs[c["id"]] = concept_needs.get(c["id"], 0) + 1

    return {
        "totals": {
            "interactions": summary["total_interactions"],
            "students": summary["distinct_students"],
            "onboarding_completed": stats["onboarding_completed"],
            "resolved": sum(stats["resolved"].values()),
            "reflections": stats["reflections"],
            "leak_regenerations": summary["leak_regenerations"],
            "template_fallbacks": summary["template_fallbacks"],
            "llm_errors": summary["llm_errors"],
        },
        "metacognition": stats["metacognition"],
        "levels": {Level(k).label: v for k, v in sorted(stats["levels"].items())},
        "exercises": per_exercise,
        "misconceptions": [
            {**m, "title": titles.get(m["tag"], {}).get("title", m["tag"]), "concept_name": concept_name(m["concept"])}
            for m in stats["misconceptions"]
        ],
        "concepts_needing_practice": [
            {"id": cid, "name": concept_name(cid), "students": n, "material": CONCEPTS[cid].material}
            for cid, n in sorted(concept_needs.items(), key=lambda kv: -kv[1])
        ],
        "recent_doubts": [
            {**d, "exercise_title": exercises[d["exercise"]].title if d["exercise"] in exercises else d["exercise"]}
            for d in stats["recent_doubts"]
        ],
    }
