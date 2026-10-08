# Schema DDL — which file to run

| File | Engine | Use when |
| --- | --- | --- |
| `ddl-v2-timelyrag.sqlserver.sql` | Azure SQL / SQL Server | **Primary for the team.** Open in SSMS or Azure Data Studio and execute against an empty (or compatible) database. Creates Schema v2 tables only (no seed rows). Idempotent create patterns — safe to re-run; does not DROP existing tables. |
| `ddl-v2-timelyrag-with-data.sqlserver.sql` | Azure SQL / SQL Server | Same Schema v2 DDL **plus** seed/demo data. Use for a demo or local Azure SQL sandbox when you want tables already populated. Prefer the empty DDL above for a clean team create. |
| `ddl-v2-timelyrag.sqlite.sql` | SQLite | Local / offline work (DB Browser for SQLite, scripts). Creates Schema v2 tables only. Companion mock DB (optional): `../data/v2g.sqlite3`. |

**Docs:** `../docs/erd-v2.png` (ERD) · `../docs/schema-v2-tables-and-columns.md` (tables / columns / project relevance)

**Do not commit secrets** in this folder. Connection strings and Azure credentials stay in local env / Key Vault, not in DDL.
