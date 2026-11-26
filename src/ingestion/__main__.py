import argparse
import sys

from ..database.connection import add_local_db_argument, get_database_connection
from .rss_reader import ingest_rss_sources


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Ingest configured RSS sources.")
    add_local_db_argument(parser)
    args = parser.parse_args([] if argv is None else argv)
    database_name = "local SQL Server" if args.local_db else "Azure SQL"
    print(f"Connecting to {database_name}...")
    try:
        print("Fetching active XML feeds and storing new document versions...")
        connection_factory = (
            (lambda: get_database_connection(local=True))
            if args.local_db
            else get_database_connection
        )
        new_versions = ingest_rss_sources(connection_factory)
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
    raise SystemExit(main(sys.argv[1:]))
