# Local mock database

**File:** [`v2g.sqlite3`](./v2g.sqlite3)

Offline SQLite copy of the **midterm-shaped** TimelyRAG schema with seed data
for demos and local development. Open it in
[DB Browser for SQLite](https://sqlitebrowser.org/), or point the Streamlit UI
here when Azure SQL is unavailable.

## Audience

Local UI / offline demos. Prefer live Azure docs under
[`docs/schema/`](../../../docs/schema/) for production TimelyRAG.

## What it contains

| Object | Role |
| --- | --- |
| Lookup tables | `jurisdictions`, `source_categories`, `tags` |
| Publishers & ingest | `sources`, `source_endpoints`, `source_suggested_tags` |
| Documents & time | `documents`, `document_versions`, `document_version_tags`, `document_change_events` |
| Retrieval stubs | `chunks`, `embeddings` (empty until the RAG lane populates them) |
| View | `v_document_current`: document joined to its active edition |

Seed scale in this file (verified against the committed SQLite): **20** sources,
**29** endpoints, **18** documents, **19** versions. Chunk and embedding rows
are empty (0).

## How to use it

1. Open `v2g.sqlite3` in DB Browser for SQLite to inspect tables and run SQL.
2. For Streamlit, leave Azure unset so `src/ui/connection.py` uses this file
   (default path), or set `DATABASE_PATH` to an absolute path.
3. To rebuild empty structure, apply `../schema/ddl-v3-timelyrag.sqlite.sql`.

No Azure credentials are required for this file.

## Relation to Azure SQL

Use this file for local work. The shared cloud database is Azure SQL
**`v2g-knowledge`** (see [`docs/schema/overview.md`](../../../docs/schema/overview.md)).
**Mock ≠ live Azure** (snake_case midterm shape vs PascalCase endpoint-centric live).

Full dual-backend rules: [`docs/HANDOVER.md`](../../../docs/HANDOVER.md).

## Companion docs

- [Tables and columns (historical midterm)](../../../docs/schema/archive/schema-v3-tables-and-columns.md)
- [Design rationale (historical midterm)](../../../docs/schema/archive/schema-v3-rationale.md)
