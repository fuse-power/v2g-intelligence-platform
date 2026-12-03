# Database / store package

Connection helpers, document repository, midterm-shaped DDL, and the local
mock SQLite used when Azure SQL is not configured.

## Audience

Engineers wiring ingestion/RAG scripts or running the Streamlit UI offline.

## Canonical vs local

| Asset | Role |
| --- | --- |
| [`docs/schema/`](../../docs/schema/) | **Canonical** live Azure SQL `v2g-knowledge` ERD, overview, SSMS audit |
| [`schema/`](./schema/) | Midterm-shaped DDL scripts (empty / with seed / SQLite) — see its README |
| [`data/v2g.sqlite3`](./data/) | Optional local mock — midterm-shaped; **not** identical to live Azure |
| [`docs/schema/archive/`](../../docs/schema/archive/) | **Legacy / historical** midterm ERD + table docs |

**Azure vs SQLite for the UI:** see [`docs/HANDOVER.md`](../../docs/HANDOVER.md) (explained once).

## Modules

| File | Role |
| --- | --- |
| `connection.py` | Azure SQL via `DATABASE_CONNECTION_STRING`, or local SQL Server with `--local-db` |
| `document_repository.py` | Document / version persistence for ingestion |
| `__init__.py` | Package marker |

Streamlit does **not** import this `connection.py` for page reads — it uses
`src/ui/connection.py` (Azure **or** SQLite).

## Secrets

Do not commit credentials. Use `.env` / Render dashboard / Streamlit secrets.
Template keys: `.streamlit/secrets.toml.example` and [`docs/HANDOVER.md`](../../docs/HANDOVER.md).
