# Schema DDL — which file to run

Midterm-shaped TimelyRAG DDL. For **what live Azure has today**, prefer
[`docs/schema/`](../../../docs/schema/).

## Audience

Engineers creating an empty/demo database in SSMS, Azure Data Studio, or SQLite.

## Files

| File | Engine | Use when |
| --- | --- | --- |
| `ddl-v3-timelyrag.sqlserver.sql` | Azure SQL / SQL Server | **Primary for a clean create.** Schema tables only (no seed rows). Idempotent create patterns: safe to re-run; does not DROP existing tables. |
| `ddl-v3-timelyrag-with-data.sqlserver.sql` | Azure SQL / SQL Server | Same schema DDL **plus** seed/demo data. Use for a demo sandbox. Prefer the empty DDL above for a clean team create. |
| `ddl-v3-timelyrag.sqlite.sql` | SQLite | Local / offline structure. Companion mock DB (optional): `../data/v2g.sqlite3`. |

## Related docs

| Doc | Role |
| --- | --- |
| [`docs/schema/`](../../../docs/schema/) | Canonical live Azure ERD + overview |
| [`docs/schema/archive/`](../../../docs/schema/archive/) | **Legacy / historical** midterm ERD + table guides |

**Do not commit secrets** in this folder. Connection strings stay in local env /
Key Vault / Render dashboard, not in DDL.

**Note:** Older Schema v2 DDL files (`ddl-v2-*`) are **retired / legacy**. If an
older branch still has them, replace with the files above and rebuild any local
SQLite from `data/v2g.sqlite3` or the SQLite DDL.
