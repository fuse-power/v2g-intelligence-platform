"""CLI for preparing or executing query/document classification, without SQL writes."""
import argparse
import json
from pathlib import Path
from src.classification.service import build_request, classify


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--task', choices=['query', 'document'], required=True)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--prepare-only', action='store_true')
    args = parser.parse_args()
    items = json.loads(args.input.read_text(encoding='utf-8-sig'))
    if len({x['id'] for x in items}) != len(items):
        raise ValueError('Duplicate item IDs')
    output = []
    for item in items:
        if args.prepare_only:
            output.append({'id': item['id'], 'task': args.task, 'status': 'prepared_only',
                           'messages': build_request(args.task, item)})
        else:
            output.append(classify(args.task, item))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, indent=2, ensure_ascii=False), encoding='utf-8')
    print(f'Saved {len(output)} records to {args.output}; prepare_only={args.prepare_only}')


if __name__ == '__main__':
    main()
