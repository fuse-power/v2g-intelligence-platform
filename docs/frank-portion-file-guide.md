# Frank Store+UI portion — file guide

**Repo tip:** `origin/dev` (47 files in this portion)  
**Lane:** Store + UI (Streamlit, schema/store, Render deploy)  
**Handover:** [`HANDOVER.md`](./HANDOVER.md)

One plain line per file. Same list as the portion inventory.

## src/ui (20)

- `src/ui/app.py` — **Legacy / deprecated** Streamlit entry that re-exports Dashboard so old run commands still work.
- `src/ui/ask_format.py` — Cleans Ask answers (dedupe, citation renumber, list-intent link helpers).
- `src/ui/ask_logging.py` — Soft-fail logger that saves Ask Q&A turns for later evaluation.
- `src/ui/assets/fuse_logo_alpha.png` — Transparent FUSE logo asset used in the UI chrome.
- `src/ui/assets/fuse_logo_icon.png` — Small FUSE icon asset for favicon/sidebar-style marks.
- `src/ui/assets/fuse_logo.png` — Standard FUSE logo image for the Streamlit UI.
- `src/ui/assets/fuse-logo.png` — **Legacy** FUSE logo filename kept as a fallback.
- `src/ui/classification_labels.py` — Loads locked category/tag labels for Streamlit filters.
- `src/ui/connection.py` — Dual DB backend switch (Azure SQL when configured, else local SQLite).
- `src/ui/Dashboard.py` — Main Streamlit entry: KPI dashboard charts and multipage shell.
- `src/ui/db.py` — Read-only query helpers the UI pages call for docs, KPIs, and filters.
- `src/ui/document_export.py` — Builds the Admin “download all” ZIP from blob paths or URLs.
- `src/ui/jurisdiction_labels.py` — Maps jurisdiction ids to short display names for charts/filters.
- `src/ui/pages/_Document_detail.py` — Document detail page for one selected document’s metadata.
- `src/ui/pages/0_Ask.py` — Ask chat page: questions, cited answers, match caption, history.
- `src/ui/pages/1_Sources.py` — Sources page: publishers, endpoints, add-source dialog/filters.
- `src/ui/pages/2_Documents.py` — Documents table page with filters and Admin download tools.
- `src/ui/README.md` — How to run the Streamlit UI locally against Azure or the mock DB.
- `src/ui/theme.py` — Shared Fuse teal/slate theme, CSS, watermark, and Ask page chrome.
- `src/ui/ui_cache.py` — Thin `@st.cache_data` wrappers around `db.py` reads for faster pages.

## src/database (10)

- `src/database/__init__.py` — Package marker for the database/store Python modules.
- `src/database/connection.py` — Azure SQL connection helpers used by the store/repository layer.
- `src/database/data/README.md` — Explains the local mock SQLite file and what seed tables it holds.
- `src/database/data/v2g.sqlite3` — Offline mock TimelyRAG database with seed data for local demos.
- `src/database/document_repository.py` — Document read/write repository over the store connection.
- `src/database/README.md` — Overview of the store package, DDL location, and mock DB usage.
- `src/database/schema/ddl-v3-timelyrag-with-data.sqlserver.sql` — SQL Server DDL plus live mock seed data for SSMS.
- `src/database/schema/ddl-v3-timelyrag.sqlite.sql` — SQLite TimelyRAG schema DDL (INT keys, source_endpoints).
- `src/database/schema/ddl-v3-timelyrag.sqlserver.sql` — Azure SQL / SQL Server mirror of the TimelyRAG DDL.
- `src/database/schema/README.md` — Index for the DDL scripts and how they relate to each other.

## docs/schema (11)

- `docs/schema/archive/erd-schema-midterm.mmd` — **Legacy** historical midterm Mermaid ERD (not the live canonical diagram).
- `docs/schema/archive/erd-schema-midterm.png` — **Legacy** historical midterm ERD image for reference.
- `docs/schema/archive/README.md` — Explains the archive folder is historical, not live Azure.
- `docs/schema/archive/schema-v3-rationale.md` — Midterm “why each table/column exists” design notes.
- `docs/schema/archive/schema-v3-tables-and-columns.md` — Midterm human-readable tables/columns guide.
- `docs/schema/overview.md` — Current human-readable overview of the live endpoint-centric store.
- `docs/schema/README.md` — Entry point for schema docs; points to live ERD vs midterm archive.
- `docs/schema/ssms-erd-audit.md` — Audit of live Azure SQL vs the TimelyRAG ERD (drift checklist).
- `docs/schema/timelyrag-erd-live.md` — Guide for the live Mermaid ERD and export steps.
- `docs/schema/timelyrag-erd-live.mmd` — Canonical live Azure TimelyRAG Mermaid ERD source.
- `docs/schema/timelyrag-erd-live.pdf` — PDF export of the live ERD for slides/handouts.

## .streamlit (2)

- `.streamlit/config.toml` — Streamlit theme (Inter, teal, sidebar, chart colours).
- `.streamlit/secrets.toml.example` — Example secrets keys for local/Cloud/Render (never commit real secrets).

## .devcontainer (1)

- `.devcontainer/devcontainer.json` — Codespaces/devcontainer setup that boots Streamlit on Dashboard.

## Repo root / Render (3)

- `Dockerfile` — Render Docker image: Python 3.12 + ODBC Driver 18 for Azure SQL Streamlit.
- `render.yaml` — Render blueprint for the Docker web service and secret env vars.
- `docs/render.md` — How/why to deploy Streamlit on Render with Docker + ODBC.

## Handover docs added with this polish (outside the original 47)

- `docs/HANDOVER.md` — Secrets check, run/deploy env table, Azure vs SQLite, legacy flags.
- `docs/frank-portion-file-guide.md` — This file (repo copy of the portion inventory).
