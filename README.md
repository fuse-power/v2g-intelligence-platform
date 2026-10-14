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

## RSS ingestion

`ingest_rss_sources` reads sources whose `fetch_method` is `rss` and writes
documents, version snapshots, and change events to the existing schema. It can
use SQLite locally or Azure SQL Database through the Microsoft ODBC Driver.
The ingester does not create or alter tables.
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
from contextlib import closing

from src.database.connection import get_database_connection
from src.ingestion.rss_reader import ingest_rss_sources

with closing(get_database_connection()) as connection:
    new_versions = ingest_rss_sources(connection)
print(f"Stored {new_versions} new RSS document versions")
```

## PDF Blob Storage upload

`upload_pdf_files` uploads every `.pdf` file directly inside `data/pdfs` to
Azure Blob Storage. It creates the configured container when it does not yet
exist and overwrites blobs with matching filenames, so repeated runs are safe.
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

The PDF uploader stores the files in Blob Storage only. It does not add rows to
the SQL document tables because this workflow does not yet provide a source
record, jurisdiction, or extracted PDF text for the shared document repository.