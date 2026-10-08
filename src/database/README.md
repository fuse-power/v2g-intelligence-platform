# Database (Task 1) — Schema v2 + TimelyRAG

Schema v2 normalizes the V2G Intelligence Platform document store for TimelyRAG: jurisdiction, content category, source category, and tags live in lookup/join tables; `documents.current_version` is dropped in favor of deriving the active edition from `document_versions`; chunks stay slim while embeddings move to a separate `(chunk_id, model)` table; and TimelyRAG validity (`retrieved_at`, `valid_from`, `valid_to`) stays authoritative on versions (copied into Qdrant metadata at embed time).

This folder sits under the team layout (`src/classification`, `src/database`, `src/embeddings`, `src/ingestion`, `src/rag`). **Leave the existing `__init__.py` in place** — do not replace it when copying kit files.

| Path | Contents |
| --- | --- |
| `src/database/schema/` | DDL for Azure SQL / SQL Server and SQLite |
| `src/database/docs/erd-v2.png` | Entity-relationship diagram (Schema v2) |
| `src/database/docs/schema-v2-tables-and-columns.md` | Tables, columns, and project relevance |
| `src/database/data/v2g.sqlite3` | Optional local mock database |
