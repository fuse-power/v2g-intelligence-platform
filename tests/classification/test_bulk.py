import copy
import unittest
from unittest.mock import patch

from src.classification.bulk import already_current, process, checkpoint
from src.classification.service import classify


class BulkTests(unittest.TestCase):
    @patch('src.classification.bulk.time.sleep')
    @patch('src.classification.bulk.Path')
    def test_checkpoint_retries_temporary_windows_file_lock(self, path_type, sleep):
        destination = path_type.return_value
        temporary = destination.with_suffix.return_value
        temporary.replace.side_effect = [PermissionError('locked'), None]
        checkpoint('result.json', {'records': []})
        self.assertEqual(temporary.replace.call_count, 2)
        sleep.assert_called_once_with(0.25)

    def item(self):
        item = dict(id='d1v1', document_id=1, version=1, title='Grant',
                    raw_text='A fleet grant.', inherited_categories=[])
        result = dict(categories=['FUNDING_INCENTIVES'], tags=['fleet'],
                      jurisdiction=None, time_intent='none', rationale='A fleet grant.')
        saved = classify('document', item, provider=lambda messages: result)
        item['previous_classification'] = {**saved, 'writer': 'v2g-classifier'}
        return item

    def test_skip_only_matching_saved_prediction(self):
        item = self.item()
        self.assertTrue(already_current(item))
        for field in ('prompt_sha256', 'input_sha256', 'id', 'model', 'writer'):
            changed = copy.deepcopy(item)
            changed['previous_classification'][field] = 'different'
            self.assertFalse(already_current(changed))

    def test_changed_content_is_reprocessed(self):
        item = self.item()
        item['raw_text'] = 'A revised regulation.'
        self.assertFalse(already_current(item))

    def test_invalid_result_is_reprocessed(self):
        item = self.item()
        item['previous_classification']['result']['categories'] = ['MADE_UP']
        self.assertFalse(already_current(item))

    @patch('src.classification.bulk.classify')
    @patch('src.classification.bulk.read_document')
    @patch('src.classification.bulk.get_database_connection')
    def test_empty_text_never_calls_llm(self, connect, read, call):
        item = self.item()
        item['raw_text'] = '  '
        read.return_value = item
        self.assertEqual(process(1)['status'], 'needs_text')
        call.assert_not_called()
        connect.return_value.close.assert_called_once()


if __name__ == '__main__':
    unittest.main()
