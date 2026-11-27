"""Flujo de una consulta (Figura 1): clasificar → política → recuperar → generar → filtrar → responder."""
from __future__ import annotations

import json
from pathlib import Path

from .config import Settings
from .guard import check_leak
from .intent import classify
from .llm import LLMClient
from .models import Exercise, Intent, Level, TutorReply
from .policy import PolicyEngine
from .privacy import scrub_pii
from .prompts import REDIRECT, TEAM_SUGGESTION, TEMPLATES, build_system_prompt
from .retrieval import Retriever
from .store import Store, pseudonymize


def load_exercises(path: Path) -> dict[str, Exercise]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return {e["id"]: Exercise(e["id"], e["title"], e["statement"], e["reference_solutions"]) for e in data}


class UnknownExercise(KeyError):
    pass


class TutorService:
    def __init__(self, settings: Settings, store: Store, retriever: Retriever,
                 llm: LLMClient, exercises: dict[str, Exercise]):
        self.settings, self.store, self.retriever = settings, store, retriever
        self.llm, self.exercises = llm, exercises
        self.policy = PolicyEngine(store)

    def close(self) -> None:
        """Cierra los recursos propios (SQLite y, si aplica, ChromaDB)."""
        self.store.close()
        close = getattr(self.retriever, "close", None)
        if callable(close):
            close()

    def handle(self, student_id: str, exercise_id: str, message: str) -> TutorReply:
        exercise = self.exercises.get(exercise_id)
        if exercise is None:
            raise UnknownExercise(exercise_id)

        pid = pseudonymize(student_id, self.settings.pseudonym_salt)
        safe_message = scrub_pii(message)
        intent = classify(safe_message, self.llm)
        decision = self.policy.decide(pid, exercise_id, intent)

        # Intención "otra": no se gasta una llamada al modelo.
        if decision.level is None:
            return self._finish(pid, exercise_id, decision.intent, None, safe_message, REDIRECT, [], False)

        chunks = [c for c, _ in self.retriever.search(
            f"{exercise.title} {safe_message}", self.settings.top_k, self.settings.min_retrieval_score)]
        # Varios fragmentos pueden venir de la misma sección; se cita una vez.
        sources = list(dict.fromkeys(c.citation for c in chunks))
        history = [m for q, r in self.store.recent(pid, exercise_id, self.settings.history_turns)
                   for m in ({"role": "user", "content": q}, {"role": "assistant", "content": r})]
        messages = [*history, {"role": "user", "content": safe_message}]

        reply, regenerations, used_template, llm_error = self._generate_safely(
            exercise, decision.level, chunks, messages)

        if used_template:
            sources = []
        elif sources:
            reply += "\n\nMaterial del curso: " + "; ".join(sources)
        if decision.suggest_teacher:
            reply += TEAM_SUGGESTION

        if decision.counts_as_attempt:
            self.store.increment_attempts(pid, exercise_id)
        return self._finish(pid, exercise_id, decision.intent, decision.level, safe_message, reply, sources,
                            decision.suggest_teacher, regenerations, used_template, llm_error)

    def _generate_safely(self, exercise, level, chunks, messages):
        """Genera y filtra. Tras `max_regenerations` rechazos o ante un error del modelo, usa plantilla."""
        s = self.settings
        for attempt in range(s.max_regenerations + 1):
            system = build_system_prompt(exercise, level, chunks, strict=attempt > 0)
            try:
                candidate = self.llm.complete(system, messages)
            except Exception:
                return TEMPLATES[level], attempt, True, True
            leak = check_leak(candidate, exercise.reference_solutions,
                              max_code_lines=s.max_code_lines, threshold=s.similarity_threshold)
            if not leak.is_leak:
                return candidate.strip(), attempt, False, False
        return TEMPLATES[level], s.max_regenerations + 1, True, False

    def _finish(self, pid, exercise_id, intent: Intent, level: Level | None, query, reply, sources,
                suggest_teacher, regenerations=0, used_template=False, llm_error=False) -> TutorReply:
        self.store.log_interaction(
            student=pid, exercise=exercise_id, intent=intent.value, level=None if level is None else int(level),
            query=query, reply=reply, regenerations=regenerations, used_template=used_template, llm_error=llm_error)
        return TutorReply(reply=reply, intent=intent.value, level=None if level is None else level.label,
                          sources=sources, suggest_teacher=suggest_teacher,
                          regenerations=regenerations, used_template=used_template)
