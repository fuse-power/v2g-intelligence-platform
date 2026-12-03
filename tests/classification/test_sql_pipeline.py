import unittest
from unittest.mock import MagicMock, patch
from src.classification.sql_pipeline import search_sql, validate_dates
from src.classification.persist import write_document_classification
from tests.classification.test_specification import response


class SQLPipelineTests(unittest.TestCase):
    def test_parameterized_filters_and_current_versions(self):
        sql,params=search_sql(response())
        self.assertIn('c.DocVersion=d.CurrentVersion',sql)
        self.assertIn('t.LabelType=?',sql)
        self.assertNotIn('FUNDING_INCENTIVES',sql)
        self.assertIn('["category:FUNDING_INCENTIVES"]',params)
        self.assertIn('VECTOR_DISTANCE',sql)

    def test_fallback_retains_location_and_dates(self):
        sql,params=search_sql(response(time_intent='range'),filters=False,date_from='2024-01-01')
        self.assertNotIn('DocumentVersionTags',sql)
        self.assertIn('BC',params)
        self.assertIn('2024-01-01',params)

    def test_unresolved_dates_fail(self):
        for intent in ['as_of','range']:
            with self.assertRaises(ValueError):validate_dates(intent)
        with self.assertRaises(ValueError):validate_dates('range','2025-01-01','2024-01-01')

    def test_stale_input_rolls_back(self):
        c=MagicMock(); c.autocommit=False
        with patch('src.classification.persist.require_schema'), patch('src.classification.persist.read_document',return_value={'version':2}):
            with self.assertRaises(ValueError):write_document_classification(c,52,1,response(),envelope={'task':'document'})
        c.rollback.assert_called_once()
        c.commit.assert_not_called()

    def test_failed_insert_rolls_back(self):
        c=MagicMock();c.autocommit=False
        cur=c.cursor.return_value
        cur.execute.return_value.fetchall.return_value=[]
        item={'version':1,'id':'d52v1','previous_classification':None}
        def execute(sql,*args):
            if sql.startswith('INSERT'): raise RuntimeError('simulated failure')
            return cur
        cur.execute.side_effect=execute
        with patch('src.classification.persist.require_schema'),patch('src.classification.persist.read_document',return_value=item),patch('src.classification.persist.input_hash',return_value='hash'),patch('src.classification.persist.label_ids',return_value=[1]):
            with self.assertRaises(RuntimeError):write_document_classification(c,52,1,response(),envelope={'task':'document','id':'d52v1','input_sha256':'hash'})
        c.rollback.assert_called_once()
        c.commit.assert_not_called()
