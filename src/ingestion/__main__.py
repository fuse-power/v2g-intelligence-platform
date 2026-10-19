import sys

from ..database.connection import get_database_connection
from .rss_reader import ingest_rss_sources


def main() -> int:
    print("Connecting to Azure SQL...")
    try:
        print("Fetching active XML feeds and storing new document versions...")
        new_versions = ingest_rss_sources(get_database_connection)
        print("RSS ingestion completed.")
        print(f"New document versions stored: {new_versions}")
        return 0
    except Exception as exc:
        print(
            f"RSS demo failed ({type(exc).__name__}). "
            "Check your .env connection string, network access, and database schema.",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
