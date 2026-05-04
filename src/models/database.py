import sqlite3
import json
import os
from datetime import date, datetime
from typing import Optional, Dict, Any, List
from contextlib import contextmanager


DATABASE_PATH = os.getenv("DATABASE_PATH", "./study_buddy.db")


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


@contextmanager
def db_cursor():
    conn = get_connection()
    try:
        cursor = conn.cursor()
        yield cursor
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with db_cursor() as cur:
        cur.executescript("""
            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY,
                topic TEXT NOT NULL,
                difficulty_level TEXT NOT NULL DEFAULT 'easy',
                state_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS quiz_attempts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                question_id TEXT NOT NULL,
                question_text TEXT NOT NULL,
                user_answer TEXT NOT NULL,
                correct_answer TEXT NOT NULL,
                is_correct INTEGER NOT NULL,
                difficulty TEXT NOT NULL,
                topic TEXT NOT NULL,
                attempted_at TEXT NOT NULL,
                FOREIGN KEY (session_id) REFERENCES sessions(id)
            );

            CREATE TABLE IF NOT EXISTS user_progress (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                topic TEXT NOT NULL UNIQUE,
                easiness_factor REAL NOT NULL DEFAULT 2.5,
                interval_days INTEGER NOT NULL DEFAULT 1,
                repetitions INTEGER NOT NULL DEFAULT 0,
                next_review TEXT NOT NULL,
                last_score REAL NOT NULL DEFAULT 0.0,
                total_attempts INTEGER NOT NULL DEFAULT 0,
                correct_attempts INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS learning_streaks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                study_date TEXT NOT NULL UNIQUE,
                sessions_count INTEGER NOT NULL DEFAULT 1,
                total_score REAL NOT NULL DEFAULT 0.0
            );
        """)


# ─── Session persistence ────────────────────────────────────────────────────

def save_session(session_id: str, topic: str, difficulty: str, state: Dict[str, Any]) -> None:
    now = datetime.utcnow().isoformat()
    state_json = json.dumps(state)
    with db_cursor() as cur:
        cur.execute("""
            INSERT INTO sessions (id, topic, difficulty_level, state_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                difficulty_level = excluded.difficulty_level,
                state_json = excluded.state_json,
                updated_at = excluded.updated_at
        """, (session_id, topic, difficulty, state_json, now, now))


def load_session(session_id: str) -> Optional[Dict[str, Any]]:
    with db_cursor() as cur:
        cur.execute("SELECT state_json FROM sessions WHERE id = ?", (session_id,))
        row = cur.fetchone()
    if row:
        return json.loads(row["state_json"])
    return None


def list_sessions() -> List[Dict[str, Any]]:
    with db_cursor() as cur:
        cur.execute("""
            SELECT id, topic, difficulty_level, created_at, updated_at
            FROM sessions ORDER BY updated_at DESC LIMIT 50
        """)
        return [dict(r) for r in cur.fetchall()]


# ─── Quiz attempt logging ────────────────────────────────────────────────────

def log_quiz_attempt(
    session_id: str,
    question_id: str,
    question_text: str,
    user_answer: str,
    correct_answer: str,
    is_correct: bool,
    difficulty: str,
    topic: str,
) -> None:
    now = datetime.utcnow().isoformat()
    with db_cursor() as cur:
        cur.execute("""
            INSERT INTO quiz_attempts
                (session_id, question_id, question_text, user_answer, correct_answer,
                 is_correct, difficulty, topic, attempted_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (session_id, question_id, question_text, user_answer, correct_answer,
              1 if is_correct else 0, difficulty, topic, now))


# ─── User progress (spaced repetition backing store) ────────────────────────

def upsert_topic_progress(
    topic: str,
    easiness_factor: float,
    interval_days: int,
    repetitions: int,
    next_review: str,
    last_score: float,
    correct_delta: int,
    attempt_delta: int,
) -> None:
    now = datetime.utcnow().isoformat()
    with db_cursor() as cur:
        cur.execute("""
            INSERT INTO user_progress
                (topic, easiness_factor, interval_days, repetitions, next_review,
                 last_score, total_attempts, correct_attempts, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(topic) DO UPDATE SET
                easiness_factor  = excluded.easiness_factor,
                interval_days    = excluded.interval_days,
                repetitions      = excluded.repetitions,
                next_review      = excluded.next_review,
                last_score       = excluded.last_score,
                total_attempts   = total_attempts + ?,
                correct_attempts = correct_attempts + ?,
                updated_at       = excluded.updated_at
        """, (topic, easiness_factor, interval_days, repetitions, next_review,
              last_score, attempt_delta, correct_delta, now,
              attempt_delta, correct_delta))


def get_topic_progress(topic: str) -> Optional[Dict[str, Any]]:
    with db_cursor() as cur:
        cur.execute("SELECT * FROM user_progress WHERE topic = ?", (topic,))
        row = cur.fetchone()
    return dict(row) if row else None


def get_due_reviews(as_of: Optional[str] = None) -> List[Dict[str, Any]]:
    as_of = as_of or date.today().isoformat()
    with db_cursor() as cur:
        cur.execute(
            "SELECT * FROM user_progress WHERE next_review <= ? ORDER BY next_review",
            (as_of,),
        )
        return [dict(r) for r in cur.fetchall()]


def get_all_progress() -> List[Dict[str, Any]]:
    with db_cursor() as cur:
        cur.execute("SELECT * FROM user_progress ORDER BY updated_at DESC")
        return [dict(r) for r in cur.fetchall()]


# ─── Learning streaks ────────────────────────────────────────────────────────

def record_study_day(score: float) -> None:
    today = date.today().isoformat()
    with db_cursor() as cur:
        cur.execute("""
            INSERT INTO learning_streaks (study_date, sessions_count, total_score)
            VALUES (?, 1, ?)
            ON CONFLICT(study_date) DO UPDATE SET
                sessions_count = sessions_count + 1,
                total_score    = total_score + ?
        """, (today, score, score))


def get_streak() -> Dict[str, Any]:
    with db_cursor() as cur:
        cur.execute("SELECT study_date FROM learning_streaks ORDER BY study_date DESC")
        rows = [r["study_date"] for r in cur.fetchall()]

    if not rows:
        return {"current_streak": 0, "longest_streak": 0, "total_days": 0}

    from datetime import timedelta
    dates = sorted([date.fromisoformat(d) for d in rows], reverse=True)
    current_streak = 1
    longest_streak = 1
    temp = 1

    for i in range(1, len(dates)):
        if (dates[i - 1] - dates[i]).days == 1:
            temp += 1
            longest_streak = max(longest_streak, temp)
        else:
            if i == 1:
                current_streak = 0
            temp = 1

    if len(dates) > 1 and (date.today() - dates[0]).days > 1:
        current_streak = 0
    else:
        current_streak = temp if (date.today() - dates[0]).days <= 1 else 0

    return {
        "current_streak": current_streak,
        "longest_streak": longest_streak,
        "total_days": len(dates),
    }


# ─── Analytics ───────────────────────────────────────────────────────────────

def get_session_accuracy_history(session_id: str) -> List[Dict[str, Any]]:
    with db_cursor() as cur:
        cur.execute("""
            SELECT attempted_at, is_correct, difficulty, topic
            FROM quiz_attempts
            WHERE session_id = ?
            ORDER BY attempted_at
        """, (session_id,))
        return [dict(r) for r in cur.fetchall()]


def get_weak_topics(limit: int = 5) -> List[Dict[str, Any]]:
    with db_cursor() as cur:
        cur.execute("""
            SELECT topic,
                   SUM(is_correct) AS correct,
                   COUNT(*) AS total,
                   ROUND(100.0 * SUM(is_correct) / COUNT(*), 1) AS accuracy
            FROM quiz_attempts
            GROUP BY topic
            HAVING total >= 3
            ORDER BY accuracy ASC
            LIMIT ?
        """, (limit,))
        return [dict(r) for r in cur.fetchall()]
