"""Dual backend for Streamlit: Azure SQL (real) or local SQLite (demo).

Prefer Azure when V2G_DB_BACKEND=azure or AZURE_SQL_CONNECTION_STRING is set.
Current documents come from dbo.VDocumentCurrent (alias of v_document_current).
"""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Optional

_DEFAULT_REL = Path("src") / "database" / "data" / "v2g.sqlite3"


def current_doc_view() -> str:
    """SQL Server / SQLite name for the active-document view."""
    return os.environ.get("V2G_CURRENT_DOC_VIEW", "dbo.VDocumentCurrent").strip()


def use_azure() -> bool:
    backend = os.environ.get("V2G_DB_BACKEND", "").strip().lower()
    if backend in {"azure", "sqlserver", "mssql"}:
        return True
    if os.environ.get("AZURE_SQL_CONNECTION_STRING", "").strip():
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


def _azure_connection_string() -> str:
    direct = os.environ.get("AZURE_SQL_CONNECTION_STRING", "").strip()
    if direct:
        return direct
    server = os.environ["AZURE_SQL_SERVER"].strip()
    database = os.environ["AZURE_SQL_DATABASE"].strip()
    user = os.environ.get("AZURE_SQL_USER", "").strip()
    password = os.environ.get("AZURE_SQL_PASSWORD", "").strip()
    driver = os.environ.get(
        "AZURE_SQL_DRIVER", "ODBC Driver 18 for SQL Server"
    ).strip()
    return (
        f"Driver={{{driver}}};"
        f"Server=tcp:{server},1433;"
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
            "Set DATABASE_PATH or configure Azure (V2G_DB_BACKEND=azure)."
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
    if use_azure():
        db = os.environ.get("AZURE_SQL_DATABASE", "azure").strip() or "azure"
        return f"Azure SQL ({db}) · {view_sql_name()}"
    return f"SQLite · {view_sql_name()}"
