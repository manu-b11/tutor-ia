"""Flujo de una consulta (Figura 1): clasificar → política → recuperar → generar → filtrar → responder."""
from __future__ import annotations

import json
import os
from dataclasses import replace
from pathlib import Path

from . import ethics
from .config import Settings
from .guard import check_leak
from .intent import classify, classify_by_rules
from .llm import LLMClient
from .misconceptions import detect as detect_misconceptions
from .metacognition import (HYPOTHESIS_ACK, POST_NEXT, POST_PROMPT, POST_SKIP_ACK, POST_THANKS, PRE_PROMPT,
                            SKIP_ACK, THANKS, TRANSFER_NUDGE, analyze_post, analyze_pre, missing_hint, parse_skip)
from .models import Exercise, Intent, Level, TutorReply
from .policy import PolicyEngine
from .privacy import scrub_pii
from .progress import student_progress, teacher_dashboard
from .prompts import (build_chat_prompt, MISCONCEPTION_HINT, REDIRECT, REFLECTION_PROMPT, REFLECTION_THANKS, TEAM_SUGGESTION,
                      TEMPLATES, build_system_prompt, level_output_ok, skeleton_from_reference)
from .retrieval import Retriever
from .store import Store, pseudonymize


def load_exercises(path: Path) -> dict[str, Exercise]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return {e["id"]: Exercise(e["id"], e["title"], e["statement"], e["reference_solutions"],
                              list(e.get("concepts", []))) for e in data}


class UnknownExercise(KeyError):
    pass


class TutorService:
    def __init__(self, settings: Settings, store: Store, retriever: Retriever,
                 llm: LLMClient, exercises: dict[str, Exercise], metacognition: bool | None = None):
        self.metacognition = (os.getenv("TUTORIA_METACOGNITION", "0") == "1"
                              if metacognition is None else metacognition)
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

        pid = self.pseudonym(student_id)
        safe_message = scrub_pii(message)
        # Reflexión de cierre: si el turno anterior fue el cierre del ejercicio y el mensaje no es una
        # duda, un error ni un pedido de solución, se guarda como reflexión sin llamar al modelo.
        by_rules = classify_by_rules(safe_message)
        if self.metacognition and by_rules is not Intent.CIERRE:
            asked = self.store.asked_gate(pid, exercise_id)
            if asked is not None:
                return self._after_pre_reflection(pid, exercise, asked, safe_message)
        if by_rules is None and self.store.last_intent(pid, exercise_id) == Intent.CIERRE.value:
            intent = Intent.REFLEXION
        else:
            intent = by_rules if by_rules is not None else classify(safe_message, self.llm)
        decision = self.policy.decide(pid, exercise_id, intent)

        if decision.intent is Intent.CIERRE:
            self.store.mark_resolved(pid, exercise_id)
            prompt = POST_PROMPT if self.metacognition else REFLECTION_PROMPT
            return self._finish(pid, exercise_id, Intent.CIERRE, None, safe_message, prompt, [], False)
        if decision.intent is Intent.REFLEXION:
            if self.metacognition:
                return self._post_reflection(pid, exercise_id, safe_message)
            return self._finish(pid, exercise_id, Intent.REFLEXION, None, safe_message, REFLECTION_THANKS, [], False)

        # Intención "otra": no se gasta una llamada al modelo.
        if decision.level is None:
            return self._chat(pid, exercise, decision.intent, safe_message)

        if (self.metacognition and decision.level >= Level.N2
                and not self.store.gate_done(pid, exercise_id, int(decision.level))):
            self.store.open_gate(pid, exercise_id, int(decision.level))
            return self._finish(pid, exercise_id, decision.intent, None, safe_message, PRE_PROMPT, [], False)

        return self._answer(pid, exercise, decision, safe_message)

    def _chat(self, pid: str, exercise: Exercise, intent: Intent, message: str) -> TutorReply:
        """Saludos y mensajes ambiguos: respuesta natural del modelo; si falla o filtra, usa REDIRECT."""
        history = [m for q, r in self.store.recent(pid, exercise.id, self.settings.history_turns)
                   for m in ({"role": "user", "content": q}, {"role": "assistant", "content": r})]
        try:
            text = self.llm.complete(build_chat_prompt(exercise, first_turn=not history),
                                     [*history, {"role": "user", "content": message}]).strip()
            leak = check_leak(text, exercise.reference_solutions, max_code_lines=self.settings.max_code_lines,
                              threshold=self.settings.similarity_threshold)
            if not text or leak.is_leak:
                text = REDIRECT
        except Exception:
            text = REDIRECT
        return self._finish(pid, exercise.id, intent, None, message, text, [], False)

    def _after_pre_reflection(self, pid: str, exercise: Exercise, level: int, text: str) -> TutorReply:
        self.store.close_gate(pid, exercise.id, level)
        reason = parse_skip(text)
        useful = False
        if reason is not None:
            self.store.log_reflection(student=pid, exercise=exercise.id, kind="pre", level=level, text=text,
                                      skipped=True, reason=reason)
            prefix = SKIP_ACK
        else:
            analysis = analyze_pre(text)
            self.store.log_reflection(student=pid, exercise=exercise.id, kind="pre", level=level, text=text,
                                      hypothesis=analysis.hypothesis, evidence=analysis.evidence,
                                      next_action=analysis.next_action)
            useful = analysis.useful
            prefix = HYPOTHESIS_ACK if useful else THANKS + missing_hint(analysis)
        decision = self.policy.decide(pid, exercise.id, Intent.DEPURACION)
        if useful:
            decision = replace(decision, level=Level(max(int(decision.level) - 1, 0)),
                               counts_as_attempt=False, suggest_teacher=False)
        return self._answer(pid, exercise, decision, text, prefix)

    def _post_reflection(self, pid: str, exercise_id: str, text: str) -> TutorReply:
        reason = parse_skip(text)
        if reason is not None:
            self.store.log_reflection(student=pid, exercise=exercise_id, kind="post", level=None, text=text,
                                      skipped=True, reason=reason)
            reply = POST_SKIP_ACK
        else:
            analysis = analyze_post(text)
            self.store.log_reflection(student=pid, exercise=exercise_id, kind="post", level=None, text=text,
                                      change=analysis.change, transfer=analysis.transfer)
            reply = POST_THANKS + (POST_NEXT if analysis.transfer else TRANSFER_NUDGE)
        return self._finish(pid, exercise_id, Intent.REFLEXION, None, text, reply, [], False)

    def _answer(self, pid: str, exercise: Exercise, decision, safe_message: str, prefix: str = "") -> TutorReply:
        exercise_id = exercise.id
        # Errores conceptuales probables en el código o el mensaje de error del estudiante.
        misconceptions = detect_misconceptions(safe_message, exercise)
        self.store.log_misconceptions(pid, exercise_id, [(m.tag, m.concept) for m in misconceptions])

        chunks = [c for c, _ in self.retriever.search(
            f"{exercise.title} {safe_message}", self.settings.top_k, self.settings.min_retrieval_score)]
        # Varios fragmentos pueden venir de la misma sección; se cita una vez.
        sources = list(dict.fromkeys(c.citation for c in chunks))
        history = [m for q, r in self.store.recent(pid, exercise_id, self.settings.history_turns)
                   for m in ({"role": "user", "content": q}, {"role": "assistant", "content": r})]
        messages = [*history, {"role": "user", "content": safe_message}]

        reply, regenerations, used_template, llm_error = self._generate_safely(
            exercise, decision.level, chunks, messages, misconceptions)
        reply = prefix + reply

        # Desde N1, la pregunta sobre el concepto se agrega siempre (no depende de que el modelo la formule).
        if misconceptions and decision.level > Level.N0:
            first = misconceptions[0]
            reply += MISCONCEPTION_HINT.format(title=first.title, question=first.question)
            sources = list(dict.fromkeys([*sources, first.material]))

        if used_template:
            sources = [first.material] if misconceptions and decision.level > Level.N0 else []
        if sources:
            reply += "\n\nMaterial del curso: " + "; ".join(sources)
        if decision.suggest_teacher:
            reply += TEAM_SUGGESTION

        if decision.counts_as_attempt:
            self.store.increment_attempts(pid, exercise_id)
        result = self._finish(pid, exercise_id, decision.intent, decision.level, safe_message, reply, sources,
                              decision.suggest_teacher, regenerations, used_template, llm_error)
        result.misconceptions = [m.as_dict() for m in misconceptions]
        return result

    def pseudonym(self, student_id: str) -> str:
        return pseudonymize(student_id, self.settings.pseudonym_salt)

    # --- Módulo de uso ético (RNF5) ---------------------------------------------------

    def onboarding_done(self, student_id: str) -> bool:
        return self.store.has_onboarding(self.pseudonym(student_id))

    def complete_onboarding(self, student_id: str, answers: dict[str, int]) -> dict:
        result = ethics.evaluate(answers)
        if result["passed"]:
            self.store.record_onboarding(self.pseudonym(student_id), result["score"], result["total"])
        return result

    # --- Progreso y panel docente (RF5) -----------------------------------------------

    def progress(self, student_id: str) -> dict:
        return student_progress(self.store, self.exercises, self.pseudonym(student_id))

    def dashboard(self) -> dict:
        return teacher_dashboard(self.store, self.exercises)

    def _generate_safely(self, exercise, level, chunks, messages, misconceptions=None):
        """Genera y filtra. Tras `max_regenerations` rechazos o ante un error del modelo, usa plantilla."""
        s = self.settings
        for attempt in range(s.max_regenerations + 1):
            system = build_system_prompt(exercise, level, chunks, strict=attempt > 0, misconceptions=misconceptions)
            try:
                candidate = self.llm.complete(system, messages)
            except Exception:
                return self._fallback_reply(exercise, level), attempt, True, True
            leak = check_leak(candidate, exercise.reference_solutions,
                              max_code_lines=s.max_code_lines, threshold=s.similarity_threshold)
            if not leak.is_leak and level_output_ok(level, candidate):
                return candidate.strip(), attempt, False, False
        return self._fallback_reply(exercise, level), s.max_regenerations + 1, True, False

    @staticmethod
    def _fallback_reply(exercise: Exercise, level: Level) -> str:
        """Respuesta de último recurso. En N3 garantiza un esqueleto con huecos."""
        if level == Level.N3:
            skeleton = skeleton_from_reference(exercise.reference_solutions)
            return ("Completa este esqueleto con los datos de tu ejercicio:\n"
                    f"```python\n{skeleton}\n```\n¿Qué va en cada ___?")
        return TEMPLATES[level]

    def _finish(self, pid, exercise_id, intent: Intent, level: Level | None, query, reply, sources,
                suggest_teacher, regenerations=0, used_template=False, llm_error=False) -> TutorReply:
        self.store.log_interaction(
            student=pid, exercise=exercise_id, intent=intent.value, level=None if level is None else int(level),
            query=query, reply=reply, regenerations=regenerations, used_template=used_template, llm_error=llm_error)
        return TutorReply(reply=reply, intent=intent.value, level=None if level is None else level.label,
                          sources=sources, suggest_teacher=suggest_teacher,
                          regenerations=regenerations, used_template=used_template)
