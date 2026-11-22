# Deploy on Streamlit Community Cloud

Prefer this path over Render for the Fuse demo UI. Local runs stay the same.

## Confirmed repo settings

| Item | Value |
| --- | --- |
| Entrypoint | `src/ui/Dashboard.py` |
| Requirements | repo-root `requirements.txt` (includes `streamlit`, `openai`, `pyodbc`, …) |
| Theme | `.streamlit/config.toml` |
| Secrets example | `.streamlit/secrets.toml.example` |
| Secret names | `OPENAI_API_KEY`, `DATABASE_CONNECTION_STRING` (optional `V2G_DB_BACKEND=azure`) |
| `packages.toml` | **Not required** — Cloud installs from `requirements.txt` |

`theme.bootstrap` copies flat `st.secrets` keys into `os.environ` so existing `os.getenv` / `.env` code paths work on Cloud.

## ODBC / Azure caveat

Streamlit Community Cloud’s Linux hosts typically **do not** ship **Microsoft ODBC Driver 18**. `pyodbc` may install from `requirements.txt`, but Azure SQL connections can still fail → Dashboard **0 docs**, Ask retrieval errors.

Mitigations:

1. Confirm Cloud machine has the driver (often it does not — then Azure SQL will not work on Cloud).
2. Use a host that provides ODBC 18 (local Windows, or Render **Docker** with the repo `Dockerfile`).
3. If Cloud-only is mandatory and ODBC is missing, you need another data path (API/proxy) — out of scope here.

Also allow Streamlit Cloud outbound IPs (or “allow Azure services”) on the Azure SQL firewall.

## Frank — click steps (share.streamlit.io)

1. Open [share.streamlit.io](https://share.streamlit.io) and sign in with GitHub.
2. **Create app** / **New app**.
3. Repository: `fuse-power/v2g-intelligence-platform`.
4. Branch: `frank/demo-rag` (or the branch you want live).
5. Main file path: `src/ui/Dashboard.py`.
6. **Advanced settings → Secrets** — paste (TOML):

```toml
OPENAI_API_KEY = "sk-..."
DATABASE_CONNECTION_STRING = "Driver={ODBC Driver 18 for SQL Server};Server=tcp:...;..."
V2G_DB_BACKEND = "azure"
```

7. Deploy → wait for build → open the `*.streamlit.app` URL.
8. If KPIs stay at 0: check app logs for `pyodbc` / driver errors; Azure SQL likely needs ODBC 18 (see caveat above) plus firewall rules.
