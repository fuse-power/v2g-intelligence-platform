"""Resumable classification of every current document, with per-document SQL commits."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import time

from dotenv import load_dotenv
from src.database.connection import get_database_connection
from src.classification.persist import input_hash, read_document, require_schema, write_document_classification
from src.classification.service import ROOT, PROMPT_VERSION, build_request, classify, validate_result


def already_current(item):
    previous = item.get('previous_classification') or {}
    prompt = build_request('document', item)[0]['content']
    try:
        validate_result(previous.get('result'))
    except (ValueError, TypeError):
        return False
    return (previous.get('writer') == 'v2g-classifier'
            and previous.get('task') == 'document'
            and previous.get('id') == item['id']
            and previous.get('input_sha256') == input_hash(item)
            and previous.get('prompt_sha256') == hashlib.sha256(prompt.encode()).hexdigest()
            and previous.get('prompt_version') == PROMPT_VERSION
            and previous.get('model') == os.environ.get('CLASSIFICATION_MODEL', 'gpt-4o-mini'))


def process(document_id):
    connection = get_database_connection()
    try:
        item = read_document(connection, document_id)
        connection.rollback()
        words = len(item['raw_text'].split())
        if not words:
            return {'document_id': document_id, 'status': 'needs_text'}
        if already_current(item):
            return {'document_id': document_id, 'version': item['version'], 'status': 'already_current',
                    'words': words, 'excerpt_limited': words > 800}
        prediction = classify('document', item)
        stored = write_document_classification(connection, document_id, item['version'],
                                               prediction['result'], envelope=prediction)
        return {'document_id': document_id, 'version': item['version'], 'status': 'committed',
                'words': words, 'excerpt_limited': words > 800, 'classification': stored}
    finally:
        connection.close()


def checkpoint(path, report):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
    # OneDrive and Windows previewers may briefly hold the destination open.
    for attempt in range(20):
        try:
            temporary.replace(path)
            return
        except PermissionError:
            if attempt == 19:
                raise
            time.sleep(0.25)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--batch-size', type=int, default=50)
    parser.add_argument('--workers', type=int, default=4)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if not 1 <= args.workers <= 4 or not 1 <= args.batch_size <= 100:
        parser.error('workers must be 1..4 and batch-size 1..100')
    load_dotenv(ROOT / '.env')
    connection = get_database_connection()
    try:
        require_schema(connection)
        rows = connection.cursor().execute('''
            SELECT d.DocumentId,cur.CurrentVersion,v.Status,e.EndpointId
            FROM dbo.Documents d
            LEFT JOIN dbo.VDocumentCurrent cur ON cur.DocumentId=d.DocumentId
            LEFT JOIN dbo.DocumentVersions v ON v.DocumentId=d.DocumentId AND v.Version=cur.CurrentVersion
            LEFT JOIN dbo.SourceEndpoints e ON e.EndpointId=d.EndpointId
            ORDER BY d.DocumentId''').fetchall()
    finally:
        connection.close()
    ids = [int(r[0]) for r in rows if r[1] is not None and r[2] == 'active' and r[3] is not None]
    report = {'started_at': datetime.now(timezone.utc).isoformat(), 'total_documents': len(rows),
              'eligible_current_documents': len(ids), 'batch_size': args.batch_size,
              'workers': args.workers, 'input_policy': 'title and first 800 words',
              'review_status': 'automated predictions; human quality review pending',
              'ineligible_ids': [int(r[0]) for r in rows if int(r[0]) not in ids], 'records': []}
    checkpoint(args.output, report)
    started = time.monotonic()
    for offset in range(0, len(ids), args.batch_size):
        batch = ids[offset:offset + args.batch_size]
        print(f'Batch {offset // args.batch_size + 1}: {len(batch)} documents', flush=True)
        fatal = False
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures = {pool.submit(process, doc_id): doc_id for doc_id in batch}
            for future in as_completed(futures):
                doc_id = futures[future]
                try:
                    record = future.result()
                except Exception as error:
                    # Do not leak connection strings, API keys or document text into logs.
                    status_code = getattr(error, 'status_code', None)
                    record = {'document_id': doc_id, 'status': 'failed',
                              'error_type': type(error).__name__, 'http_status': status_code}
                    fatal = fatal or status_code in (401, 403)
                report['records'].append(record)
                report['elapsed_seconds'] = round(time.monotonic() - started, 1)
                checkpoint(args.output, report)
                print(f'{len(report["records"])}/{len(ids)} document {doc_id}: {record["status"]}', flush=True)
        if fatal:
            print('Stopped after authentication/permission failure. Rerun after fixing access.', flush=True)
            break
    counts = {}
    for record in report['records']:
        counts[record['status']] = counts.get(record['status'], 0) + 1
    report['counts'] = counts
    report['finished_at'] = datetime.now(timezone.utc).isoformat()
    report['complete'] = (len(report['records']) == len(ids) and not report['ineligible_ids']
                          and all(r['status'] in ('committed', 'already_current') for r in report['records']))
    checkpoint(args.output, report)
    print(json.dumps({'complete': report['complete'], 'counts': counts,
                      'elapsed_seconds': report['elapsed_seconds']}), flush=True)
    if not report['complete']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
