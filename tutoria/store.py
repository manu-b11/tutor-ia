"""Persistencia en SQLite con identificadores seudonimizados (RNF2, RF5)."""
from __future__ import annotations

import hashlib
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
                        used_template: bool = False, llm_error: bool = False) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO interactions (ts, student, exercise, intent, level, query, reply, "
                "regenerations, used_template, llm_error) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (time.time(), student, exercise, intent, level, query, reply,
                 regenerations, int(used_template), int(llm_error)),
            )

    def recent(self, student: str, exercise: str, n: int) -> list[tuple[str, str]]:
        if n <= 0:
            return []
        with self._lock:
            rows = self._conn.execute(
                "SELECT query, reply FROM interactions WHERE student=? AND exercise=? "
                "ORDER BY id DESC LIMIT ?", (student, exercise, n),
            ).fetchall()
        return list(reversed(rows))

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
