# V2G Document Browser (Task 5 Streamlit)

Read-only multipage Streamlit UI over Schema v2 mock SQLite (`sources`,
`documents`, `v_document_current`, tags) with Plotly KPI charts.

RAG connect is out of scope until Task 4.

## Run (from repository root)

```bash
# once per machine / venv
pip install -r requirements.txt
# or: pip install "streamlit>=1.28,<1.40" "pandas>=2.0,<3" "plotly>=5.18,<6"

# Prefer python -m (avoids PATH issues on Windows when Scripts/ is not on PATH)
python -m streamlit run src/ui/app.py
```

Default DB path: `src/database/data/v2g.sqlite3`  
Optional override: `DATABASE_PATH=/absolute/path/to.sqlite3`

## Layout

| File | Role |
| --- | --- |
| `app.py` | Entry / **Overview** — KPI strip + Plotly charts |
| `pages/1_Sources.py` | Sources table (search) |
| `pages/2_Documents.py` | Documents — filter / search / select → detail |
| `pages/3_Document_detail.py` | Metadata, TimelyRAG dates, tags, scrollable `raw_text` |
| `db.py` | Read-only `sqlite3` helpers (KPI + chart queries) |
| `theme.py` | Shared teal/slate chrome + DB missing gate |

## Screens

1. **Overview** — `# sources`, `# docs`, `# versions`, `# time-sensitive`, jurisdictions; charts for jurisdiction, content category, time-sensitive split  
2. **Sources** — searchable list with jurisdiction + source category  
3. **Documents** — filter by source / jurisdiction / category / time-sensitive; select row → detail  
4. **Document detail** — title, external URL, publisher, TimelyRAG dates, tags, scrollable active text  

Missing DB → clear error with path hint. Loading spinners on queries. No secrets required.
