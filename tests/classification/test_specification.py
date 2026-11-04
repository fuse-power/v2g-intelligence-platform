import json
import unittest
from src.classification.service import build_request, validate_result, classify
from src.classification.evaluate import metrics, evaluate
from src.classification.persist import write_document_classification, SchemaMappingRequired
from src.classification.retrieval import retrieval_plan


def response(**changes):
    result=dict(categories=['FUNDING_INCENTIVES'],tags=['fleet'],jurisdiction='BC',time_intent='latest',rationale='A funding request concerns fleets in BC.')
    result.update(changes)
    return result


class SpecificationTests(unittest.TestCase):
    def test_normalization(self):
        self.assertEqual(validate_result(response(categories=[' funding incentives '],tags=[' FLEET ']))['categories'],['FUNDING_INCENTIVES'])

    def test_unknown_partial_label_rejected(self):
        with self.assertRaises(ValueError): validate_result(response(categories=['FUNDING']))

    def test_extra_confidence_rejected(self):
        with self.assertRaises(ValueError): validate_result(response(confidence=0.9))

    def test_excerpt_bounded_and_defaults_merged(self):
        item=dict(id='d1',title='Report',raw_text='word '*900,inherited_categories=['RESEARCH_REPORTS'])
        messages=build_request('document',item)
        self.assertEqual(len(json.loads(messages[1]['content'])['text'].split()),800)
        result=classify('document',item,provider=lambda messages:response())
        self.assertEqual(result['result']['categories'],['RESEARCH_REPORTS','FUNDING_INCENTIVES'])

    def test_empty_categories_broaden_retrieval(self):
        self.assertFalse(retrieval_plan(response(categories=[]))['category_filter_enabled'])

    def test_uncertain_broadens(self):
        self.assertEqual(retrieval_plan(response(),uncertain=True)['category_any'],[])

    def test_unreviewed_gold_rejected(self):
        with self.assertRaises(ValueError): evaluate([{'id':'q1'}],[{'id':'q1','result':response()}])

    def test_metrics_hand_calculated(self):
        result=metrics([{'a'},{'b'}],[{'a','b'},set()],['a','b'])
        self.assertEqual(result['micro_f1'],0.5)
        self.assertEqual(result['macro_f1'],0.5)
        self.assertEqual(result['exact_match'],0.0)

    def test_persistence_fails_before_sql(self):
        with self.assertRaises(SchemaMappingRequired): write_document_classification(None,19,1,response())
