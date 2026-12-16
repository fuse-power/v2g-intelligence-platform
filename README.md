# V2G Intelligence Platform

Northeastern University Capstone Project in collaboration with Fuse Power Management.

## Overview

The V2G Intelligence Platform tracks and organizes information related to
vehicle-to-grid (V2G) technologies, including funding programs, utility
pilots, tariffs, standards, and research.

## Project Structure

- `src/ingestion` - Data ingestion and source crawling
- `src/classification` - Document classification
- `src/embeddings` - Embedding generation
- `src/rag` - Retrieval-Augmented Generation
- `src/database` - Database and storage operations
- `src/ui` - Streamlit Dashboard and Ask UI
- `tests` - Automated tests
- `config` - Configuration files
- `data` - Raw and processed data
- `docs/schema` - Live TimelyRAG schema (Azure SQL ERD)

## Setup

Create a virtual environment and install dependencies:

```bash
python -m venv .venv
pip install -r requirements.txt
```

`fonttools` is included because some PDFs use embedded CFF fonts that pypdf
cannot fully decode without it. If you have already created the environment,
rerun `pip install -r requirements.txt` using that environment's Python.

## TimelyRAG schema (live Azure)

Canonical ERD and table overview for Azure SQL `v2g-knowledge`: [`docs/schema/`](docs/schema/) (Mermaid + PDF + SSMS audit). Midterm Schema v3 is archived under [`docs/schema/archive/`](docs/schema/archive/).

## Streamlit UI (local)

```bash
python -m streamlit run src/ui/Dashboard.py
```

On Windows with Azure SQL: `.\run-streamlit-azure.ps1` (loads `.env`).

## Streamlit Community Cloud

See [`docs/streamlit-cloud.md`](docs/streamlit-cloud.md). Entrypoint: `src/ui/Dashboard.py`. Secrets: `OPENAI_API_KEY`, `DATABASE_CONNECTION_STRING` (example: `.streamlit/secrets.toml.example`). **Note:** Azure SQL via `pyodbc` often fails on Community Cloud without Microsoft ODBC Driver 18.

## Render deploy (alternative)

See [`docs/render.md`](docs/render.md). Docker Blueprint installs ODBC Driver 18. Set the same secrets in the Render dashboard — never commit them.

## RSS ingestion

`ingest_rss_sources` reads active `SourceEndpoints` whose `IngestionMethod` is
`feed` and whose `ContentType` is `xml` or `json` in one query, then closes the
database connection before fetching feeds. XML endpoints are parsed as RSS or
Atom. JSON endpoints use the Canada.ca news API format (`feed.entry`); only
entries whose `publishedDate` is in the current UTC calendar year are stored.
After crawling, it opens one connection to persist the collected documents and
versions in a single transaction using the existing schema; it also updates
each endpoint's `LastFetchedAt`, `LastFetchIsSuccessful`, and `LastFetchError`
fields. Failed endpoint fetches are recorded before an error is reported to
the caller. It does not create or alter tables.
RSS-specific fetching and parsing are kept in `rss_reader.py`; shared
document/version persistence is handled by `src/database/document_repository.py`.

Copy `.env.example` to `.env`, then set `DATABASE_CONNECTION_STRING` to your
Azure SQL connection string. `.env` is ignored by Git; commit only the template,
never your credentials. Install `requirements.txt` and a Microsoft ODBC Driver
for SQL Server on the machine running the process. The example uses Driver 17,
which is installed in this development environment; you may substitute Driver
18 if that is the driver you have installed.

To run the live RSS demo from PowerShell (remote Azure SQL by default):

```powershell
.\.venv\Scripts\Activate.ps1
python -m src.ingestion
```

Pass `--local-db` to use the configured local SQL Server instead:

```powershell
python -m src.ingestion --local-db
```

The runner reports the number of configured RSS sources, newly stored versions,
and before/after document counts. It does not print the connection string.

```python
from src.database.connection import get_database_connection
from src.ingestion.rss_reader import ingest_rss_sources

new_versions = ingest_rss_sources(get_database_connection)
print(f"Stored {new_versions} new RSS document versions")
```

## Scheduled ingestion with Azure Functions

The timer-triggered Azure Function runs the database-backed RSS/JSON feed
ingester, PDF endpoint crawler, and HTML endpoint crawler once per schedule.
The HTML crawler reads active `crawl`/`html` endpoints from `SourceEndpoints`
and uses the existing endpoint crawler to fetch each seed page and its directly
linked pages. It persists changed documents through the shared repository and
updates fetch status in the database; it does not depend on the machine-specific
CSV path used by the endpoint crawler's standalone CLI. Each stage is attempted
even if another fails; a failed stage makes the Function run fail after all
stages have been attempted.

The default local schedule below runs weekly on Monday at 00:00 UTC. Copy
`local.settings.json.example` to `local.settings.json` for local development and
set the required database, storage, and Functions host settings. In Azure,
configure `AzureWebJobsStorage`, `FUNCTIONS_WORKER_RUNTIME=python`,
`INGESTION_SCHEDULE`, `DATABASE_CONNECTION_STRING`, and
`AZURE_STORAGE_CONNECTION_STRING` as Function App settings. The schedule uses
Azure NCRONTAB format with six fields; for example, `0 0 0 * * 1` means every
Monday at 00:00 UTC. Keep connection strings in local settings or the Azure
portal, never in committed files.

Deploy the repository root as the Function App project. The Function host
requires Azure Functions Core Tools for local execution; start it with
`func start` after configuring local settings. If using
`AzureWebJobsStorage=UseDevelopmentStorage=true`, start Azurite first. The
runtime also needs a compatible Microsoft ODBC Driver for SQL Server because
database access uses `pyodbc`.

## PDF Blob Storage upload

`upload_pdf_files` uploads every `.pdf` file directly inside `data/pdfs` to
Azure Blob Storage. It creates the configured container when it does not yet
exist and overwrites blobs with matching names, so repeated runs are safe.
Set `AZURE_STORAGE_CONNECTION_STRING` in `.env`; optionally set
`AZURE_BLOB_CONTAINER_NAME` (defaults to `manual-documents`, matching live
`v2g-knowledge` blob paths). On Render, set the same env vars for Documents
Admin ZIP download. Install dependencies from `requirements.txt` before running:

```powershell
python -m src.ingestion.pdf_blob_uploader
```

The function is also available for use by other code:

```python
from src.ingestion.pdf_blob_uploader import upload_pdf_files

uploaded_files = upload_pdf_files()
```

For the complete local-folder pipeline, `ingest_pdf_directory` extracts the
PDFs, uploads them to Blob Storage, and stores document/version records with
their blob paths. Pass the active `manual_upload`/`pdf` endpoint ID:

```python
from src.database.connection import get_database_connection
from src.ingestion.pdf_reader import ingest_pdf_directory

new_versions = ingest_pdf_directory(get_database_connection, endpoint_id=17)
```

## PDF endpoint crawling

`crawl_pdf_endpoints` in `src/ingestion/pdf_crawler.py` reads active crawl/PDF
endpoints. For VGIC's `https://www.vgicouncil.org/filings` endpoint, the crawler
uses the source jurisdiction to select links whose title or filename begins
with that jurisdiction's prefix, and limits the selection to the current
calendar year based on VGIC's year headings. Other PDF crawl endpoints are not
subjected to these VGIC-specific year or prefix filters; their PDF links are
processed without assuming the same page layout or title convention. Matching
PDFs are downloaded and validated, uploaded to Blob Storage under a folder
named after the endpoint with the original PDF filename, and their extracted
document/version data and blob paths are persisted. The existing
`crawler.py` module is not modified. Titles and publication dates found in PDF
text or metadata take precedence, with webpage/link title and publication-date
metadata used as fallbacks. The endpoint fetch status and any errors are
written to `SourceEndpoints`. In the jurisdiction table, `ca` means Canada;
`us-ca` means California.

```python
from src.database.connection import get_database_connection
from src.ingestion.pdf_crawler import crawl_pdf_endpoints

new_versions = crawl_pdf_endpoints(get_database_connection)
```

## PDF text ingestion

`extract_pdf` reads selectable text from a PDF, uses PyMuPDF and Tesseract OCR
for scanned pages and embedded images, and stores the combined text as version
`raw_text`. OCR runs in memory and does not save or ingest image files. This
recovers text from scanned pages, charts, and tables represented as images.
Install the `PyMuPDF`, `pytesseract`, and `Pillow` Python packages, plus the
Tesseract executable, on the machine running ingestion. Source attribution
comes from the selected PDF endpoint and its associated source.

`ingest_pdf_file` stores one PDF's extracted content using an active PDF
`SourceEndpoint`. It records
the publication date in `PublishedAt`, an explicit effective date in `ValidFrom`
when found (otherwise using the publication-date/retrieval-date fallback), and
the retrieval time in `RetrievedAt`. The initial `DocumentType` defaults to
`policy` and can be set to one of the schema's allowed values; a later manual
update is preserved by subsequent ingestions. If no public PDF URL is supplied,
it records a local file URI as the canonical URL. Supply `title_override` when a
human-reviewed title is more accurate than PDF text extraction.

To use a separate local SQL Server connection with Windows authentication, set
`LOCAL_SQL_SERVER`, `LOCAL_SQL_DATABASE`, and optionally
`LOCAL_SQL_ODBC_DRIVER` in `.env`. This does not replace the Azure
`DATABASE_CONNECTION_STRING`.

Database-backed command-line tools use `--local-db` to select this local SQL
Server; without the flag they continue to use the remote
`DATABASE_CONNECTION_STRING`. The flag is supported by the RSS ingestion and
crawl-import commands, chunking, embedding, interactive RAG, and evaluation.

To process existing `DocumentVersions` in the local database, chunk them first
and then embed the resulting chunks. Chunking's dry run confirms what would be
added without writing. Embedding's dry run checks how many chunks are pending
without making an API call or writing:

```powershell
python -m src.rag.chunking --local-db --dry-run
python -m src.rag.chunking --local-db
python -m src.embeddings.embeddings --local-db --dry-run
python -m src.embeddings.embeddings --local-db
```

Embedding sends pending chunk text to the configured OpenAI API and stores the
resulting vectors in the selected database.

```python
from contextlib import closing

from src.database.connection import get_local_database_connection
from src.ingestion.pdf_reader import ingest_pdf_file

with closing(get_local_database_connection()) as connection:
    added = ingest_pdf_file(
        connection,
        "data/pdfs/example.pdf",
        endpoint_id=17,
    )
```
