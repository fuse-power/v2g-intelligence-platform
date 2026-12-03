"""Evaluate only independently reviewed and adjudicated labels, never model-made truth."""
import argparse
import json
from pathlib import Path
from src.classification.service import LABELS, validate_result


def metrics(expected, predicted, allowed):
    counts = {}
    for label in allowed:
        tp = sum(label in a and label in b for a, b in zip(expected, predicted))
        fp = sum(label not in a and label in b for a, b in zip(expected, predicted))
        fn = sum(label in a and label not in b for a, b in zip(expected, predicted))
        counts[label] = {'tp': tp, 'fp': fp, 'fn': fn,
                         'precision': tp/(tp+fp) if tp+fp else 0.0,
                         'recall': tp/(tp+fn) if tp+fn else 0.0,
                         'f1': 2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0.0}
    tp, fp, fn = (sum(v[k] for v in counts.values()) for k in ('tp', 'fp', 'fn'))
    return {'per_label': counts,
            'micro_f1': 2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0.0,
            'macro_f1': sum(v['f1'] for v in counts.values())/len(allowed),
            'exact_match': sum(a == b for a, b in zip(expected, predicted))/len(expected),
            'zero_division_policy': '0; macro includes every allowed label'}


def evaluate(gold, predictions, *, single_reviewer=False):
    if not gold:
        raise ValueError('Evaluation set is empty')
    ids = [x['id'] for x in gold]
    pids = [x['id'] for x in predictions]
    if len(set(ids)) != len(ids) or len(set(pids)) != len(pids) or set(ids) != set(pids):
        raise ValueError('Gold and predictions must have unique, identical IDs')
    lookup = {p['id']: p for p in predictions}
    expected, actual, errors = [], [], []
    for item in gold:
        reviewers = item.get('reviewers', [])
        if single_reviewer:
            if len(reviewers) != 1 or not isinstance(reviewers[0], str) or not reviewers[0].strip() or item.get('review_complete') is not True:
                raise ValueError(f"{item['id']}: one named reviewer and review_complete=true required")
            reference = validate_result(item.get('reviewer_1_labels'))
            if reference != validate_result(item.get('gold')):
                raise ValueError('Single-reviewer gold must match the reviewer labels')
        elif len(set(reviewers)) != 2 or not item.get('adjudicated') or not item.get('gold'):
            raise ValueError(f"{item['id']}: two independent reviewers and adjudicated gold required")
        for field in (('reviewer_1_labels',) if single_reviewer else ('reviewer_1_labels', 'reviewer_2_labels')):
            validate_result(item.get(field))
        a = validate_result(item['gold'])
        b = validate_result(lookup[item['id']]['result'])
        expected.append(a)
        actual.append(b)
        if any(set(a[k]) != set(b[k]) for k in ('categories','tags')) or any(a[k] != b[k] for k in ('jurisdiction','time_intent')):
            errors.append({'id': item['id'], 'input': item['input'], 'expected': a, 'predicted': b})
    result = {'n': len(gold), 'errors': errors,
              'review_method': 'single-reviewer preliminary' if single_reviewer else 'two-reviewer adjudicated',
              'prompt_versions': sorted({p.get('prompt_version', 'unknown') for p in predictions}),
              'models': sorted({p.get('model', 'unknown') for p in predictions})}
    for field in ('categories', 'tags'):
        result[field] = metrics([set(x[field]) for x in expected], [set(x[field]) for x in actual], LABELS[field])
    for field in ('jurisdiction', 'time_intent'):
        result[field + '_exact_match'] = sum(a[field] == b[field] for a,b in zip(expected, actual))/len(gold)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--gold', type=Path, required=True)
    parser.add_argument('--predictions', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--single-reviewer', action='store_true', help='Explicit preliminary evaluation using one completed human review per item')
    args = parser.parse_args()
    report = evaluate(json.loads(args.gold.read_text(encoding='utf-8-sig')), json.loads(args.predictions.read_text(encoding='utf-8-sig')), single_reviewer=args.single_reviewer)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(f"Evaluated {report['n']} human-reviewed items; results in {args.output}")


if __name__ == '__main__':
    main()
