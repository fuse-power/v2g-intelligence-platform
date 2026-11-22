import unittest
from unittest.mock import Mock, patch

from src.ingestion.__main__ import main


class IngestionCliTests(unittest.TestCase):
    @patch("src.ingestion.__main__.ingest_rss_sources", return_value=3)
    @patch("src.ingestion.__main__.get_database_connection")
    def test_reports_ingestion_results_without_printing_secrets(
        self, get_connection: Mock, ingest: Mock
    ) -> None:
        with patch("builtins.print") as print_output:
            result = main()

        self.assertEqual(result, 0)
        ingest.assert_called_once_with(get_connection)
        get_connection.assert_not_called()
        printed = "\n".join(str(call.args[0]) for call in print_output.call_args_list)
        self.assertIn("New document versions stored: 3", printed)

    @patch("src.ingestion.__main__.ingest_rss_sources", return_value=3)
    @patch("src.ingestion.__main__.get_database_connection")
    def test_local_option_selects_local_database(
        self, get_connection: Mock, ingest: Mock
    ) -> None:
        with patch("builtins.print"):
            result = main(["--local-db"])

        self.assertEqual(result, 0)
        ingest.assert_called_once()
        connection_factory = ingest.call_args.args[0]
        connection_factory()
        get_connection.assert_called_once_with(local=True)

    def test_reports_connection_error_without_echoing_exception(self) -> None:
        with (
            patch(
                "src.ingestion.__main__.get_database_connection",
                side_effect=RuntimeError("hidden credentials"),
            ),
            patch("builtins.print") as print_output,
        ):
            result = main()

        self.assertEqual(result, 1)
        error_text = str(print_output.call_args.args[0])
        self.assertIn("RuntimeError", error_text)
        self.assertNotIn("hidden credentials", error_text)


if __name__ == "__main__":
    unittest.main()
