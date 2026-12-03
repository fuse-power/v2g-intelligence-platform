# V2G Document Browser + Ask (Streamlit)

Read-only multipage Streamlit UI over Azure SQL or the local mock SQLite, with
Plotly Dashboard charts and a polished **Ask** page (cited answers with dated
source rows: publisher, URL, validity windows).

`retrieve_or_stub` remains a local fallback seam when live retrieval is unavailable.

## Run (from repository root)

```bash
# once per machine / venv
pip install -r requirements.txt
# or: pip install "streamlit>=1.44,<1.50" "pandas>=2.0,<3" "plotly>=5.18,<6"

# Prefer python -m (avoids PATH issues on Windows when Scripts/ is not on PATH)
# Main entry is Dashboard.py so the sidebar label shows "Dashboard"
python -m streamlit run src/ui/Dashboard.py
```

Default DB path: `src/database/data/v2g.sqlite3`  
Optional override: `DATABASE_PATH=/absolute/path/to.sqlite3`

Theme: repo-root `.streamlit/config.toml` (Streamlit 1.4x) sets colours, fonts,
sidebar, and chart categorical colours. Extra chrome (hero/cites/chat) is in
`theme.py` CSS.

## Layout

| File | Role |
| --- | --- |
| `Dashboard.py` | Entry / **Dashboard**: KPI strip + Plotly charts (Ask-first home) |
| `app.py` | Deprecated shim; run `Dashboard.py` instead |
| `pages/0_Ask.py` | **Ask**: empty invite → chat → answer with inline cites → dated sources |
| `pages/1_Sources.py` | Sources table (search) |
| `pages/2_Documents.py` | Documents: filter / search / **View details** dialog |
| `pages/_Document_detail.py` | Full document text (hidden from sidebar nav) |
| `db.py` | Read-only schema helpers + `list_stub_citations` / `retrieve_or_stub` |
| `theme.py` | Teal/slate chrome + `.v2g-cite` / source-row / excerpt CSS + DB gate |

## Screens

1. **Ask**: brand + title + supporting line; example questions; sidebar jurisdiction / as-of / clear chat; Answer with inline `[n]` → Sources with dates / publisher / URL  
2. **Dashboard**: `# sources`, `# docs`, `# versions`, `# time-sensitive`, jurisdictions; document-type charts  
3. **Sources**: searchable list with jurisdiction + source category  
4. **Documents**: filter by source / jurisdiction / document type / time-sensitive; select → **View details**  
5. **Document detail** (via View details): publisher context, validity dates, scrollable active text  

Empty / loading / missing-DB states covered. No secrets required.
