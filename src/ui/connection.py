"""Dual backend for Streamlit: Azure SQL or local SQLite.

Prefer Azure when ``V2G_DB_BACKEND`` is azure/mssql/sqlserver, or when
``AZURE_SQL_CONNECTION_STRING`` / ``DATABASE_CONNECTION_STRING`` / server+db
env vars are set (matches ``run-streamlit-azure.ps1``). Otherwise open the
local mock at ``DATABASE_PATH`` or ``src/database/data/v2g.sqlite3``.

Current documents come from ``dbo.VDocumentCurrent`` (SQLite: ``v_document_current``).
"""

from __future__ import annotations

import os
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Optional

_DEFAULT_REL = Path("src") / "database" / "data" / "v2g.sqlite3"


def current_doc_view() -> str:
    """SQL Server / SQLite name for the active-document view."""
    return os.environ.get("V2G_CURRENT_DOC_VIEW", "dbo.VDocumentCurrent").strip()


def _odbc_connection_env() -> str:
    """Raw ODBC string from AZURE_SQL_CONNECTION_STRING or DATABASE_CONNECTION_STRING."""
    return (
        os.environ.get("AZURE_SQL_CONNECTION_STRING", "").strip()
        or os.environ.get("DATABASE_CONNECTION_STRING", "").strip()
    )


def use_azure() -> bool:
    backend = os.environ.get("V2G_DB_BACKEND", "").strip().lower()
    if backend in {"azure", "sqlserver", "mssql"}:
        return True
    if _odbc_connection_env():
        return True
    if os.environ.get("AZURE_SQL_SERVER", "").strip() and os.environ.get(
        "AZURE_SQL_DATABASE", ""
    ).strip():
        return True
    return False


def default_sqlite_path() -> Path:
    env = os.environ.get("DATABASE_PATH", "").strip()
    if env:
        return Path(env).expanduser().resolve()
    return (Path.cwd() / _DEFAULT_REL).resolve()


def _parse_odbc_kv(conn_str: str) -> dict[str, str]:
    """Parse ODBC key=value; pairs (case-insensitive keys)."""
    out: dict[str, str] = {}
    for piece in conn_str.split(";"):
        piece = piece.strip()
        if not piece or "=" not in piece:
            continue
        key, val = piece.split("=", 1)
        out[key.strip().lower()] = val.strip()
    return out


def _azure_connection_string() -> str:
    """Resolve ODBC string for pyodbc (never log this value)."""
    direct = _odbc_connection_env()
    if direct:
        return direct

    server = os.environ.get("AZURE_SQL_SERVER", "").strip()
    database = os.environ.get("AZURE_SQL_DATABASE", "").strip()
    if not server or not database:
        raise RuntimeError(
            "Azure SQL selected but no connection string or "
            "AZURE_SQL_SERVER + AZURE_SQL_DATABASE were set."
        )
    user = os.environ.get("AZURE_SQL_USER", "").strip()
    password = os.environ.get("AZURE_SQL_PASSWORD", "").strip()
    driver = os.environ.get(
        "AZURE_SQL_DRIVER", "ODBC Driver 18 for SQL Server"
    ).strip()
    host = server
    m = re.match(r"tcp:(.+)$", server, flags=re.I)
    if m:
        host = m.group(1)
    if "," not in host:
        host = f"{host},1433"
    return (
        f"Driver={{{driver}}};"
        f"Server=tcp:{host};"
        f"Database={database};"
        f"Uid={user};"
        f"Pwd={password};"
        "Encrypt=yes;"
        "TrustServerCertificate=no;"
        "Connection Timeout=30;"
    )


@contextmanager
def connect() -> Iterator[Any]:
    """Yield a DB-API connection (pyodbc or sqlite3) with row_factory-like rows."""
    if use_azure():
        import pyodbc

        conn = pyodbc.connect(_azure_connection_string())
        try:
            yield conn
        finally:
            conn.close()
        return

    path = default_sqlite_path()
    if not path.is_file():
        raise FileNotFoundError(
            f"SQLite database not found at {path}. "
            "Set DATABASE_PATH, or configure Azure "
            "(V2G_DB_BACKEND / DATABASE_CONNECTION_STRING)."
        )
    uri = path.as_uri() + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def _rows_as_dicts(cursor: Any) -> list[dict[str, Any]]:
    cols = [d[0] for d in cursor.description] if cursor.description else []
    out: list[dict[str, Any]] = []
    for row in cursor.fetchall():
        if isinstance(row, sqlite3.Row):
            out.append(dict(row))
        else:
            out.append(dict(zip(cols, row)))
    return out


def fetch_all(sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    with connect() as conn:
        cur = conn.cursor()
        cur.execute(sql, params)
        return _rows_as_dicts(cur)


def fetch_one(sql: str, params: tuple[Any, ...] = ()) -> Optional[dict[str, Any]]:
    rows = fetch_all(sql, params)
    return rows[0] if rows else None


def fetch_scalar(sql: str, params: tuple[Any, ...] = ()) -> Any:
    row = fetch_one(sql, params)
    if not row:
        return 0
    return next(iter(row.values()))


def view_sql_name() -> str:
    """Qualified view name for the active backend."""
    if use_azure():
        return current_doc_view()
    # SQLite view from DDL (unqualified)
    name = current_doc_view()
    if "." in name:
        return name.split(".")[-1]
    return name or "v_document_current"


def backend_label() -> str:
    """User-facing corpus label (no server / password details)."""
    return "Connected corpus"


def azure_database_name() -> str:
    """Best-effort database name for diagnostics (no secrets)."""
    db = os.environ.get("AZURE_SQL_DATABASE", "").strip()
    if db:
        return db
    raw = _odbc_connection_env()
    if raw:
        return _parse_odbc_kv(raw).get("database", "azure") or "azure"
    return "azure"

