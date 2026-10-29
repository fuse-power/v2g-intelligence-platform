# V2G Document Browser + Ask (Task 5 Streamlit)

Read-only multipage Streamlit UI over the schema mock SQLite with Plotly
Dashboard charts and a polished **Ask** page (stub answer with inline `[n]`
citations + real schema source rows and excerpts: publisher, URL, dates).

RAG connect is out of scope until Task 4 (`retrieve_or_stub` is the seam).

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
| `pages/2_Documents.py` | Documents: filter / search / select → detail |
| `pages/3_Document_detail.py` | Metadata, TimelyRAG dates, tags, scrollable `raw_text` |
| `db.py` | Read-only schema helpers + `list_stub_citations` / `retrieve_or_stub` |
| `theme.py` | Teal/slate chrome + `.v2g-cite` / source-row / excerpt CSS + DB gate |

## Screens

1. **Ask**: brand + title + supporting line; 3 example questions; sidebar jurisdiction / as-of / clear chat; `st.status` → Answer (`.v2g-answer` + inline `[n]`) → Sources hairline rows with schema dates / publisher / URL / `doc_code`, optional excerpt, Open in Documents  
2. **Dashboard**: `# sources`, `# docs`, `# versions`, `# time-sensitive`, jurisdictions; document-type charts (no content_categories)  
3. **Sources**: searchable list with jurisdiction + source category  
4. **Documents**: filter by source / jurisdiction / document type / time-sensitive; select → detail  
5. **Document detail**: TimelyRAG dates, tags, scrollable active text  

Empty / loading / missing-DB states covered. No secrets required.
