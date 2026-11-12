import os
import unittest
from unittest.mock import Mock, patch

from src.embeddings import embeddings


class EmbeddingCommandTests(unittest.TestCase):
    def test_local_dry_run_uses_local_connection_without_embedding_api(self):
        cursor = Mock()
        cursor.fetchall.return_value = []
        connection = Mock()
        connection.cursor.return_value = cursor

        with (
            patch.object(embeddings, "get_database_connection", return_value=connection) as database_connection,
            patch.object(embeddings, "load_dotenv"),
            patch.dict(os.environ, {}, clear=True),
        ):
            result = embeddings.main(["--local-db", "--dry-run"])

        self.assertEqual(result, 0)
        database_connection.assert_called_once_with(local=True)
        cursor.execute.assert_called_once_with(embeddings.SELECT_PENDING)
        connection.rollback.assert_called_once_with()
        connection.close.assert_called_once_with()

    def test_insert_splits_vector_json_into_bounded_varchar_parameters(self):
        cursor = Mock()
        vector_json = "[" + "0.1," * 1536 + "0.1]"
        rows = [("1", 1, "model", 1536, None, vector_json)]

        embeddings.insert_embeddings(cursor, rows)

        self.assertFalse(cursor.fast_executemany)
        insert_sql, inserted_rows = cursor.executemany.call_args.args
        self.assertIn("CAST(? AS VARCHAR(MAX))", insert_sql)
        self.assertIn("AS VARCHAR(3000)", insert_sql)
        self.assertIn("AS VECTOR(1536)", insert_sql)
        self.assertTrue(all(len(part) <= 3000 for part in inserted_rows[0][5:]))
        self.assertEqual("".join(inserted_rows[0][5:]).rstrip(), vector_json)
        self.assertEqual(cursor.setinputsizes.call_count, 1)
        input_sizes = cursor.setinputsizes.call_args.args[0]
        self.assertEqual(input_sizes[-1][1], 3000)

    def test_insert_handles_empty_rows_without_executing(self):
        cursor = Mock()

        embeddings.insert_embeddings(cursor, [])

        cursor.executemany.assert_not_called()
