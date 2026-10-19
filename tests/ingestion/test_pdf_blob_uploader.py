import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from azure.core.exceptions import ResourceExistsError

from src.ingestion.pdf_blob_uploader import upload_pdf_files


class PdfBlobUploaderTests(unittest.TestCase):
    def test_returns_empty_list_when_directory_has_no_pdfs(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "notes.txt").write_text("not a PDF", encoding="utf-8")
            with patch.dict(os.environ, {}, clear=True):
                self.assertEqual(upload_pdf_files(directory), [])

    def test_raises_for_missing_pdf_directory(self) -> None:
        with self.assertRaises(FileNotFoundError):
            upload_pdf_files(Path("missing-pdf-directory"))

    def test_requires_azure_connection_string_when_pdfs_exist(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "report.pdf").write_bytes(b"%PDF")
            with (
                patch("src.ingestion.pdf_blob_uploader.load_dotenv"),
                patch.dict(os.environ, {}, clear=True),
            ):
                with self.assertRaisesRegex(RuntimeError, "AZURE_STORAGE_CONNECTION_STRING"):
                    upload_pdf_files(directory)

    @patch("src.ingestion.pdf_blob_uploader.BlobServiceClient.from_connection_string")
    @patch("src.ingestion.pdf_blob_uploader.load_dotenv")
    def test_uploads_pdf_files_and_reuses_an_existing_container(
        self, _load_dotenv: Mock, from_connection_string: Mock
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "B.PDF").write_bytes(b"%PDF B")
            Path(directory, "a.pdf").write_bytes(b"%PDF A")
            Path(directory, "ignored.txt").write_text("ignore", encoding="utf-8")

            container = Mock()
            container.create_container.side_effect = ResourceExistsError("already exists")
            blob_service = Mock()
            blob_service.get_container_client.return_value = container
            from_connection_string.return_value = blob_service

            with patch.dict(
                os.environ,
                {
                    "AZURE_STORAGE_CONNECTION_STRING": "UseDevelopmentStorage=true",
                    "AZURE_BLOB_CONTAINER_NAME": "documents",
                },
                clear=True,
            ):
                uploaded = upload_pdf_files(directory)

            self.assertEqual(uploaded, ["a.pdf", "B.PDF"])
            blob_service.get_container_client.assert_called_once_with("documents")
            self.assertEqual(container.upload_blob.call_count, 2)
            first_upload = container.upload_blob.call_args_list[0]
            self.assertEqual(first_upload.kwargs["name"], "a.pdf")
            self.assertTrue(first_upload.kwargs["overwrite"])
            self.assertEqual(
                first_upload.kwargs["content_settings"].content_type,
                "application/pdf",
            )
            blob_service.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
