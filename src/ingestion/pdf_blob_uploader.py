from __future__ import annotations

import os
import sys
from collections.abc import Iterable
from pathlib import Path

from azure.core.exceptions import ResourceExistsError
from azure.storage.blob import BlobServiceClient, ContentSettings
from dotenv import load_dotenv


_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_PDF_DIRECTORY = _PROJECT_ROOT / "data" / "pdfs"
_DEFAULT_CONTAINER_NAME = "pdfs"


def upload_pdf_blobs(
    files: Iterable[tuple[str | Path, str]],
) -> dict[Path, str]:
    """Upload (local PDF path, blob name) pairs and return their container paths."""
    pdf_files = [(Path(path), blob_name) for path, blob_name in files]
    if not pdf_files:
        return {}

    load_dotenv(_PROJECT_ROOT / ".env")
    connection_string = os.getenv("AZURE_STORAGE_CONNECTION_STRING")
    if not connection_string:
        raise RuntimeError(
            "AZURE_STORAGE_CONNECTION_STRING is not set. Add the Azure Blob "
            "Storage connection string to your local .env file."
        )

    container_name = os.getenv("AZURE_BLOB_CONTAINER_NAME", _DEFAULT_CONTAINER_NAME).strip()
    if not container_name:
        raise RuntimeError("AZURE_BLOB_CONTAINER_NAME cannot be empty.")

    blob_service = BlobServiceClient.from_connection_string(connection_string)
    try:
        container = blob_service.get_container_client(container_name)
        try:
            container.create_container()
        except ResourceExistsError:
            pass

        uploaded: dict[Path, str] = {}
        for pdf_path, blob_name in pdf_files:
            with pdf_path.open("rb") as pdf_file:
                container.upload_blob(
                    name=blob_name,
                    data=pdf_file,
                    overwrite=True,
                    content_settings=ContentSettings(content_type="application/pdf"),
                )
            uploaded[pdf_path] = f"{container_name}/{blob_name}"
        return uploaded
    finally:
        blob_service.close()


def upload_pdf_files(pdf_directory: str | Path | None = None) -> list[str]:
    """Upload the PDF files in the local directory to Azure Blob Storage."""
    source_directory = (
        Path(pdf_directory) if pdf_directory is not None else _DEFAULT_PDF_DIRECTORY
    )
    if not source_directory.is_dir():
        raise FileNotFoundError(f"PDF directory does not exist: {source_directory}")

    pdf_files = sorted(
        (
            path
            for path in source_directory.iterdir()
            if path.is_file() and path.suffix.lower() == ".pdf"
        ),
        key=lambda path: path.name.lower(),
    )
    uploaded = upload_pdf_blobs((path, path.name) for path in pdf_files)
    return [path.name for path in uploaded]


def main() -> int:
    try:
        uploaded = upload_pdf_files()
    except Exception as exc:
        print(
            f"PDF upload failed ({type(exc).__name__}). "
            "Check the PDF directory, Azure Blob Storage configuration, and network access.",
            file=sys.stderr,
        )
        return 1

    print(f"PDF files uploaded: {len(uploaded)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
