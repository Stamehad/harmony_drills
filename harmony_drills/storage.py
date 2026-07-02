from __future__ import annotations

from pathlib import Path
import json
import sqlite3
from typing import Any

from harmony_drills.drill_engine import SessionSettings


class Storage:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        return connection

    def _init_db(self) -> None:
        with self._connect() as connection:
            connection.executescript(
                """
                create table if not exists sessions (
                    id integer primary key autoincrement,
                    started_at text not null default current_timestamp,
                    completed_at text,
                    key_name text not null,
                    exercise_count integer not null,
                    sequence_length integer not null,
                    allowed_degrees text not null,
                    include_sevenths integer not null,
                    status text not null default 'active'
                );

                create table if not exists attempts (
                    id integer primary key autoincrement,
                    session_id integer not null,
                    exercise_index integer not null,
                    submitted_at text not null default current_timestamp,
                    answers text not null,
                    expected text not null,
                    correct_mask text not null,
                    is_correct integer not null,
                    foreign key (session_id) references sessions(id)
                );

                create table if not exists attempt_items (
                    id integer primary key autoincrement,
                    attempt_id integer not null,
                    position integer not null,
                    expected_degree integer not null,
                    answered_degree integer,
                    is_correct integer not null,
                    foreign key (attempt_id) references attempts(id)
                );
                """
            )

    def create_session(self, settings: SessionSettings, key_name: str) -> int:
        with self._connect() as connection:
            cursor = connection.execute(
                """
                insert into sessions (key_name, exercise_count, sequence_length, allowed_degrees, include_sevenths)
                values (?, ?, ?, ?, ?)
                """,
                (
                    key_name,
                    settings.exercise_count,
                    settings.sequence_length,
                    json.dumps(settings.allowed_degrees),
                    int(settings.include_sevenths),
                ),
            )
            return int(cursor.lastrowid)

    def complete_session(self, session_id: int, *, status: str) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                update sessions
                set completed_at = current_timestamp, status = ?
                where id = ?
                """,
                (status, session_id),
            )

    def log_attempt(
        self,
        *,
        session_id: int,
        exercise_index: int,
        answers: list[str],
        expected: list[str],
        correct_mask: list[bool],
    ) -> None:
        is_correct = int(all(correct_mask))
        with self._connect() as connection:
            cursor = connection.execute(
                """
                insert into attempts (session_id, exercise_index, answers, expected, correct_mask, is_correct)
                values (?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id,
                    exercise_index,
                    json.dumps(answers),
                    json.dumps(expected),
                    json.dumps(correct_mask),
                    is_correct,
                ),
            )
            attempt_id = int(cursor.lastrowid)
            connection.executemany(
                """
                insert into attempt_items (attempt_id, position, expected_degree, answered_degree, is_correct)
                values (?, ?, ?, ?, ?)
                """,
                [
                    (
                        attempt_id,
                        index,
                        int(expected[index]),
                        int(answers[index]) if answers[index].isdigit() else None,
                        int(correct_mask[index]),
                    )
                    for index in range(len(expected))
                ],
            )

    def aggregate_degree_stats(self) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                select
                    expected_degree as degree,
                    count(*) as attempts,
                    sum(is_correct) as correct
                from attempt_items
                group by expected_degree
                order by expected_degree
                """
            ).fetchall()
        stats = []
        for row in rows:
            attempts = int(row["attempts"])
            correct = int(row["correct"] or 0)
            stats.append(
                {
                    "degree": int(row["degree"]),
                    "attempts": attempts,
                    "correct": correct,
                    "accuracy": round((correct / attempts) * 100, 1) if attempts else 0.0,
                }
            )
        return stats

    def session_summary(self, session_id: int) -> dict[str, Any]:
        with self._connect() as connection:
            session_row = connection.execute(
                """
                select exercise_count, sequence_length, key_name, status
                from sessions
                where id = ?
                """,
                (session_id,),
            ).fetchone()
            totals = connection.execute(
                """
                select
                    count(*) as attempt_count,
                    coalesce(sum(is_correct), 0) as solved_exercises
                from attempts
                where session_id = ?
                """,
                (session_id,),
            ).fetchone()
            chord_totals = connection.execute(
                """
                select
                    count(*) as chord_attempts,
                    coalesce(sum(is_correct), 0) as chord_correct
                from attempt_items
                where attempt_id in (
                    select id from attempts where session_id = ?
                )
                """,
                (session_id,),
            ).fetchone()
        chord_attempts = int(chord_totals["chord_attempts"] or 0)
        chord_correct = int(chord_totals["chord_correct"] or 0)
        return {
            "keyName": session_row["key_name"],
            "exerciseCount": int(session_row["exercise_count"]),
            "sequenceLength": int(session_row["sequence_length"]),
            "status": session_row["status"],
            "attemptCount": int(totals["attempt_count"] or 0),
            "solvedExercises": int(totals["solved_exercises"] or 0),
            "chordAttempts": chord_attempts,
            "chordCorrect": chord_correct,
            "chordAccuracy": round((chord_correct / chord_attempts) * 100, 1) if chord_attempts else 0.0,
        }
