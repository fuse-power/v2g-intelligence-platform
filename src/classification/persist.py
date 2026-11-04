"""Transactional version-label writeback with classification provenance."""
import hashlib
import json
from src.classification.service import LABELS, build_request, canonical, validate_result


class SchemaMappingRequired(RuntimeError):
    pass


def require_schema(connection):
    if connection is None:
        raise SchemaMappingRequired('Apply sql/classification_reuse_up.sql first')
    row = connection.cursor().execute("SELECT COL_LENGTH('dbo.Tags','LabelType'), COL_LENGTH('dbo.SourceEndpoints','DefaultCategoryCodes'), COL_LENGTH('dbo.DocumentVersions','ClassificationJson')").fetchone()
    if any(x is None for x in row):
        raise SchemaMappingRequired('Apply sql/classification_reuse_up.sql first')


def read_document(connection, document_id, *, lock=False):
    hint = 'WITH (UPDLOCK,HOLDLOCK)' if lock else ''
    row = connection.cursor().execute(f"""
        SELECT d.CurrentVersion,d.Title,v.RawText,e.DefaultCategoryCodes,v.ClassificationJson
        FROM dbo.VDocumentCurrent d
        JOIN dbo.DocumentVersions v {hint} ON v.DocumentId=d.DocumentId AND v.Version=d.CurrentVersion
        JOIN dbo.SourceEndpoints e ON e.EndpointId=d.EndpointId
        WHERE d.DocumentId=? AND v.Status='active'
    """, (document_id,)).fetchone()
    if row is None: raise ValueError('Active current document not found')
    defaults = json.loads(row[3]) if row[3] is not None else []
    if not isinstance(defaults, list): raise ValueError('Endpoint defaults must be a category array')
    defaults = list(dict.fromkeys(canonical(x, LABELS['categories']) for x in defaults))
    return {'id': f'd{document_id}v{row[0]}', 'document_id': document_id,
            'version': int(row[0]), 'title': row[1] or '', 'raw_text': row[2] or '',
            'inherited_categories': defaults, 'defaults_confirmed': row[3] is not None,
            'previous_classification': json.loads(row[4]) if row[4] else None}


def input_hash(item):
    return hashlib.sha256(build_request('document', item)[1]['content'].encode()).hexdigest()


def label_ids(cursor, result):
    rows = cursor.execute('SELECT TagId,Tag,LabelType FROM dbo.Tags').fetchall()
    normalize = lambda x: '_'.join(x.strip().casefold().split())
    lookup = {(r[2], normalize(r[1])): int(r[0]) for r in rows}
    ids = []
    for field, kind in [('categories','category'), ('tags','topic')]:
        for label in result[field]:
            key = (kind, normalize('category:' + label if kind == 'category' else label))
            if key not in lookup: raise SchemaMappingRequired(f'Missing canonical label mapping: {label}')
            ids.append(lookup[key])
    return list(dict.fromkeys(ids))


def write_document_classification(connection, document_id, version, result, *, envelope=None, commit=True):
    """Dedicated non-autocommit connection. Replace only classifier-owned links."""
    result = validate_result(result)
    require_schema(connection)
    if getattr(connection, 'autocommit', False): raise ValueError('Writeback requires autocommit=False')
    if not envelope or envelope.get('task') != 'document': raise ValueError('Document provenance envelope required')
    try:
        item = read_document(connection, document_id, lock=True)
        if item['version'] != version or envelope.get('id') != item['id'] or envelope.get('input_sha256') != input_hash(item):
            raise ValueError('Stale document version, text, title or endpoint defaults; classify again')
        cursor = connection.cursor()
        desired = set(label_ids(cursor, result))
        previous = item['previous_classification'] or {}
        owned = set(previous.get('owned_tag_ids', [])) if previous.get('writer') == 'v2g-classifier' else set()
        for tag_id in owned - desired:
            cursor.execute('DELETE FROM dbo.DocumentVersionTags WHERE DocumentId=? AND Version=? AND TagId=?', (document_id, version, tag_id))
        existing = {int(r[0]) for r in cursor.execute('SELECT TagId FROM dbo.DocumentVersionTags WHERE DocumentId=? AND Version=?', (document_id,version)).fetchall()}
        inserted = desired - existing
        for tag_id in sorted(inserted):
            cursor.execute('INSERT INTO dbo.DocumentVersionTags (DocumentId,Version,TagId) VALUES (?,?,?)', (document_id,version,tag_id))
        record = {**envelope, 'result':result, 'writer':'v2g-classifier',
                  'owned_tag_ids':sorted((owned & desired) | inserted),
                  'defaults_confirmed':item['defaults_confirmed'], 'inherited_categories':item['inherited_categories']}
        cursor.execute('UPDATE dbo.DocumentVersions SET ClassificationJson=? WHERE DocumentId=? AND Version=?', (json.dumps(record),document_id,version))
        if commit: connection.commit()
        return record
    except Exception:
        connection.rollback()
        raise
