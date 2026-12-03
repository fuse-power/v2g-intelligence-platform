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
                        "AZURE_BLOB_CONTAINER_NAME": "pdfs",
                    },
                    clear=False,
                ),
                patch(
                    "azure.storage.blob.BlobServiceClient.from_connection_string",
                    return_value=service,
                ),
            ):
                data = resolve_document_bytes(
                    "pdfs/remote.pdf", project_root=root
                )

            self.assertEqual(data, b"%PDF-azure")
            service.get_blob_client.assert_called_once_with(
                container="pdfs", blob="remote.pdf"
            )
            service.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
