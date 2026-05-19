"""Persistance SQLite des sessions de consultation."""

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

DB_PATH = Path(__file__).resolve().parents[2] / "data" / "consultations.db"


def init_db() -> None:
  DB_PATH.parent.mkdir(parents=True, exist_ok=True)
  with _connect() as conn:
    conn.execute(
      """
      CREATE TABLE IF NOT EXISTS sessions (
        thread_id TEXT PRIMARY KEY,
        patient_case TEXT,
        state_json TEXT,
        status TEXT,
        created_at TEXT,
        updated_at TEXT
      )
      """
    )


@contextmanager
def _connect():
  conn = sqlite3.connect(DB_PATH, check_same_thread=False)
  conn.execute("PRAGMA journal_mode=WAL")
  conn.execute("PRAGMA synchronous=NORMAL")
  try:
    yield conn
    conn.commit()
  finally:
    conn.close()


def save_session(thread_id: str, patient_case: str, state: dict, status: str) -> None:
  now = datetime.utcnow().isoformat()
  with _connect() as conn:
    conn.execute(
      """
      INSERT INTO sessions (thread_id, patient_case, state_json, status, created_at, updated_at)
      VALUES (?, ?, ?, ?, ?, ?)
      ON CONFLICT(thread_id) DO UPDATE SET
        state_json = excluded.state_json,
        status = excluded.status,
        updated_at = excluded.updated_at
      """,
      (thread_id, patient_case, json.dumps(state, default=str), status, now, now),
    )


def load_session(thread_id: str) -> dict | None:
  with _connect() as conn:
    row = conn.execute(
      "SELECT thread_id, patient_case, state_json, status FROM sessions WHERE thread_id = ?",
      (thread_id,),
    ).fetchone()
  if not row:
    return None
  return {
    "thread_id": row[0],
    "patient_case": row[1],
    "state": json.loads(row[2]),
    "status": row[3],
  }
