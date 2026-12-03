# Deploy Streamlit on Render

Local runs are unchanged (`python -m streamlit run src/ui/Dashboard.py` or `.\run-streamlit-azure.ps1`).

## Why Docker

Dashboard/Ask need **pyodbc** + **Microsoft ODBC Driver 18**. Render’s native Python image installs the Python package but **not** the system driver — you get a blank Dashboard (0 docs) and no SQL noise in build logs. The repo `Dockerfile` installs unixODBC + `msodbcsql18` on **Python 3.12** (slim bookworm).

## Blueprint (`render.yaml`)

| Setting | Value |
| --- | --- |
| Runtime | **Docker** (`runtime: docker`) |
| Dockerfile | `./Dockerfile` |
| Start (CMD) | `streamlit run src/ui/Dashboard.py --server.port $PORT --server.address 0.0.0.0 --server.headless true` |
| Secrets | `OPENAI_API_KEY`, `DATABASE_CONNECTION_STRING`, `AZURE_STORAGE_CONNECTION_STRING` (`sync: false`) |
| Optional | `V2G_DB_BACKEND=azure`, `AZURE_BLOB_CONTAINER_NAME=manual-documents` |

Non-Docker local/tooling: `.python-version` pins **3.12.x**.

## Switch an existing Python Web Service → Docker

If `v2g-streamlit` was created as a **native Python** service:

1. Open [Render Dashboard](https://dashboard.render.com) → service **v2g-streamlit**.
2. Confirm branch is **`dev`** (or the team's current deploy branch) under **Settings → Build & Deploy → Branch**.
3. **Settings → Build & Deploy**:
   - Change **Runtime** / environment to **Docker** (wording may be “Docker” vs “Python”).
   - **Dockerfile Path:** `Dockerfile` (or `./Dockerfile`).
   - **Docker Build Context Directory:** `.` (repo root).
   - Clear or ignore old **Build Command** / **Start Command** fields (Docker uses the image `CMD`).
4. **Environment** still has `OPENAI_API_KEY` and `DATABASE_CONNECTION_STRING` (and optional `V2G_DB_BACKEND=azure`). Re-paste if needed. For **Documents → Admin → Download all documents**, also set **`AZURE_STORAGE_CONNECTION_STRING`** (Azure Blob for `v2g-knowledge` paths under `manual-documents/…`). Optionally set `AZURE_BLOB_CONTAINER_NAME=manual-documents`. Without the connection string, the ZIP still includes rows whose `CanonicalUrl` is a direct file link (for example `.pdf`); HTML pages are skipped quietly.
5. **Manual Deploy** → **Deploy latest commit** (after this Dockerfile is on the branch).
6. Watch the deploy log for ODBC install lines (`msodbcsql18`) and a successful Streamlit boot.
7. Open the `.onrender.com` URL → Dashboard should show non-zero document counts when Azure is reachable.

Alternatively: **New** → **Blueprint** → select the repo with updated `render.yaml`, then map secrets when prompted (may create a second service — prefer converting the existing one to avoid duplicate URLs).

## Azure SQL firewall

Render’s outbound IPs are **not** your home IP. In Azure Portal → your SQL server → **Networking**:

- Allow Azure services **or**
- Add Render outbound IPs / a wide enough allowlist for the service region.

Without this, the Docker image can load the driver and still show 0 docs (connection timeouts).

## Verify

- Deploy logs mention installing `msodbcsql18` / ODBC.
- Dashboard KPIs > 0.
- Ask returns cited answers (needs `OPENAI_API_KEY` + SQL).
