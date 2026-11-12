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
- `tests` - Automated tests
- `config` - Configuration files
- `data` - Raw and processed data


## Setup

Create a virtual environment and install dependencies:

```bash
python -m venv .venv
pip install -r requirements.txt
```

`fonttools` is included because some PDFs use embedded CFF fonts that pypdf
cannot fully decode without it. If you have already created the environment,
rerun `pip install -r requirements.txt` using that environment's Python.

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

To run the live demo from PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
python -m src.ingestion
```

The runner reports the number of configured RSS sources, newly stored versions,
and before/after document counts. It does not print the connection string.

```python
from src.database.connection import get_database_connection
from src.ingestion.rss_reader import ingest_rss_sources

new_versions = ingest_rss_sources(get_database_connection)
print(f"Stored {new_versions} new RSS document versions")
```

## PDF Blob Storage upload

`upload_pdf_files` uploads every `.pdf` file directly inside `data/pdfs` to
Azure Blob Storage. It creates the configured container when it does not yet
exist and overwrites blobs with matching names, so repeated runs are safe.
Set `AZURE_STORAGE_CONNECTION_STRING` in `.env`; optionally set
`AZURE_BLOB_CONTAINER_NAME` (defaults to `pdfs`). Install dependencies from
`requirements.txt` before running:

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