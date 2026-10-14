from __future__ import annotations

import os
from pathlib import Path
from typing import Protocol, Sequence

from dotenv import load_dotenv


class DatabaseCursor(Protocol):
    def execute(self, sql: str, parameters: Sequence[object] = ()) -> DatabaseCursor: ...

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
