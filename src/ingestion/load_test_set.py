"""Load data/synthetic/timely_test_set.json into test.Documents and test.DocumentVersions (never dbo).

- test.Documents is loaded with SET IDENTITY_INSERT ON so DocumentIds stay 1-150 and match the questions.
- Everything is written in one transaction; any error rolls back with nothing written.
- Aborts without writing if either test table already has rows.

    python src/ingestion/load_test_set.py
"""

import json
import os
import sys

import pyodbc
from dotenv import load_dotenv

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
DATA_PATH = os.path.join(ROOT, "data", "synthetic", "timely_test_set.json")
EXPECTED_DOCUMENTS = 150
EXPECTED_VERSIONS = 370

DOC_COLS = ["DocumentId", "DocCode", "EndpointId", "CanonicalUrl", "Title", "Publisher", "DocumentType",
            "BlobStoragePath", "Language", "IsTimeSensitive", "CreatedAt", "UpdatedAt"]
VER_COLS = ["DocumentId", "Version", "SupersedesVersion", "PublishedAt", "RetrievedAt", "ValidFrom", "ValidTo",
            "ContentHash", "Etag", "LastModifiedHttp", "RawText", "Status", "ClassificationConfidence", "Notes",
            "CreatedAt", "ClassificationJson"]


def insert_sql(table, cols):
    return f"INSERT INTO test.{table} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})"


def rows_for(records, cols):
    """Tuples in column order; a record with a missing or extra key is an error."""
    for r in records:
        if set(r) != set(cols):
            raise ValueError(f"Unexpected keys {sorted(set(r) ^ set(cols))} in record {r.get('DocumentId')}")
    return [tuple(r[c] for c in cols) for r in records]


def count(cur, table):
    cur.execute(f"SELECT COUNT(*) FROM test.{table}")
    return cur.fetchone()[0]


def main():
    load_dotenv(os.path.join(ROOT, ".env"))
    conn_str = os.getenv("DATABASE_CONNECTION_STRING")
    if not conn_str:
        sys.exit("DATABASE_CONNECTION_STRING is not set in .env")

    with open(DATA_PATH, encoding="utf-8") as f:
        data = json.load(f)
    docs = rows_for(data["documents"], DOC_COLS)
    versions = rows_for(data["document_versions"], VER_COLS)
    if (len(docs), len(versions)) != (EXPECTED_DOCUMENTS, EXPECTED_VERSIONS):
        sys.exit(f"File has {len(docs)} documents and {len(versions)} versions; "
                 f"expected {EXPECTED_DOCUMENTS} and {EXPECTED_VERSIONS}")

    conn = None
    try:
        conn = pyodbc.connect(conn_str, autocommit=False)
        cur = conn.cursor()
        existing = (count(cur, "Documents"), count(cur, "DocumentVersions"))
        if any(existing):
            raise RuntimeError(f"test tables are not empty (Documents={existing[0]}, "
                               f"DocumentVersions={existing[1]}); refusing to load")

        cur.execute("SET IDENTITY_INSERT test.Documents ON")
        cur.executemany(insert_sql("Documents", DOC_COLS), docs)
        cur.execute("SET IDENTITY_INSERT test.Documents OFF")
        cur.executemany(insert_sql("DocumentVersions", VER_COLS), versions)

        n_docs, n_versions = count(cur, "Documents"), count(cur, "DocumentVersions")
        if (n_docs, n_versions) != (EXPECTED_DOCUMENTS, EXPECTED_VERSIONS):
            raise RuntimeError(f"Row counts {n_docs}/{n_versions} do not match expected "
                               f"{EXPECTED_DOCUMENTS}/{EXPECTED_VERSIONS}")
        conn.commit()

        print("Committed.")
        print(f"test.Documents:        {count(cur, 'Documents')}")
        print(f"test.DocumentVersions: {count(cur, 'DocumentVersions')}")
        return 0
    except Exception:
        if conn is not None:
            try:
                conn.rollback()
            except pyodbc.Error:
                pass  # closing the connection without a commit rolls back too
        print("Failed; rolled back, nothing was written.", file=sys.stderr)
        raise
    finally:
        if conn is not None:
            conn.close()


if __name__ == "__main__":
    sys.exit(main())
