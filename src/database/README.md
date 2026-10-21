# Database (Task 1) — Schema v3 + TimelyRAG

Schema v3 keeps TimelyRAG validity on append-only `document_versions`, and applies the supervisor redesign:

- **INT** primary/foreign keys, with human codes (`source_code`, `doc_code`, …) as UNIQUE alternate keys
- **`source_endpoints`** — one source, many ingest URLs (`feed` / `crawl` / `manual_upload`)
- **No `content_categories`** — site-type via `source_categories`; page kind via `documents.document_type`
- Documents always trace to an endpoint; optional `blob_storage_path` for Azure Blob

This folder sits under the team layout (`src/classification`, `src/database`, `src/embeddings`, `src/ingestion`, `src/rag`). **Leave the existing `__init__.py` in place** — do not replace it when copying kit files.

| Path | Contents |
| --- | --- |
| `src/database/schema/` | DDL for Azure SQL / SQL Server and SQLite |
| `src/database/docs/erd-schema-landscape.png` | Entity-relationship diagram (Schema v3) |
| `src/database/docs/schema-v3-tables-and-columns.md` | Tables, columns, EndpointID rationale, no content_categories |
| `src/database/data/v2g.sqlite3` | Optional local mock database (Schema v3) |
