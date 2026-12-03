import os
import unittest
from unittest.mock import Mock, patch

from src.database.connection import get_database_connection


class DatabaseConnectionTests(unittest.TestCase):
    def test_missing_connection_string_has_actionable_error(self) -> None:
        with patch("src.database.connection.load_dotenv"), patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "DATABASE_CONNECTION_STRING"):
                get_database_connection()

    def test_connection_string_is_passed_to_odbc(self) -> None:
        expected_connection = Mock()
        with (
            patch("src.database.connection.load_dotenv"),
            patch.dict(os.environ, {"DATABASE_CONNECTION_STRING": "Driver=Example"}, clear=True),
            patch("pyodbc.connect", return_value=expected_connection) as connect,
        ):
            actual_connection = get_database_connection()

        self.assertIs(actual_connection, expected_connection)
        connect.assert_called_once_with("Driver=Example")

    def test_local_selection_uses_local_connection(self) -> None:
        expected_connection = Mock()
        with patch(
            "src.database.connection.get_local_database_connection",
            return_value=expected_connection,
        ) as local_connect:
            actual_connection = get_database_connection(local=True)

        self.assertIs(actual_connection, expected_connection)
        local_connect.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
