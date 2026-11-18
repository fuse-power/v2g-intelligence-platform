"""Embed dbo.Chunks.ChunkText with OpenAI and insert the vectors into dbo.Embeddings.

- Model is EMBEDDING_MODEL at EMBEDDING_DIMENSIONS.
- Only chunks with no row in dbo.Embeddings are embedded, BATCH_SIZE texts per API call.
- EmbeddingId is the ChunkId as text; CreatedAt is the current UTC time.

All rows are inserted in one transaction; any error rolls back with nothing written.

    python -m src.embeddings.embeddings [--local-db] [--dry-run]
"""

import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone

import pyodbc
from dotenv import load_dotenv
from openai import OpenAI

from ..database.connection import add_local_db_argument, get_database_connection

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
EMBEDDING_MODEL = "text-embedding-3-small"
EMBEDDING_DIMENSIONS = 1536
BATCH_SIZE = 100
VECTOR_PARAMETER_CHUNK_SIZE = 3000

load_dotenv(os.path.join(ROOT, ".env"))
DB_SCHEMA = os.getenv("DB_SCHEMA") or "dbo"
if not re.fullmatch(r"[A-Za-z_]+", DB_SCHEMA):
    sys.exit("DB_SCHEMA in .env may only contain letters and underscores")

SELECT_PENDING = f"""
    SELECT c.ChunkId, c.ChunkText
    FROM {DB_SCHEMA}.Chunks c
    WHERE NOT EXISTS (SELECT 1 FROM {DB_SCHEMA}.Embeddings e WHERE e.ChunkId = c.ChunkId)
    ORDER BY c.ChunkId"""
INSERT_EMBEDDING = f"""
    INSERT INTO {DB_SCHEMA}.Embeddings (EmbeddingId, ChunkId, Model, Dimensions, CreatedAt, Embedding)
    VALUES (?, ?, ?, ?, ?, CAST(? AS VECTOR({EMBEDDING_DIMENSIONS})))"""


INSERT_EMBEDDING = f"""
    INSERT INTO {DB_SCHEMA}.Embeddings (EmbeddingId, ChunkId, Model, Dimensions, CreatedAt, Embedding)
    VALUES (?, ?, ?, ?, ?, CAST(? AS VECTOR({EMBEDDING_DIMENSIONS})))"""


def embed(client, texts):
    """Embedding vectors for texts, in the same order."""
    vectors = []
    for start in range(0, len(texts), BATCH_SIZE):
        batch = texts[start:start + BATCH_SIZE]
        response = client.embeddings.create(model=EMBEDDING_MODEL, input=batch, dimensions=EMBEDDING_DIMENSIONS)
        vectors += [item.embedding for item in sorted(response.data, key=lambda item: item.index)]
        print(f"Embedded {len(vectors)}/{len(texts)} chunks")
    return vectors


def insert_embeddings(cursor, rows):
    """Insert ASCII vector JSON in bounded VARCHAR parameters to avoid legacy ODBC LOB bindings."""
    if not rows:
        return

    max_vector_length = max(len(row[-1]) for row in rows)
    vector_parameter_count = max(
        1,
        (max_vector_length + VECTOR_PARAMETER_CHUNK_SIZE - 1) // VECTOR_PARAMETER_CHUNK_SIZE,
    )
    vector_expression = "CAST(? AS VARCHAR(MAX))"
    if vector_parameter_count > 1:
        vector_expression += "".join(
            f" + CAST(? AS VARCHAR({VECTOR_PARAMETER_CHUNK_SIZE}))"
            for _ in range(vector_parameter_count - 1)
        )
    insert_sql = f"""
        INSERT INTO dbo.Embeddings (EmbeddingId, ChunkId, Model, Dimensions, CreatedAt, Embedding)
        VALUES (?, ?, ?, ?, ?, CAST({vector_expression} AS VECTOR({EMBEDDING_DIMENSIONS})))"""
    insert_rows = []
    for row in rows:
        vector_json = row[-1]
        vector_parts = [
            vector_json[index:index + VECTOR_PARAMETER_CHUNK_SIZE]
            for index in range(0, len(vector_json), VECTOR_PARAMETER_CHUNK_SIZE)
        ]
        vector_parts.extend([""] * (vector_parameter_count - len(vector_parts)))
        insert_rows.append((*row[:-1], *vector_parts))

    set_input_sizes = getattr(cursor, "setinputsizes", None)
    if set_input_sizes is None:
        raise TypeError("The database cursor does not support input-size binding.")
    set_input_sizes(
        [
            (pyodbc.SQL_VARCHAR, 256, 0),
            None,
            (pyodbc.SQL_VARCHAR, 256, 0),
            None,
            None,
            *[(pyodbc.SQL_VARCHAR, VECTOR_PARAMETER_CHUNK_SIZE, 0)] * vector_parameter_count,
        ]
    )
    cursor.fast_executemany = False
    cursor.executemany(insert_sql, insert_rows)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true",
                        help="print how many chunks would be embedded; call no API and write nothing")
    add_local_db_argument(parser)
    args = parser.parse_args(argv)

    load_dotenv(os.path.join(ROOT, ".env"))
    if not args.local_db and not os.getenv("DATABASE_CONNECTION_STRING"):
        sys.exit("DATABASE_CONNECTION_STRING is not set in .env; use --local-db for the local SQL Server.")
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key and not args.dry_run:
        sys.exit("OPENAI_API_KEY is not set in .env")

    conn = None
    try:
        conn = get_database_connection(local=args.local_db)
        cur = conn.cursor()
        cur.execute(SELECT_PENDING)
        chunks = cur.fetchall()
        if args.dry_run:
            conn.rollback()
            print(f"Dry run, nothing written. Would embed {len(chunks)} chunks.")
            return 0
        if not chunks:
            print("No chunks to embed.")
            return 0

        vectors = embed(OpenAI(api_key=api_key), [text for _, text in chunks])
        if len(vectors) != len(chunks):
            raise RuntimeError(f"Received {len(vectors)} embeddings for {len(chunks)} chunks.")
        created_at = datetime.now(timezone.utc).replace(tzinfo=None)
        rows = [(str(chunk_id), chunk_id, EMBEDDING_MODEL, EMBEDDING_DIMENSIONS, created_at, json.dumps(vector))
                for (chunk_id, _), vector in zip(chunks, vectors)]

        insert_embeddings(cur, rows)
        conn.commit()
        print(f"Inserted {len(rows)} Embeddings.")
        return 0
    except pyodbc.Error:
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass  # closing the connection without a commit rolls back too
        print("Failed; nothing was written.", file=sys.stderr)
        raise
    finally:
        if conn is not None:
            conn.close()


if __name__ == "__main__":
    sys.exit(main())
