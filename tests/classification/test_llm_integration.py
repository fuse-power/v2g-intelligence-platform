"""SDK-boundary tests: mocked transport, no paid calls or database writes."""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from src.classification.service import build_request, call_openai, classify, LABELS


class LLMIntegrationTests(unittest.TestCase):
    def reply(self, content, reason='stop', refusal=None):
        return SimpleNamespace(choices=[SimpleNamespace(
            finish_reason=reason,
            message=SimpleNamespace(content=content, refusal=refusal))])

    def test_document_sdk_request_and_validated_response(self):
        result = dict(categories=['UTILITY_PROGRAMS'], tags=['demand_response'],
                      jurisdiction='California', time_intent='none',
                      rationale='The California utility runs a demand-response program.')
        item = dict(id='integration-doc', title='Utility program',
                    raw_text='California utility demand response. ' + 'word ' * 900,
                    inherited_categories=['REGULATORY_PROCEEDINGS'])
        with patch('dotenv.load_dotenv'), patch('openai.OpenAI') as constructor:
            create = constructor.return_value.chat.completions.create
            create.return_value = self.reply(json.dumps(result))
            output = classify('document', item)
            request = create.call_args.kwargs
            self.assertTrue(request['response_format']['json_schema']['strict'])
            self.assertEqual(len(json.loads(request['messages'][1]['content'])['text'].split()), 800)
            self.assertEqual(output['result']['categories'], ['REGULATORY_PROCEEDINGS', 'UTILITY_PROGRAMS'])
            self.assertEqual(output['prompt_version'], 'v1.3-draft')

    def test_refused_incomplete_empty_and_invalid_json_fail(self):
        for reply in [self.reply('{}', refusal='Refused'), self.reply('{}', reason='length'),
                      self.reply(None), self.reply('not JSON')]:
            with self.subTest(reply=reply), patch('dotenv.load_dotenv'), patch('openai.OpenAI') as constructor:
                constructor.return_value.chat.completions.create.return_value = reply
                with self.assertRaises(ValueError):
                    call_openai([{'role': 'user', 'content': 'test'}])

    def test_api_error_propagates(self):
        with patch('dotenv.load_dotenv'), patch('openai.OpenAI') as constructor:
            constructor.return_value.chat.completions.create.side_effect = ConnectionError('test transport failure')
            with self.assertRaises(ConnectionError):
                call_openai([])

    def test_both_prompts_include_all_tag_definitions(self):
        for task, item in [('query', {'question': 'EV charging?'}),
                           ('document', {'title': 'EV', 'raw_text': '', 'inherited_categories': []})]:
            prompt = build_request(task, item)[0]['content']
            for tag in LABELS['tags']:
                self.assertIn(tag + ':', prompt)


if __name__ == '__main__':
    unittest.main()
