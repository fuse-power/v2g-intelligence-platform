# Schema DDL - which file to run

| File | Engine | Use when |
| --- | --- | --- |
| `ddl-v3-timelyrag.sqlserver.sql` | Azure SQL / SQL Server | **Primary for the team.** Open in SSMS or Azure Data Studio and execute against an empty (or compatible) database. Creates schema tables only (no seed rows). Idempotent create patterns: safe to re-run; does not DROP existing tables. |
| `ddl-v3-timelyrag-with-data.sqlserver.sql` | Azure SQL / SQL Server | Same schema DDL **plus** seed/demo data (endpoints + documents linked). Use for a demo or local Azure SQL sandbox. Prefer the empty DDL above for a clean team create. |
| `ddl-v3-timelyrag.sqlite.sql` | SQLite | Local / offline work (DB Browser for SQLite, scripts). Creates schema tables only. Companion mock DB (optional): `../data/v2g.sqlite3`. |

**Docs:** [`erd-schema-midterm.png`](../../../docs/schema/archive/erd-schema-midterm.png) (ERD) · [`schema-v3-tables-and-columns.md`](../../../docs/schema/archive/schema-v3-tables-and-columns.md) (tables / columns / INT IDs / endpoints / no content_categories)

**Do not commit secrets** in this folder. Connection strings and Azure credentials stay in local env / Key Vault, not in DDL.

**Note:** Older Schema v2 DDL files (`ddl-v2-*`) are retired. If an older branch still has them, replace with the v3 files above and rebuild any local SQLite from `data/v2g.sqlite3` or the SQLite DDL.
