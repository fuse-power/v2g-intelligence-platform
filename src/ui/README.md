# V2G Document Browser (Task 5 Streamlit)

Read-only Streamlit UI over Schema v2 mock SQLite (`sources`, `documents`,
`v_document_current`, tags). RAG connect is out of scope until Task 4.

## Run (from repository root)

```bash
# once per machine / venv
pip install -r requirements.txt   # or: pip install "streamlit>=1.28,<1.40" "pandas>=2.0,<3"

streamlit run src/ui/app.py
```

Default DB path: `src/database/data/v2g.sqlite3`  
Optional override: `DATABASE_PATH=/absolute/path/to.sqlite3`

## Layout

| File | Role |
| --- | --- |
| `app.py` | Streamlit entry — Sources, Documents, Document detail |
| `db.py` | Read-only `sqlite3` helpers (stdlib; pandas optional for display) |

## Screens

1. **Sources** — list with jurisdiction + source category names  
2. **Documents** — filter by source / jurisdiction / content category  
3. **Document detail** — title, URL, publisher, active version text, TimelyRAG dates, tags  

Missing DB → clear error with path hint. No secrets required.
