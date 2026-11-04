"""Live SQL classification and vector retrieval. Migration and writes are explicit commands."""
import argparse
import json
import math
import os
import re
from datetime import date, datetime, timezone
from pathlib import Path
from src.database.connection import get_database_connection
from src.classification.service import ROOT, LABELS, classify, validate_result
from src.classification.persist import require_schema, read_document, write_document_classification


def save(path, value):
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,indent=2,ensure_ascii=False,default=str),encoding='utf-8')


def migrate(connection):
    backup=ROOT/'data/classification_v1/sql_backup_before_reuse.json'
    if not backup.exists():
        save(backup,{'created_at':datetime.now(timezone.utc).isoformat(),
                     'tags':[list(r) for r in connection.cursor().execute('SELECT TagId,Tag FROM dbo.Tags').fetchall()],
                     'links':[list(r) for r in connection.cursor().execute('SELECT DocumentId,Version,TagId FROM dbo.DocumentVersionTags').fetchall()]})
    try:
        for batch in re.split(r'^GO\s*$',(ROOT/'sql/classification_reuse_up.sql').read_text(),flags=re.M):
            if batch.strip(): connection.cursor().execute(batch)
        cur=connection.cursor()
        rows=cur.execute('SELECT Tag,LabelType FROM dbo.Tags WITH (UPDLOCK,HOLDLOCK)').fetchall()
        normalize=lambda x:'_'.join(x.strip().casefold().split())
        existing={normalize(r[0]):r[1] for r in rows}
        for field,kind in [('categories','category'),('tags','topic')]:
            for label in LABELS[field]:
                label = 'category:' + label if kind == 'category' else label
                key=normalize(label)
                if key in existing:
                    if existing[key]!=kind: raise ValueError(f'Conflicting label type: {label}')
                else:
                    cur.execute('INSERT INTO dbo.Tags (Tag,LabelType,CreatedAt) VALUES (?,?,SYSUTCDATETIME())',(label,kind))
                    existing[key]=kind
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    return {'migration':'classification_reuse','status':'applied','backup':str(backup)}


def validate_dates(intent,date_from=None,date_to=None):
    for value in (date_from,date_to):
        if value is not None: date.fromisoformat(value)
    if date_from and date_to and date_from>date_to: raise ValueError('Date bounds reversed')
    if intent=='as_of' and not date_to: raise ValueError('as_of requires --date-to YYYY-MM-DD')
    if intent=='range' and not (date_from or date_to): raise ValueError('range requires explicit date bounds')


def search_sql(result,*,top_k=5,date_from=None,date_to=None,filters=True):
    result=validate_result(result)
    validate_dates(result['time_intent'],date_from,date_to)
    if not isinstance(top_k,int) or not 1<=top_k<=50: raise ValueError('top_k must be 1..50')
    clauses=["v.Status='active'","e.Model=?",'e.Dimensions=1536','e.Embedding IS NOT NULL']
    params=['text-embedding-3-small']
    for field,kind in [('categories','category'),('tags','topic')]:
        if filters and result[field]:
            clauses.append("""EXISTS (SELECT 1 FROM dbo.DocumentVersionTags l JOIN dbo.Tags t ON t.TagId=l.TagId
                WHERE l.DocumentId=d.DocumentId AND l.Version=d.CurrentVersion AND t.LabelType=?
                AND LOWER(REPLACE(t.Tag,' ','_')) IN (SELECT LOWER(value) FROM OPENJSON(?)))""")
            values = ['category:' + x for x in result[field]] if kind == 'category' else result[field]
            params.extend([kind,json.dumps(values)])
    if result['jurisdiction']:
        clauses.append("(COALESCE(JSON_VALUE(v.ClassificationJson,'$.result.jurisdiction'),j.JurisdictionCode)=? OR (JSON_VALUE(v.ClassificationJson,'$.result.jurisdiction') IS NULL AND j.Name=?))")
        params.extend([result['jurisdiction']]*2)
    if date_from: clauses.append('v.PublishedAt>=CAST(? AS date)'); params.append(date_from)
    if date_to: clauses.append('v.PublishedAt<DATEADD(day,1,CAST(? AS date))'); params.append(date_to)
    order='v.PublishedAt DESC, IsSecondary, distance, c.ChunkId' if result['time_intent']=='latest' else 'IsSecondary, distance, c.ChunkId'
    sql=f"""DECLARE @query vector(1536)=CAST(CAST(? AS nvarchar(max)) AS vector(1536));
        SELECT TOP ({top_k}) d.DocumentId,d.CurrentVersion,d.Title,d.CanonicalUrl,c.ChunkId,c.ChunkText,
          VECTOR_DISTANCE('cosine',e.Embedding,@query) AS distance,v.PublishedAt,
          CASE WHEN EXISTS (SELECT 1 FROM dbo.SourceSuggestedTags st JOIN dbo.Tags t ON t.TagId=st.TagId
            WHERE st.SourceId=d.SourceId AND t.Tag='secondary' AND t.LabelType='topic') THEN 1 ELSE 0 END AS IsSecondary
        FROM dbo.VDocumentCurrent d
        JOIN dbo.DocumentVersions v ON v.DocumentId=d.DocumentId AND v.Version=d.CurrentVersion
        JOIN dbo.Chunks c ON c.DocumentId=d.DocumentId AND c.DocVersion=d.CurrentVersion
        JOIN dbo.Embeddings e ON e.ChunkId=c.ChunkId
        LEFT JOIN dbo.Jurisdictions j ON j.JurisdictionId=d.JurisdictionId
        WHERE {' AND '.join(clauses)} ORDER BY {order}"""
    return sql,params


def retrieve(connection,question,result,*,vector=None,top_k=5,date_from=None,date_to=None,uncertain=False):
    require_schema(connection)
    validate_dates(result['time_intent'],date_from,date_to)
    if vector is None:
        from dotenv import load_dotenv
        from openai import OpenAI
        load_dotenv(ROOT/'.env')
        client=OpenAI(api_key=os.environ.get('OPENAI_API_KEY'),base_url=os.environ.get('OPENAI_BASE_URL','https://api.openai.com/v1'),timeout=45,max_retries=1)
        vector=client.embeddings.create(model='text-embedding-3-small',input=question,dimensions=1536).data[0].embedding
    if len(vector)!=1536 or not all(math.isfinite(x) for x in vector): raise ValueError('Expected finite 1536-dimensional vector')
    for filtered in ((False,) if uncertain else (True,False)):
        sql,params=search_sql(result,top_k=top_k,date_from=date_from,date_to=date_to,filters=filtered)
        cur=connection.cursor()
        rows=cur.execute(sql,(json.dumps(vector),*params)).fetchall()
        columns=[d[0] for d in cur.description]
        if rows or not filtered:
            return {'method':'Azure SQL cosine vector search','embedding_model':'text-embedding-3-small',
                    'classification':result,'label_fallback_used':not filtered,
                    'uncertain':uncertain,
                    'date_from':date_from,'date_to':date_to,
                    'results':[dict(zip(columns,r)) for r in rows]}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='command',required=True)
    sub.add_parser('migrate')
    doc=sub.add_parser('classify')
    doc.add_argument('--document-ids',type=int,nargs='+',required=True)
    doc.add_argument('--output',type=Path,required=True)
    search=sub.add_parser('retrieve')
    search.add_argument('--question',required=True)
    search.add_argument('--date-from')
    search.add_argument('--date-to')
    search.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    c=get_database_connection()
    try:
        if args.command=='migrate': print(json.dumps(migrate(c))); return
        require_schema(c)
        if args.command=='classify':
            outputs=[]
            for doc_id in args.document_ids:
                item=read_document(c,doc_id)
                c.rollback()
                prediction=classify('document',item)
                stored=write_document_classification(c,doc_id,item['version'],prediction['result'],envelope=prediction)
                outputs.append(stored)
                save(args.output,outputs)
                print('Committed',stored['id'],stored['result']['categories'],stored['result']['tags'])
        else:
            prediction=classify('query',{'id':'sql-query','question':args.question})
            found=retrieve(c,args.question,prediction['result'],date_from=args.date_from,date_to=args.date_to)
            save(args.output,{'question':args.question,'query_prediction':prediction,**found})
            print('Retrieved',len(found['results']),'chunks; label fallback:',found['label_fallback_used'])
    finally: c.close()


if __name__=='__main__': main()
