# V2G Intelligence Platform

This repository contains the work for a student capstone project sponsored by Fuse Power Management.

## Project goal

Build a source-grounded intelligence platform that monitors vehicle-to-grid (V2G) developments and helps users find reliable information about:

* V2G programs and pilots
* Funding and procurement opportunities
* Utility rates and regulations
* Technical standards
* Research and market developments

## Starting resources

* `V2G_Starter_Resource_List.xlsx` provides the initial list of sources and suggested priorities.
* `V2G_Evaluation_Dataset_Template.xlsx` provides example questions and a structure for evaluating answer quality, completeness, and citations.

The resource list is a starting point. The team should review, validate, and expand it as needed.

## Important requirements

* Prefer official sources over secondary reporting.
* Include citations in generated answers.
* Preserve source URLs and retrieval dates.
* Do not store API keys or passwords in this repository.
* Review website terms, access requirements, and licensing before automated ingestion.
* Use public metadata only for paid standards such as ISO and SAE documents.

## Streamlit UI (local)

```bash
pip install -r requirements.txt
python -m streamlit run src/ui/Dashboard.py
```

On Windows with Azure SQL: `.\run-streamlit-azure.ps1` (loads `.env`).

## Render deploy

See [`docs/render.md`](docs/render.md). Blueprint: repo-root `render.yaml` (service `v2g-streamlit`). Set `OPENAI_API_KEY` and `DATABASE_CONNECTION_STRING` in the Render dashboard — never commit secrets. Azure SQL may still need a Dockerfile with ODBC Driver 18 if the native Python runtime lacks the driver.

## Project team

Student capstone project, Fall 2026
Sponsor: Fuse Power Management
