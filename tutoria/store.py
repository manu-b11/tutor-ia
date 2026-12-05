"""Persistencia en SQLite con identificadores seudonimizados (RNF2, RF5)."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS attempts (
    student TEXT NOT NULL, exercise TEXT NOT NULL, n INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (student, exercise)
);
CREATE TABLE IF NOT EXISTS interactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL,
    student TEXT NOT NULL, exercise TEXT NOT NULL, intent TEXT NOT NULL, level INTEGER,
    query TEXT NOT NULL, reply TEXT NOT NULL,
    regenerations INTEGER NOT NULL DEFAULT 0, used_template INTEGER NOT NULL DEFAULT 0,
    llm_error INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_inter_student ON interactions (student, exercise, id);
CREATE TABLE IF NOT EXISTS traces (
    interaction_id INTEGER PRIMARY KEY,
    trace TEXT NOT NULL,
    FOREIGN KEY(interaction_id) REFERENCES interactions(id)
);
CREATE TABLE IF NOT EXISTS misconceptions (
    id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL,
    student TEXT NOT NULL, exercise TEXT NOT NULL, tag TEXT NOT NULL, concept TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_misc_student ON misconceptions (student, exercise);
CREATE TABLE IF NOT EXISTS resolved (
    student TEXT NOT NULL, exercise TEXT NOT NULL, ts REAL NOT NULL,
    PRIMARY KEY (student, exercise)
);
CREATE TABLE IF NOT EXISTS gates (
    student TEXT NOT NULL, exercise TEXT NOT NULL, level INTEGER NOT NULL, state TEXT NOT NULL,
    PRIMARY KEY (student, exercise, level)
);
CREATE TABLE IF NOT EXISTS reflections (
    id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL,
    student TEXT NOT NULL, exercise TEXT NOT NULL, kind TEXT NOT NULL, level INTEGER,
    hypothesis INTEGER NOT NULL DEFAULT 0, evidence INTEGER NOT NULL DEFAULT 0,
    next_action INTEGER NOT NULL DEFAULT 0, changed INTEGER NOT NULL DEFAULT 0,
    transfer INTEGER NOT NULL DEFAULT 0, skipped INTEGER NOT NULL DEFAULT 0,
    reason TEXT, text TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_refl_student ON reflections (student, exercise, kind);
CREATE TABLE IF NOT EXISTS onboarding (
    student TEXT PRIMARY KEY, ts REAL NOT NULL, score INTEGER NOT NULL, total INTEGER NOT NULL
);
"""


def pseudonymize(student_id: str, salt: str) -> str:
    """Identificador estable pero no reversible a simple vista."""
    return hashlib.sha256(f"{salt}:{student_id}".encode("utf-8")).hexdigest()[:16]


class Store:
    def __init__(self, path: str = ":memory:", *, busy_timeout_ms: int = 5000):
        self.path = path
        if path != ":memory:":
            db_path = Path(path).expanduser()
            db_path.parent.mkdir(parents=True, exist_ok=True)

        self._conn = sqlite3.connect(
            path,
            check_same_thread=False,
            timeout=busy_timeout_ms / 1000,
        )
        self._lock = threading.Lock()
        with self._lock:
            self._conn.execute(f"PRAGMA busy_timeout = {int(busy_timeout_ms)}")
            self._conn.execute("PRAGMA foreign_keys = ON")
            if path != ":memory:":
                # WAL permite lecturas concurrentes mientras se registra una interacción.
                self._conn.execute("PRAGMA journal_mode = WAL")
                self._conn.execute("PRAGMA synchronous = NORMAL")
            self._conn.executescript(SCHEMA)

    def ping(self) -> bool:
        """Comprueba que la conexión SQLite responde."""
        with self._lock:
            return self._conn.execute("SELECT 1").fetchone() == (1,)

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def __enter__(self) -> "Store":
        return self

    def __exit__(self, *exc_info) -> None:
        self.close()

    def get_attempts(self, student: str, exercise: str) -> int:
        with self._lock:
            row = self._conn.execute(
                "SELECT n FROM attempts WHERE student=? AND exercise=?", (student, exercise)
            ).fetchone()
        return row[0] if row else 0

    def increment_attempts(self, student: str, exercise: str) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO attempts (student, exercise, n) VALUES (?, ?, 1) "
                "ON CONFLICT(student, exercise) DO UPDATE SET n = n + 1",
                (student, exercise),
            )

    def log_interaction(self, *, student: str, exercise: str, intent: str, level: int | None,
                        query: str, reply: str, regenerations: int = 0,
                        used_template: bool = False, llm_error: bool = False) -> tuple[int, float]:
        """Guarda la interacción y devuelve (id, timestamp) para enlazar su traza."""
        now = time.time()
        with self._lock, self._conn:
            cur = self._conn.execute(
                "INSERT INTO interactions (ts, student, exercise, intent, level, query, reply, "
                "regenerations, used_template, llm_error) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (now, student, exercise, intent, level, query, reply,
                 regenerations, int(used_template), int(llm_error)),
            )
        return int(cur.lastrowid), now

    def log_trace(self, interaction_id: int, trace: dict) -> None:
        """Guarda la traza completa (filtro, versiones y reglas) de una interacción."""
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO traces (interaction_id, trace) VALUES (?,?)",
                (interaction_id, json.dumps(trace, ensure_ascii=False)),
            )

    def traces(self, student: str, exercise: str | None = None, limit: int = 20) -> list[dict]:
        """Trazas de un estudiante, en orden cronológico (las últimas `limit`)."""
        where, params = "WHERE i.student=?", [student]
        if exercise:
            where += " AND i.exercise=?"
            params.append(exercise)
        sql = ("SELECT trace FROM (SELECT t.trace AS trace, i.id AS id FROM traces t "
               "JOIN interactions i ON i.id=t.interaction_id " + where +
               " ORDER BY i.id DESC LIMIT ?) ORDER BY id ASC")
        params.append(limit)
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        return [json.loads(row[0]) for row in rows]

    def teacher_traces(self, exercise: str | None = None, limit: int = 50) -> list[dict]:
        """Trazas para el docente, sin identificadores de estudiantes."""
        where, params = "", []
        if exercise:
            where, params = "WHERE i.exercise=?", [exercise]
        sql = ("SELECT trace FROM (SELECT t.trace AS trace, i.id AS id FROM traces t "
               "JOIN interactions i ON i.id=t.interaction_id " + where +
               " ORDER BY i.id DESC LIMIT ?) ORDER BY id ASC")
        params.append(limit)
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        return [json.loads(row[0]) for row in rows]

    def purge_old_traces(self, days: int, *, now: float | None = None) -> int:
        """Elimina trazas e interacciones anteriores al periodo de retención.

        Se borran también las interacciones porque guardan la consulta y la respuesta;
        dejar solo la traza no reduciría el dato sensible. Devuelve cuántas trazas se borraron.
        """
        if days <= 0:
            return 0
        cutoff = (time.time() if now is None else now) - days * 86_400
        with self._lock, self._conn:
            cur = self._conn.execute(
                "DELETE FROM traces WHERE interaction_id IN "
                "(SELECT id FROM interactions WHERE ts < ?)", (cutoff,),
            )
            deleted = max(0, cur.rowcount)
            self._conn.execute("DELETE FROM interactions WHERE ts < ?", (cutoff,))
        return deleted

    def recent(self, student: str, exercise: str, n: int) -> list[tuple[str, str]]:
        if n <= 0:
            return []
        with self._lock:
            rows = self._conn.execute(
                "SELECT query, reply FROM interactions WHERE student=? AND exercise=? "
                "ORDER BY id DESC LIMIT ?", (student, exercise, n),
            ).fetchall()
        return list(reversed(rows))

    def last_intent(self, student: str, exercise: str) -> str | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT intent FROM interactions WHERE student=? AND exercise=? ORDER BY id DESC LIMIT 1",
                (student, exercise),
            ).fetchone()
        return row[0] if row else None

    # --- Errores conceptuales, ejercicios resueltos y módulo ético -------------------

    def log_misconceptions(self, student: str, exercise: str, items: list[tuple[str, str]]) -> None:
        """Registra pares (etiqueta, concepto) detectados en una consulta."""
        if not items:
            return
        now = time.time()
        with self._lock, self._conn:
            self._conn.executemany(
                "INSERT INTO misconceptions (ts, student, exercise, tag, concept) VALUES (?,?,?,?,?)",
                [(now, student, exercise, tag, concept) for tag, concept in items],
            )

    def mark_resolved(self, student: str, exercise: str) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT OR IGNORE INTO resolved (student, exercise, ts) VALUES (?,?,?)",
                (student, exercise, time.time()),
            )

    def record_onboarding(self, student: str, score: int, total: int) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO onboarding (student, ts, score, total) VALUES (?,?,?,?) "
                "ON CONFLICT(student) DO UPDATE SET ts=excluded.ts, score=excluded.score, total=excluded.total",
                (student, time.time(), score, total),
            )

    def has_onboarding(self, student: str) -> bool:
        with self._lock:
            return self._conn.execute(
                "SELECT 1 FROM onboarding WHERE student=?", (student,)
            ).fetchone() is not None

    def asked_gate(self, student: str, exercise: str) -> int | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT level FROM gates WHERE student=? AND exercise=? AND state='asked' "
                "ORDER BY level DESC LIMIT 1", (student, exercise),
            ).fetchone()
        return row[0] if row else None

    def gate_done(self, student: str, exercise: str, level: int) -> bool:
        with self._lock:
            return self._conn.execute(
                "SELECT 1 FROM gates WHERE student=? AND exercise=? AND level=? AND state='done'",
                (student, exercise, level),
            ).fetchone() is not None

    def open_gate(self, student: str, exercise: str, level: int) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT OR IGNORE INTO gates (student, exercise, level, state) VALUES (?,?,?,'asked')",
                (student, exercise, level),
            )

    def close_gate(self, student: str, exercise: str, level: int) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE gates SET state='done' WHERE student=? AND exercise=? AND level=?",
                (student, exercise, level),
            )

    def log_reflection(self, *, student: str, exercise: str, kind: str, level: int | None, text: str,
                       skipped: bool = False, reason: str | None = None, hypothesis: bool = False,
                       evidence: bool = False, next_action: bool = False, change: bool = False,
                       transfer: bool = False) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO reflections (ts, student, exercise, kind, level, hypothesis, evidence, next_action, "
                "changed, transfer, skipped, reason, text) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (time.time(), student, exercise, kind, level, int(hypothesis), int(evidence), int(next_action),
                 int(change), int(transfer), int(skipped), reason, text),
            )

    def metacognition_stats(self) -> dict:
        with self._lock:
            pre = self._conn.execute(
                "SELECT student, exercise, MAX(CASE WHEN skipped=0 THEN hypothesis+evidence+next_action ELSE -1 END) "
                "FROM reflections WHERE kind='pre' GROUP BY student, exercise").fetchall()
            levels = {(s, e): m for s, e, m in self._conn.execute(
                "SELECT student, exercise, MAX(level) FROM interactions GROUP BY student, exercise")}
            resolved = set(self._conn.execute("SELECT student, exercise FROM resolved").fetchall())
            post = {(s, e): t for s, e, t in self._conn.execute(
                "SELECT student, exercise, MAX(CASE WHEN skipped=0 THEN transfer ELSE 0 END) "
                "FROM reflections WHERE kind='post' GROUP BY student, exercise")}
            totals = {k: (n, s) for k, n, s in self._conn.execute(
                "SELECT kind, COUNT(*), COALESCE(SUM(skipped), 0) FROM reflections GROUP BY kind")}
        groups: dict[str, dict] = {}
        for student, exercise, best in pre:
            label = "omitida" if best < 0 else "vacia" if best == 0 else "completa" if best == 3 else "parcial"
            key = (student, exercise)
            g = groups.setdefault(label, {"n": 0, "resolved": 0, "level_sum": 0, "transfer": 0})
            g["n"] += 1
            g["resolved"] += key in resolved
            g["level_sum"] += levels.get(key) or 0
            g["transfer"] += bool(post.get(key))
        pre_n, pre_skipped = totals.get("pre", (0, 0))
        post_n, post_skipped = totals.get("post", (0, 0))
        return {
            "groups": {label: {"n": g["n"], "resolved": g["resolved"],
                               "avg_max_level": round(g["level_sum"] / g["n"], 2), "with_transfer": g["transfer"]}
                       for label, g in groups.items()},
            "pre_reflections": pre_n, "pre_skipped": pre_skipped,
            "post_reflections": post_n, "post_skipped": post_skipped,
            "post_with_transfer": sum(1 for v in post.values() if v),
        }

    def student_activity(self, student: str) -> dict:
        """Actividad de un estudiante por ejercicio (para su panel de progreso)."""
        with self._lock:
            inter = self._conn.execute(
                "SELECT exercise, COUNT(*), MAX(level), SUM(intent='reflexion') FROM interactions "
                "WHERE student=? GROUP BY exercise", (student,),
            ).fetchall()
            misc = self._conn.execute(
                "SELECT exercise, tag, concept, COUNT(*) FROM misconceptions WHERE student=? "
                "GROUP BY exercise, tag, concept", (student,),
            ).fetchall()
            resolved = {r[0] for r in self._conn.execute(
                "SELECT exercise FROM resolved WHERE student=?", (student,)).fetchall()}
        activity: dict[str, dict] = {}
        for ex, count, max_level, reflections in inter:
            activity[ex] = {"interactions": count, "max_level": max_level, "reflections": reflections or 0,
                            "resolved": ex in resolved, "misconceptions": {}}
        for ex, tag, concept, count in misc:
            entry = activity.setdefault(ex, {"interactions": 0, "max_level": None, "reflections": 0,
                                             "resolved": ex in resolved, "misconceptions": {}})
            entry["misconceptions"][tag] = {"concept": concept, "count": count}
        for ex in resolved:
            activity.setdefault(ex, {"interactions": 0, "max_level": None, "reflections": 0,
                                     "resolved": True, "misconceptions": {}})
        return activity

    def students(self) -> list[str]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT student FROM interactions UNION SELECT student FROM resolved "
                "UNION SELECT student FROM misconceptions"
            ).fetchall()
        return [r[0] for r in rows]

    def group_stats(self) -> dict:
        """Datos agregados del grupo para el panel docente. No expone identificadores."""
        with self._lock:
            levels = self._conn.execute(
                "SELECT level, COUNT(*) FROM interactions WHERE level IS NOT NULL GROUP BY level").fetchall()
            per_exercise = self._conn.execute(
                "SELECT exercise, COUNT(*), COUNT(DISTINCT student), MAX(level) FROM interactions GROUP BY exercise"
            ).fetchall()
            resolved = self._conn.execute(
                "SELECT exercise, COUNT(*) FROM resolved GROUP BY exercise").fetchall()
            stuck = self._conn.execute(
                "SELECT exercise, COUNT(DISTINCT student) FROM interactions WHERE level = 3 GROUP BY exercise"
            ).fetchall()
            misc = self._conn.execute(
                "SELECT tag, concept, COUNT(*), COUNT(DISTINCT student) FROM misconceptions "
                "GROUP BY tag, concept ORDER BY COUNT(*) DESC").fetchall()
            doubts = self._conn.execute(
                "SELECT exercise, intent, query, ts FROM interactions "
                "WHERE intent IN ('duda_conceptual', 'depuracion') ORDER BY id DESC LIMIT 15").fetchall()
            onboarding = self._conn.execute("SELECT COUNT(*) FROM onboarding").fetchone()[0]
            reflections = self._conn.execute(
                "SELECT COUNT(*) FROM interactions WHERE intent='reflexion'").fetchone()[0]
        return {
            "levels": {int(level): count for level, count in levels},
            "per_exercise": {ex: {"interactions": n, "students": st, "max_level": ml}
                             for ex, n, st, ml in per_exercise},
            "resolved": dict(resolved),
            "reached_n3": dict(stuck),
            "misconceptions": [{"tag": t, "concept": c, "count": n, "students": st} for t, c, n, st in misc],
            "recent_doubts": [{"exercise": ex, "intent": it, "query": q, "ts": ts} for ex, it, q, ts in doubts],
            "onboarding_completed": onboarding,
            "reflections": reflections,
            "metacognition": self.metacognition_stats(),
        }

    def summary(self, exercise: str | None = None) -> dict:
        """Resumen para el docente (RF5): consultas por ejercicio e intención, y salud de los guardarraíles."""
        where, params = ("WHERE exercise=?", (exercise,)) if exercise else ("", ())
        with self._lock:
            by_intent = self._conn.execute(
                f"SELECT exercise, intent, COUNT(*) FROM interactions {where} GROUP BY exercise, intent", params
            ).fetchall()
            totals = self._conn.execute(
                f"SELECT COUNT(*), COALESCE(SUM(regenerations),0), COALESCE(SUM(used_template),0), "
                f"COALESCE(SUM(llm_error),0), COUNT(DISTINCT student) FROM interactions {where}", params
            ).fetchone()
        by_exercise: dict[str, dict[str, int]] = {}
        for ex, intent, count in by_intent:
            by_exercise.setdefault(ex, {})[intent] = count
        return {
            "total_interactions": totals[0], "leak_regenerations": totals[1],
            "template_fallbacks": totals[2], "llm_errors": totals[3],
            "distinct_students": totals[4], "by_exercise": by_exercise,
        }
