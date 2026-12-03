"""Persist Ask Q&A turns for evaluation. Fail soft — never block the UI."""

from __future__ import annotations

import json
import logging
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)

_ROOT = Path(__file__).resolve().parents[2]
_JSONL_PATH = _ROOT / "src" / "ui" / "data" / "ask_interactions.jsonl"
_SQLITE_PATH = _ROOT / "src" / "ui" / "data" / "ask_interactions.sqlite3"

_CREATE_AZURE = """
IF NOT EXISTS (
    SELECT 1 FROM sys.tables t
    JOIN sys.schemas s ON s.schema_id = t.schema_id
    WHERE t.name = 'AskInteraction' AND s.name = 'dbo'
)
BEGIN
    CREATE TABLE dbo.AskInteraction (
        Id BIGINT IDENTITY(1,1) NOT NULL PRIMARY KEY,
        SessionId NVARCHAR(64) NOT NULL,
        Turn INT NOT NULL,
        Question NVARCHAR(MAX) NOT NULL,
        Answer NVARCHAR(MAX) NULL,
        Citations NVARCHAR(MAX) NULL,
        Model NVARCHAR(128) NULL,
        CreatedAt DATETIME2 NOT NULL CONSTRAINT DF_AskInteraction_CreatedAt
            DEFAULT SYSUTCDATETIME()
    );
END
"""

_INSERT_AZURE = """
INSERT INTO dbo.AskInteraction
    (SessionId, Turn, Question, Answer, Citations, Model, CreatedAt)
VALUES (?, ?, ?, ?, ?, ?, ?)
"""

_CREATE_SQLITE = """
CREATE TABLE IF NOT EXISTS ask_interaction (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    turn INTEGER NOT NULL,
    question TEXT NOT NULL,
    answer TEXT,
    citations TEXT,
    model TEXT,
    created_at TEXT NOT NULL
)
"""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _citations_json(citations: Any) -> str:
    try:
        return json.dumps(citations if citations is not None else [], default=str)
    except Exception:  # noqa: BLE001
        return "[]"


def _try_azure(
    session_id: str,
    turn: int,
    question: str,
    answer: str,
    citations_json: str,
    model: Optional[str],
    created_at: str,
) -> bool:
    try:
        from connection import use_azure, connect
    except Exception as exc:  # noqa: BLE001
        logger.debug("ask_logging azure import skipped: %s", exc)
        return False
    if not use_azure():
        return False
    # Allow opt-out when schema ownership blocks writes
    if os.environ.get("V2G_ASK_LOG_AZURE", "1").strip().lower() in {"0", "false", "no"}:
        return False
    try:
        with connect() as conn:
            cur = conn.cursor()
            try:
                cur.execute(_CREATE_AZURE)
                conn.commit()
            except Exception as exc:  # noqa: BLE001
                logger.warning("AskInteraction DDL skipped: %s", exc)
                try:
                    conn.rollback()
                except Exception:  # noqa: BLE001
                    pass
            # created_at may be ISO string; SQL Server DATETIME2 accepts it via pyodbc
            cur.execute(
                _INSERT_AZURE,
                (
                    session_id,
                    int(turn),
                    question,
                    answer,
                    citations_json,
                    model,
                    created_at.replace("Z", ""),
                ),
            )
            conn.commit()
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("AskInteraction Azure insert failed: %s", exc)
        return False


def _try_sqlite(
    session_id: str,
    turn: int,
    question: str,
    answer: str,
    citations_json: str,
    model: Optional[str],
    created_at: str,
) -> bool:
    try:
        _SQLITE_PATH.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(_SQLITE_PATH))
        try:
            conn.execute(_CREATE_SQLITE)
            conn.execute(
                """
                INSERT INTO ask_interaction
                    (session_id, turn, question, answer, citations, model, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id,
                    int(turn),
                    question,
                    answer,
                    citations_json,
                    model,
                    created_at,
                ),
            )
            conn.commit()
        finally:
            conn.close()
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("AskInteraction SQLite insert failed: %s", exc)
        return False


def _try_jsonl(
    session_id: str,
    turn: int,
    question: str,
    answer: str,
    citations_json: str,
    model: Optional[str],
    created_at: str,
) -> bool:
    try:
        _JSONL_PATH.parent.mkdir(parents=True, exist_ok=True)
        row = {
            "session_id": session_id,
            "turn": int(turn),
            "question": question,
            "answer": answer,
            "citations": json.loads(citations_json) if citations_json else [],
            "model": model,
            "created_at": created_at,
        }
        with _JSONL_PATH.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("AskInteraction JSONL append failed: %s", exc)
        return False


def log_ask_interaction(
    *,
    session_id: str,
    turn: int,
    question: str,
    answer: str,
    citations: Any,
    model: Optional[str] = None,
    created_at: Optional[str] = None,
) -> None:
    """Log one Q&A turn. Tries Azure SQL, then SQLite, then JSONL. Never raises."""
    try:
        created = created_at or _utc_now()
        cites = _citations_json(citations)
        if _try_azure(session_id, turn, question, answer, cites, model, created):
            return
        if _try_sqlite(session_id, turn, question, answer, cites, model, created):
            return
        _try_jsonl(session_id, turn, question, answer, cites, model, created)
    except Exception as exc:  # noqa: BLE001
        logger.warning("log_ask_interaction failed softly: %s", exc)
