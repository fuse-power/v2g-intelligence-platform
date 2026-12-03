"""Unit tests for Documents Admin ZIP export helpers."""

from __future__ import annotations

import io
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch

_UI = Path(__file__).resolve().parents[1] / "src" / "ui"
if str(_UI) not in sys.path:
    sys.path.insert(0, str(_UI))

from document_export import (  # noqa: E402
    build_documents_zip,
    resolve_document_bytes,
    success_message,
)


class DocumentExportTests(unittest.TestCase):
    def test_resolve_reads_local_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            pdf = root / "sample.pdf"
            pdf.write_bytes(b"%PDF-local")
            self.assertEqual(
                resolve_document_bytes(str(pdf), project_root=root),
                b"%PDF-local",
            )

    def test_resolve_finds_basename_under_data_pdfs(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            pdfs = root / "data" / "pdfs"
            pdfs.mkdir(parents=True)
            (pdfs / "report.pdf").write_bytes(b"%PDF-report")
            data = resolve_document_bytes("pdfs/report.pdf", project_root=root)
            self.assertEqual(data, b"%PDF-report")

    def test_resolve_skips_missing_and_mock_paths(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.assertIsNone(resolve_document_bytes(None, project_root=root))
            self.assertIsNone(resolve_document_bytes("", project_root=root))
            self.assertIsNone(
                resolve_document_bytes(
                    "mock://v2g-blobs/CAN-06-flexibility-electrification-excerpt.pdf",
                    project_root=root,
                )
            )

    def test_build_zip_includes_files_and_skips_missing(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            pdf = root / "kept.pdf"
            pdf.write_bytes(b"%PDF-kept")
            rows = [
                {
                    "document_id": 1,
                    "title": "Kept Doc",
                    "blob_storage_path": str(pdf),
                },
                {
                    "document_id": 2,
                    "title": "Missing Doc",
                    "blob_storage_path": None,
                },
                {
                    "document_id": 3,
                    "title": "Gone File",
                    "blob_storage_path": str(root / "nope.pdf"),
                },
            ]
            result = build_documents_zip(
                rows, project_root=root, file_name="out.zip"
            )
            self.assertEqual(result.included, 1)
            self.assertEqual(result.skipped, 2)
            self.assertTrue(result.ready)
            self.assertEqual(result.file_name, "out.zip")

            with zipfile.ZipFile(io.BytesIO(result.zip_bytes)) as zf:
                names = zf.namelist()
                self.assertEqual(len(names), 1)
                self.assertTrue(names[0].startswith("1_Kept_Doc"))
                self.assertEqual(zf.read(names[0]), b"%PDF-kept")

            message = success_message(result)
            self.assertIn("1 file", message)
            self.assertIn("do not have stored files", message)
            self.assertNotIn("Skipped 2", message)

    def test_build_zip_all_missing_message(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            rows = [
                {
                    "document_id": 9,
                    "title": "Empty",
                    "blob_storage_path": None,
                }
            ]
            result = build_documents_zip(rows, project_root=root)
            self.assertFalse(result.ready)
            self.assertEqual(result.included, 0)
            self.assertEqual(result.skipped, 1)
            message = success_message(result)
            self.assertIn("No stored files are ready to download", message)
            self.assertNotIn("had a missing", message)
            self.assertNotIn("417", message)

    def test_resolve_downloads_azure_blob(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            blob_client = Mock()
            blob_client.download_blob.return_value.readall.return_value = (
                b"%PDF-azure"
            )
            service = Mock()
            service.get_blob_client.return_value = blob_client

            with (
                patch.dict(
                    "os.environ",
                    {
                        "AZURE_STORAGE_CONNECTION_STRING": "UseDevelopmentStorage=true",
                        "AZURE_BLOB_CONTAINER_NAME": "manual-documents",
                    },
                    clear=False,
                ),
                patch(
                    "azure.storage.blob.BlobServiceClient.from_connection_string",
                    return_value=service,
                ),
            ):
                data = resolve_document_bytes(
                    "manual-documents/remote.pdf", project_root=root
                )

            self.assertEqual(data, b"%PDF-azure")
            service.get_blob_client.assert_called_once_with(
                container="manual-documents", blob="remote.pdf"
            )
            service.close.assert_called_once()

    def test_resolve_falls_back_to_canonical_pdf_url(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            response = Mock()
            response.status_code = 200
            response.headers = {"Content-Type": "application/pdf"}
            response.url = (
                "https://www.vgicouncil.org/s/example-filing.pdf"
            )
            response.iter_content.return_value = [b"%PDF-canonical"]
            response.close = Mock()

            # No Azure connection string → fall back to CanonicalUrl PDF.
            clean_env = {
                k: v
                for k, v in __import__("os").environ.items()
                if not k.startswith("AZURE_")
            }
            with (
                patch.dict("os.environ", clean_env, clear=True),
                patch("requests.get", return_value=response) as get_mock,
            ):
                data = resolve_document_bytes(
                    "manual-documents/missing-on-disk.pdf",
                    project_root=root,
                    canonical_url=(
                        "https://www.vgicouncil.org/s/example-filing.pdf"
                    ),
                )

            self.assertEqual(data, b"%PDF-canonical")
            get_mock.assert_called_once()

    def test_resolve_skips_html_canonical_url(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            response = Mock()
            response.status_code = 200
            response.headers = {"Content-Type": "text/html; charset=utf-8"}
            response.url = "https://news.gov.bc.ca/releases/example"
            response.iter_content.return_value = [
                b"<!DOCTYPE html><html><body>news</body></html>"
            ]
            response.close = Mock()

            with patch("requests.get", return_value=response):
                data = resolve_document_bytes(
                    None,
                    project_root=root,
                    canonical_url="https://news.gov.bc.ca/releases/example",
                )
            self.assertIsNone(data)

    def test_build_zip_uses_canonical_url_when_blob_missing(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            response = Mock()
            response.status_code = 200
            response.headers = {"Content-Type": "application/pdf"}
            response.url = "https://example.org/docs/a.pdf"
            response.iter_content.return_value = [b"%PDF-from-url"]
            response.close = Mock()

            rows = [
                {
                    "document_id": 52,
                    "title": "VGIC Filing",
                    "blob_storage_path": (
                        "manual-documents/Vehicle-Grid/filing.pdf"
                    ),
                    "canonical_url": "https://example.org/docs/a.pdf",
                }
            ]
            with (
                patch.dict("os.environ", {}, clear=True),
                patch("requests.get", return_value=response),
            ):
                result = build_documents_zip(rows, project_root=root)

            self.assertEqual(result.included, 1)
            self.assertEqual(result.skipped, 0)
            self.assertTrue(result.ready)
            with zipfile.ZipFile(io.BytesIO(result.zip_bytes)) as zf:
                self.assertEqual(zf.read(zf.namelist()[0]), b"%PDF-from-url")


if __name__ == "__main__":
    unittest.main()
