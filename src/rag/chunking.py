"""Split dbo.DocumentVersions.RawText into chunks and insert them into dbo.Chunks.

- Chunks come from LlamaIndex's SentenceSplitter (CHUNK_SIZE tokens, CHUNK_OVERLAP tokens of overlap).
- ChunkIndex starts at 0 for each document version; empty chunks are skipped and not numbered.
- TokenEstimate is the chunk's token count from the tokenizer the splitter uses.
- ContentHash is the SHA-256 hex digest of ChunkText encoded as UTF-8.
- Document versions that already have rows in dbo.Chunks (same DocumentId and DocVersion) are skipped;
  new versions of already-chunked documents are chunked.

All chunks are inserted in one batch and one transaction; any error rolls back with nothing written.

    python -m src.rag.chunking [--local-db] [--dry-run]
"""

import argparse
import hashlib
import os
import re
import sys

import pyodbc
from dotenv import load_dotenv
from llama_index.core.node_parser import SentenceSplitter
from llama_index.core.utils import get_tokenizer

from ..database.connection import add_local_db_argument, get_database_connection

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
CHUNK_SIZE = 500
CHUNK_OVERLAP = 100

load_dotenv(os.path.join(ROOT, ".env"))
DB_SCHEMA = os.getenv("DB_SCHEMA") or "dbo"
if not re.fullmatch(r"[A-Za-z_]+", DB_SCHEMA):
    sys.exit("DB_SCHEMA in .env may only contain letters and underscores")

# RawText is only read for document versions without chunks.
SELECT_VERSIONS = f"""
    SELECT v.DocumentId, v.Version,
           CASE WHEN c.DocumentId IS NULL THEN v.RawText END AS RawText,
           CASE WHEN c.DocumentId IS NULL THEN 0 ELSE 1 END AS HasChunks
    FROM {DB_SCHEMA}.DocumentVersions v
    LEFT JOIN (SELECT DISTINCT DocumentId, DocVersion FROM {DB_SCHEMA}.Chunks) c
           ON c.DocumentId = v.DocumentId AND c.DocVersion = v.Version"""
INSERT_CHUNK = f"""
    INSERT INTO {DB_SCHEMA}.Chunks (DocumentId, DocVersion, ChunkIndex, ChunkText, TokenEstimate, ContentHash)
    VALUES (?, ?, ?, ?, ?, ?)"""


def make_chunks(splitter, tokenizer, document_id, version, raw_text):
    """Rows for dbo.Chunks from one document version, in INSERT_CHUNK column order."""
    rows = []
    for text in splitter.split_text(raw_text or ""):
        if not text.strip():
            continue
        rows.append((document_id, version, len(rows), text, len(tokenizer(text)),
                     hashlib.sha256(text.encode("utf-8")).hexdigest()))
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="chunk and print the counts; write nothing")
    add_local_db_argument(parser)
    args = parser.parse_args(argv)

    load_dotenv(os.path.join(ROOT, ".env"))
    if not args.local_db and not os.getenv("DATABASE_CONNECTION_STRING"):
        sys.exit("DATABASE_CONNECTION_STRING is not set in .env; use --local-db for the local SQL Server.")

    tokenizer = get_tokenizer()
    splitter = SentenceSplitter(chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP, tokenizer=tokenizer)

    conn = None
    try:
        conn = get_database_connection(local=args.local_db)
        cur = conn.cursor()
        cur.execute(SELECT_VERSIONS)
        versions = cur.fetchall()

        rows, chunked, skipped, empty = [], 0, 0, 0
        for document_id, version, raw_text, has_chunks in versions:
            if has_chunks:
                skipped += 1
                continue
            doc_rows = make_chunks(splitter, tokenizer, document_id, version, raw_text)
            if doc_rows:
                chunked += 1
            else:
                empty += 1
            rows += doc_rows

        summary = (f"{len(rows)} Chunks from {chunked} document versions; skipped {skipped} that already have "
                   f"chunks and {empty} with no text.")
        if args.dry_run:
            conn.rollback()
            print(f"Dry run, nothing written. Would insert {summary}")
            return 0

        if rows:
            cur.fast_executemany = True
            cur.executemany(INSERT_CHUNK, rows)
        conn.commit()
        print(f"Inserted {summary}")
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
