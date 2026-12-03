# Local mock database

**File:** [`v2g.sqlite3`](./v2g.sqlite3)

Offline SQLite copy of the TimelyRAG schema with seed data for demos and local development. Open it in [DB Browser for SQLite](https://sqlitebrowser.org/), or point the Streamlit UI here when Azure SQL is unavailable.

## What it contains

| Object | Role |
| --- | --- |
| Lookup tables | `jurisdictions`, `source_categories`, `tags` |
| Publishers & ingest | `sources`, `source_endpoints`, `source_suggested_tags` |
| Documents & time | `documents`, `document_versions`, `document_version_tags`, `document_change_events` |
| Retrieval stubs | `chunks`, `embeddings` (filled later by the RAG lane) |
| View | `v_document_current`: document joined to its active edition |

Typical seed scale in this file: about **20** sources, **29** endpoints, **18** documents, and **19** versions (including supersede examples). Chunk and embedding rows stay empty until the retrieval lane populates them.

## How to use it

1. Open `v2g.sqlite3` in DB Browser for SQLite to inspect tables and run SQL.
2. For Streamlit, set the app database path to this file (default path is set in `src/ui/connection.py`).
3. To rebuild empty structure, apply `../schema/ddl-v3-timelyrag.sqlite.sql`.

No Azure credentials are required for this file.

## Relation to Azure SQL

Use this file for local work. The shared cloud database (for example `v2g-knowledge-v3`) is the team runtime target. Keep the logical model the same; prefer SQLite when cloud free-tier limits or firewall rules block access.

## Companion docs

- [Sources, Editions, Citations](../../../docs/schema/archive/schema-v3-tables-and-columns.md): tables and columns
- [Why Each Piece of the Store Exists](../../../docs/schema/archive/schema-v3-rationale.md): design reasons
