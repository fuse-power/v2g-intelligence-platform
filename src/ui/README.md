# Streamlit UI (Dashboard + Ask)

Read-only multipage Streamlit UI over Azure SQL or the local mock SQLite, with
Plotly Dashboard charts and an Ask page (cited answers with dated source rows).

`retrieve_or_stub` remains a local fallback when live retrieval is unavailable.

## Audience

Partners and teammates running the Fuse V2G Streamlit shell locally or on Render.

## Run (from repository root)

```bash
# once per machine / venv
pip install -r requirements.txt

# Prefer python -m (avoids PATH issues on Windows when Scripts/ is not on PATH)
# Main entry is Dashboard.py so the sidebar label shows "Dashboard"
python -m streamlit run src/ui/Dashboard.py
```

On Windows against Azure SQL (loads `.env`):

```powershell
.\run-streamlit-azure.ps1
```

Default SQLite path: `src/database/data/v2g.sqlite3`  
Optional override: `DATABASE_PATH=/absolute/path/to.sqlite3`

Theme: repo-root `.streamlit/config.toml` (Streamlit 1.4x). Extra chrome is in
`theme.py`. Secrets example: `.streamlit/secrets.toml.example`.

**Azure vs SQLite:** explained once in [`docs/HANDOVER.md`](../../docs/HANDOVER.md).

## Layout

| File | Role |
| --- | --- |
| `Dashboard.py` | Entry / **Dashboard**: KPI strip + Plotly charts |
| `app.py` | **Legacy / deprecated** shim — run `Dashboard.py` instead |
| `pages/0_Ask.py` | **Ask**: chat, cited answers, match caption, history |
| `pages/1_Sources.py` | Sources table (search, filters, add-source dialog) |
| `pages/2_Documents.py` | Documents table + Admin download-all ZIP |
| `pages/_Document_detail.py` | Full document text (hidden from sidebar nav) |
| `connection.py` | Dual backend switch (Azure SQL when configured, else SQLite) |
| `db.py` | Read-only query helpers |
| `ui_cache.py` | `@st.cache_data` wrappers around `db.py` |
| `theme.py` | Teal/slate chrome + secrets→env bridge + DB gate |
| `classification_labels.py` | Locked category/tag labels for filters |
| `document_export.py` | Admin ZIP from blob paths or safe URLs |
| `ask_format.py` / `ask_logging.py` | Answer cleanup + soft-fail Ask turn logging |
| `assets/` | FUSE logos (`fuse-logo.png` is a **legacy** filename fallback) |

## Screens

1. **Ask** — brand + title; example questions; sidebar filters; cited answer + sources  
2. **Dashboard** — source/doc/version KPIs and document-type charts  
3. **Sources** — searchable publishers with jurisdiction + content labels  
4. **Documents** — filters; View details; Admin download-all  
5. **Document detail** — publisher context, validity dates, active text  

## Related docs

- Partner handover: [`docs/HANDOVER.md`](../../docs/HANDOVER.md)
- Portion file guide: [`docs/frank-portion-file-guide.md`](../../docs/frank-portion-file-guide.md)
- Render deploy: [`docs/render.md`](../../docs/render.md)
- Live schema: [`docs/schema/`](../../docs/schema/)
