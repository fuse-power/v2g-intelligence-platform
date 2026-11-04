import unittest
from src.classification.evaluate import evaluate
from tests.classification.test_specification import response


class SingleReviewTests(unittest.TestCase):
    def record(self):
        return dict(id='test', input={'question': 'test'}, reviewers=['Test reviewer'],
                    review_complete=True, reviewer_1_labels=response(), gold=response())

    def test_explicit_single_review_succeeds_and_is_labelled(self):
        report = evaluate([self.record()], [{'id':'test','result':response()}], single_reviewer=True)
        self.assertEqual(report['review_method'], 'single-reviewer preliminary')
        self.assertEqual(report['categories']['exact_match'], 1)

    def test_default_still_requires_two(self):
        with self.assertRaises(ValueError):
            evaluate([self.record()], [{'id':'test','result':response()}])

    def test_incomplete_and_mismatched_reviews_rejected(self):
        for change in [{'review_complete':False}, {'reviewers':[]}, {'gold':response(tags=[])}]:
            item=self.record()
            item.update(change)
            with self.assertRaises(ValueError):
                evaluate([item], [{'id':'test','result':response()}], single_reviewer=True)
