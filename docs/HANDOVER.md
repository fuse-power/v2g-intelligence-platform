# Store + UI handover (Frank portion)

Partner-facing notes for the Streamlit UI, store DDL/mock, schema docs, and
Render deploy path owned in this portion.

**Portion inventory:** [`frank-portion-file-guide.md`](./frank-portion-file-guide.md)
(47 files). Prefer that list when reviewing what belongs here vs other lanes.

## Azure SQL vs local SQLite (once)

The Streamlit UI (`src/ui/connection.py`) picks **one** backend:

1. **Azure SQL** when any of these are true:
   - `V2G_DB_BACKEND` is `azure`, `mssql`, or `sqlserver`, or
   - `AZURE_SQL_CONNECTION_STRING` or `DATABASE_CONNECTION_STRING` is set, or
   - both `AZURE_SQL_SERVER` and `AZURE_SQL_DATABASE` are set.
2. **Otherwise SQLite** at `DATABASE_PATH`, or the default
   `src/database/data/v2g.sqlite3`.

Live Azure (`v2g-knowledge`, PascalCase, endpoint-centric) is the production
corpus. The committed SQLite mock is **midterm-shaped** (snake_case) and is
**not** identical to live Azure — see [`schema/overview.md`](./schema/overview.md).

Ingestion / RAG scripts use `src/database/connection.py` (Azure or local SQL
Server with `--local-db`). They do **not** open the Streamlit SQLite mock.

## Secrets check

| Check | Status |
| --- | --- |
| Real credentials in git? | Do **not** commit `.env`, `.streamlit/secrets.toml`, or connection strings. Templates only: `.streamlit/secrets.toml.example`. |
| Example secrets committed? | Placeholders only (`sk-...`, `YOUR_SERVER`, …). |
| Render secrets | `render.yaml` uses `sync: false` for secret keys — values live in the Render dashboard. |
| DDL / schema docs | No passwords; connection notes point at env / Key Vault. |
| UI error paths | Soft-fail paths must not echo connection strings (see `document_export.py`). |

**TODO: confirm** whether any teammate machine still has a committed private
`secrets.toml` outside this checkout (not present on `dev` tip used for this
handover).

## Run / deploy environment table

| Variable | Local SQLite UI | Local Azure UI | Streamlit Cloud | Render Docker |
| --- | --- | --- | --- | --- |
| Entry command | `python -m streamlit run src/ui/Dashboard.py` | `.\run-streamlit-azure.ps1` (loads `.env`) | App entry `src/ui/Dashboard.py` | `Dockerfile` CMD → `streamlit run src/ui/Dashboard.py` on `$PORT` |
| `V2G_DB_BACKEND` | unset | `azure` (script sets it) | usually `azure` | `azure` (`render.yaml`) |
| `DATABASE_CONNECTION_STRING` | unset | required in `.env` | secret | secret (`sync: false`) |
| `AZURE_SQL_CONNECTION_STRING` | — | optional alt to `DATABASE_CONNECTION_STRING` | optional | optional |
| `AZURE_SQL_SERVER` + `AZURE_SQL_DATABASE` (+ user/password) | — | optional alt | optional | optional |
| `DATABASE_PATH` | optional override of default mock path | ignored when Azure selected | usually unset | usually unset |
| `OPENAI_API_KEY` | needed for live Ask answers | needed | secret | secret |
| `AZURE_STORAGE_CONNECTION_STRING` | optional (Documents Admin ZIP) | optional | optional secret | secret (`sync: false`) |
| `AZURE_BLOB_CONTAINER_NAME` | default `manual-documents` | same | same | default `manual-documents` in `render.yaml` |
| ODBC Driver 18 | not needed for SQLite | required on Windows host | often **missing** on Community Cloud | installed in `Dockerfile` |
| Python | host / venv | host / venv | Cloud runtime | **3.12** (Docker) |
| Dev container | `.devcontainer` image is **Python 3.11** | — | — | — |

Also recognised by UI code (optional):

- `V2G_CURRENT_DOC_VIEW` — default `dbo.VDocumentCurrent`
- `V2G_ASK_LOG_AZURE` — set `0`/`false`/`no` to skip Azure AskInteraction writes
- `V2G_ASK_HISTORY_TURNS` — Ask prior-turn window (default 10)
- `DEMO_MODE` — Dashboard demo behaviour when set truthy
- `AZURE_STORAGE_CONN_STRING` / `AZURE_BLOB_CONNECTION_STRING` — alternate blob env names in `document_export.py`
- Store scripts: `LOCAL_SQL_SERVER`, `LOCAL_SQL_DATABASE`, `LOCAL_SQL_ODBC_DRIVER` (default Driver **17**)

## How to run

```bash
pip install -r requirements.txt
python -m streamlit run src/ui/Dashboard.py
```

Windows + Azure:

```powershell
.\run-streamlit-azure.ps1
```

Render: [`docs/render.md`](./render.md). Schema: [`docs/schema/`](./schema/).
UI details: [`src/ui/README.md`](../src/ui/README.md).

## Legacy flags (this portion)

| Item | Flag |
| --- | --- |
| `src/ui/app.py` | **Deprecated** entry; use `Dashboard.py` |
| `src/ui/assets/fuse-logo.png` | **Legacy** filename kept as logo fallback |
| `docs/schema/archive/*` | **Historical** midterm Schema v3 — not live Azure |
| Midterm DDL under `src/database/schema/` | Useful for empty/demo create; **not** a dump of live Azure |
| `src/database/data/v2g.sqlite3` | Offline mock; shape ≠ live Azure |
| Older `ddl-v2-*` (if seen on old branches) | **Retired** |

## Decision flags (no silent renames)

Internal Streamlit widget keys / aliases still use `_isaac_*` / `ask_isaac_*`
prefixes for locked classification filters. Renaming would touch session-state
keys and is **out of scope** unless Frank/partners choose a rename pass.

## Related

- Portion file guide: [`frank-portion-file-guide.md`](./frank-portion-file-guide.md)
- Streamlit Cloud notes: [`streamlit-cloud.md`](./streamlit-cloud.md)
- Render: [`render.md`](./render.md)
