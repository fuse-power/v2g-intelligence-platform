from __future__ import annotations

import os
from pathlib import Path
from typing import Protocol, Sequence

from dotenv import load_dotenv


class DatabaseCursor(Protocol):
    def execute(self, sql: str, parameters: Sequence[object] = ()) -> DatabaseCursor: ...

    def executemany(
        self, sql: str, parameters: Sequence[Sequence[object]]
    ) -> DatabaseCursor: ...

    def fetchone(self) -> tuple[object, ...] | None: ...

    def fetchall(self) -> list[tuple[object, ...]]: ...


class DatabaseConnection(Protocol):
    def cursor(self) -> DatabaseCursor: ...

    def commit(self) -> None: ...

    def rollback(self) -> None: ...

    def close(self) -> None: ...


def get_database_connection() -> DatabaseConnection:
    """Open the configured Azure SQL Database connection."""
    env_file = Path(__file__).resolve().parents[2] / ".env"
    load_dotenv(env_file)
    connection_string = os.getenv("DATABASE_CONNECTION_STRING")
    if not connection_string:
        raise RuntimeError(
            "DATABASE_CONNECTION_STRING is not set. Add the Azure SQL connection "
            "string to your local .env file."
        )

    import pyodbc

    return pyodbc.connect(connection_string)


def get_local_database_connection(
    server: str | None = None,
    database: str | None = None,
    driver: str | None = None,
) -> DatabaseConnection:
    """Open a local SQL Server connection using Windows authentication."""
    env_file = Path(__file__).resolve().parents[2] / ".env"
    load_dotenv(env_file)
    server = server or os.getenv("LOCAL_SQL_SERVER")
    database = database or os.getenv("LOCAL_SQL_DATABASE")
    driver = driver or os.getenv("LOCAL_SQL_ODBC_DRIVER", "ODBC Driver 17 for SQL Server")
    if not server:
        raise RuntimeError("LOCAL_SQL_SERVER is not set.")
    if not database:
        raise RuntimeError("LOCAL_SQL_DATABASE is not set.")

    import pyodbc

    connection_string = (
        f"DRIVER={{{driver}}};SERVER={server};DATABASE={database};"
        "Trusted_Connection=yes;TrustServerCertificate=yes;Connection Timeout=30;"
    )
    return pyodbc.connect(connection_string)
