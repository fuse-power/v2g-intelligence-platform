"""Read-only audit of current classification coverage, provenance and SQL label links."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path

from src.database.connection import get_database_connection
from src.classification.bulk import already_current
from src.classification.persist import require_schema
from src.classification.sql_pipeline import save


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    c = get_database_connection()
    try:
        require_schema(c)
        rows = c.cursor().execute('''SELECT d.DocumentId,cur.CurrentVersion,d.Title,v.RawText,
            v.Status,v.ClassificationJson,e.DefaultCategoryCodes
            FROM dbo.Documents d
            LEFT JOIN dbo.VDocumentCurrent cur ON cur.DocumentId=d.DocumentId
            LEFT JOIN dbo.DocumentVersions v ON v.DocumentId=d.DocumentId AND v.Version=cur.CurrentVersion
            LEFT JOIN dbo.SourceEndpoints e ON e.EndpointId=d.EndpointId ORDER BY d.DocumentId''').fetchall()
        links = defaultdict(set)
        for doc, version, tag in c.cursor().execute('SELECT DocumentId,Version,TagId FROM dbo.DocumentVersionTags').fetchall():
            links[(doc, version)].add(int(tag))
        normalize = lambda s: '_'.join(s.strip().casefold().split())
        labels = {(kind, normalize(tag)): int(tag_id) for tag_id,tag,kind in
                  c.cursor().execute('SELECT TagId,Tag,LabelType FROM dbo.Tags').fetchall()}
    finally:
        c.close()
    records = []
    categories, topics = Counter(), Counter()
    for doc, version, title, raw, status, saved, defaults in rows:
        record = {'document_id': doc, 'version': version, 'title': title,
                  'words': len((raw or '').split()), 'issues': []}
        try:
            previous = json.loads(saved) if saved else None
            item = dict(id=f'd{doc}v{version}', title=title or '', raw_text=raw or '',
                        inherited_categories=json.loads(defaults) if defaults is not None else [],
                        previous_classification=previous)
            if status != 'active': record['issues'].append('no_active_current_version')
            if not already_current(item): record['issues'].append('missing_or_stale_prediction')
            if previous:
                result = previous['result']
                desired = {labels[(kind, normalize(prefix + code))]
                           for field,kind,prefix in [('categories','category','category:'),('tags','topic','')]
                           for code in result[field]}
                actual = links[(doc,version)]
                if not desired.issubset(actual): record['issues'].append('missing_sql_label_links')
                if not set(previous.get('owned_tag_ids', [])).issubset(actual):
                    record['issues'].append('missing_owned_links')
                record['result'] = result
                record['model'] = previous['model']
                record['prompt_version'] = previous['prompt_version']
                record['classified_at'] = previous['created_at']
                categories.update(result['categories'])
                topics.update(result['tags'])
            record['defaults_confirmed'] = defaults is not None
        except (ValueError, TypeError, KeyError):
            record['issues'].append('invalid_saved_data_or_label_mapping')
        record['review_status'] = 'automated prediction; human quality review pending'
        records.append(record)
    summary = {'total_documents': len(records),
               'current_classifications_verified': sum(not r['issues'] for r in records),
               'documents_with_issues': sum(bool(r['issues']) for r in records),
               'documents_over_800_words': sum(r['words'] > 800 for r in records),
               'documents_under_50_words': sum(r['words'] < 50 for r in records),
               'empty_category_and_tag_results': sum('result' in r and not r['result']['categories'] and not r['result']['tags'] for r in records),
               'confirmed_defaults_documents': sum(r.get('defaults_confirmed', False) for r in records),
               'category_counts': dict(sorted(categories.items())), 'topic_counts': dict(sorted(topics.items()))}
    save(args.output, {'audited_at': datetime.now(timezone.utc).isoformat(), 'summary': summary,
                       'input_policy': 'title plus first 800 words',
                       'quality_note': 'Coverage and persistence verification, not an accuracy evaluation.',
                       'records': records})
    print(json.dumps(summary, indent=2))
    if summary['documents_with_issues']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
