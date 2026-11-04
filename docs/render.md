# Deploy Streamlit on Render

Local runs are unchanged (`python -m streamlit run src/ui/Dashboard.py` or `.\run-streamlit-azure.ps1`).

## Blueprint

Repo root `render.yaml` defines Web Service **v2g-streamlit**:

| Setting | Value |
| --- | --- |
| Build | `pip install -r requirements.txt` |
| Start | `streamlit run src/ui/Dashboard.py --server.port $PORT --server.address 0.0.0.0 --server.headless true` |
| Secrets | `OPENAI_API_KEY`, `DATABASE_CONNECTION_STRING` (set in dashboard; not committed) |
| Optional | `V2G_DB_BACKEND=azure` |

## Dashboard steps (manual)

1. [Render](https://dashboard.render.com) → **New** → **Web Service**.
2. Connect the `fuse-power/v2g-intelligence-platform` GitHub repo.
3. Branch: `frank/demo-rag` (or whatever branch Amin configured for auto-deploy).
4. Runtime: **Python**.
5. Build command: `pip install -r requirements.txt`
6. Start command: `streamlit run src/ui/Dashboard.py --server.port $PORT --server.address 0.0.0.0 --server.headless true`
7. Add environment variables: `OPENAI_API_KEY`, `DATABASE_CONNECTION_STRING` (paste Azure ODBC string), optional `V2G_DB_BACKEND=azure`.
8. Create Web Service → wait for deploy → open the `.onrender.com` URL.

Or use **Blueprint**: New → Blueprint → select repo with `render.yaml`, then fill secret env vars when prompted.

## ODBC Driver 18 (Azure SQL)

Ask/RAG and the Dashboard Azure path use **pyodbc** + **Microsoft ODBC Driver 18**. Render’s stock Python image often **does not** include that driver, so you may see connection errors even when `DATABASE_CONNECTION_STRING` is set.

**If that happens:** add a `Dockerfile` that installs `msodbcsql18` (and unixODBC), point the Render service at Docker instead of native Python, and keep the same Streamlit start command as `CMD`. Do not change local Windows setup for this — only the Render image needs the Linux driver packages.

Until a Dockerfile exists, verify Ask against Azure from Frank’s machine (`.\run-streamlit-azure.ps1`) while Render is being wired.
