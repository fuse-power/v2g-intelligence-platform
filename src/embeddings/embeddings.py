"""Embed dbo.Chunks.ChunkText with OpenAI and insert the vectors into dbo.Embeddings.

- Model is EMBEDDING_MODEL at EMBEDDING_DIMENSIONS.
- Only chunks with no row in dbo.Embeddings are embedded, BATCH_SIZE texts per API call.
- EmbeddingId is the ChunkId as text; CreatedAt is the current UTC time.

All rows are inserted in one transaction; any error rolls back with nothing written.

    python src/rag/embeddings.py [--dry-run]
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

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
EMBEDDING_MODEL = "text-embedding-3-small"
EMBEDDING_DIMENSIONS = 1536
BATCH_SIZE = 100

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


def embed(client, texts):
    """Embedding vectors for texts, in the same order."""
    vectors = []
    for start in range(0, len(texts), BATCH_SIZE):
        batch = texts[start:start + BATCH_SIZE]
        response = client.embeddings.create(model=EMBEDDING_MODEL, input=batch, dimensions=EMBEDDING_DIMENSIONS)
        vectors += [item.embedding for item in sorted(response.data, key=lambda item: item.index)]
        print(f"Embedded {len(vectors)}/{len(texts)} chunks")
    return vectors


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true",
                        help="print how many chunks would be embedded; call no API and write nothing")
    args = parser.parse_args(argv)

    load_dotenv(os.path.join(ROOT, ".env"))
    conn_str = os.getenv("DATABASE_CONNECTION_STRING")
    if not conn_str:
        sys.exit("DATABASE_CONNECTION_STRING is not set in .env")
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key and not args.dry_run:
        sys.exit("OPENAI_API_KEY is not set in .env")

    conn = None
    try:
        conn = pyodbc.connect(conn_str, autocommit=False)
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
        created_at = datetime.now(timezone.utc).replace(tzinfo=None)
        rows = [(str(chunk_id), chunk_id, EMBEDDING_MODEL, EMBEDDING_DIMENSIONS, created_at, json.dumps(vector))
                for (chunk_id, _), vector in zip(chunks, vectors)]

        cur.fast_executemany = True
        cur.executemany(INSERT_EMBEDDING, rows)
        conn.commit()
        print(f"Inserted {len(rows)} Embeddings.")
        return 0
    except Exception:
        if conn is not None:
            try:
                conn.rollback()
            except pyodbc.Error:
                pass  # closing the connection without a commit rolls back too
        print("Failed; nothing was written.", file=sys.stderr)
        raise
    finally:
        if conn is not None:
            conn.close()


if __name__ == "__main__":
    sys.exit(main())
