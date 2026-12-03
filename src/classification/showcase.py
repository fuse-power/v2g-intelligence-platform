"""Export read-only SQL evidence as an HTML page that can be shared without credentials."""
import html
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from src.database.connection import get_database_connection
from src.classification.service import ROOT, build_request


def main():
    c=get_database_connection()
    try:
        rows=c.cursor().execute("SELECT d.DocumentId,v.Version,d.Title,v.ClassificationJson,v.RawText FROM dbo.VDocumentCurrent d JOIN dbo.DocumentVersions v ON v.DocumentId=d.DocumentId AND v.Version=d.CurrentVersion WHERE v.Status='active' AND v.ClassificationJson IS NOT NULL ORDER BY d.DocumentId,v.Version").fetchall()
        counts=c.cursor().execute("SELECT (SELECT COUNT(*) FROM sys.tables WHERE is_ms_shipped=0),(SELECT COUNT(*) FROM dbo.Documents),(SELECT COUNT(*) FROM dbo.Chunks),(SELECT COUNT(*) FROM dbo.Embeddings),(SELECT COUNT(*) FROM dbo.DocumentVersionTags)").fetchone()
    finally:c.close()
    esc=lambda x:html.escape(str(x))
    body=[]
    categories=Counter()
    empty=0
    for doc_id,version,title,raw,raw_text in rows:
        record=json.loads(raw);r=record['result']
        excerpt=json.loads(build_request('document', {'title':title or '', 'raw_text':raw_text or '', 'inherited_categories':record.get('inherited_categories',[])})[1]['content'])['text']
        categories.update(r['categories'])
        empty += not r['categories'] and not r['tags']
        body.append(f'<tbody class="document" data-categories="{esc(" ".join(r["categories"]))}"><tr><td>{doc_id} / {version}</td><td>{esc(title)}</td><td>{esc(", ".join(r["categories"]) or "None supported")}</td><td>{esc(", ".join(r["tags"]) or "None supported")}</td><td>{esc(r["jurisdiction"])}</td></tr>')
        body.append(f'<tr><td colspan="5"><details><summary>Review text, rationale and SQL provenance for document {doc_id}</summary><p>{esc(r["rationale"])}</p><h3>Text supplied to the classifier (up to 800 words)</h3><pre>{esc(excerpt)}</pre><h3>Saved provenance</h3><pre>{esc(json.dumps(record,indent=2))}</pre></details></td></tr></tbody>')
    options=''.join(f'<option value="{esc(k)}">{esc(k)} ({v})</option>' for k,v in sorted(categories.items()))
    sections=[]
    for name,title in [('sql_retrieval_filtered.json','Live query with label filters'),('sql_retrieval_results.json','Live query with broader label fallback')]:
        path=ROOT/'data/classification_v1'/name
        if not path.exists():continue
        data=json.loads(path.read_text(encoding='utf-8'))
        entries=''.join(f'<li><b>Document {x["DocumentId"]}, chunk {x["ChunkId"]}: {esc(x["Title"])}</b><p>{esc(x["ChunkText"][:750])}</p><small>Cosine distance: {x["distance"]:.4f} (not a confidence score)</small></li>' for x in data['results'])
        sections.append(f'<h2>Saved retrieval example</h2><p>{esc(data["question"])}</p><p>Label fallback: {data["label_fallback_used"]}. Query run: {esc(data.get("query_prediction",{}).get("created_at","see saved result"))}</p><ol>{entries}</ol>')
    page=f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>V2G classification evidence</title>
<style>body{{font:18px/1.55 system-ui;margin:40px auto;max-width:1200px;padding:0 25px;color:#173044;background:#f6f9fb}}h1{{font-size:40px}}h2{{margin-top:42px}}table{{border-collapse:collapse;width:100%;background:white}}th,td{{padding:14px;border:1px solid #ccd9df;text-align:left;vertical-align:top}}pre{{white-space:pre-wrap;overflow-wrap:anywhere;font-size:14px}}li{{margin-bottom:28px}}small{{color:#516777}}</style>
<h1>V2G classification and SQL retrieval</h1><p>Evidence snapshot: {esc(datetime.now(timezone.utc).isoformat())}</p>
<p>Working LLM-based classifier using GPT-4o mini. This page displays saved SQL results and live retrieval evidence. It is a shareable snapshot, not a hosted application or a new model trained from scratch.</p>
<p>{counts[0]} tables · {counts[1]} documents · {counts[2]} chunks · {counts[3]} embeddings · {counts[4]} document-label links</p>
<h2>{len(rows)} / {counts[1]} documents have current saved classifications</h2><p>These are automated predictions for team review. {empty} documents have neither a supported category nor a topic tag. Empty labels are saved outcomes, not missing runs.</p>
<p><label>Search ID, title or label <input id="search" type="search" placeholder="e.g. demand_response" style="font:inherit;padding:8px;max-width:95%"></label></p><p><label>Category <select id="category" style="font:inherit;padding:8px;max-width:95%"><option value="">All categories</option>{options}</select></label> <span id="shown"></span></p>
<table><thead><tr><th>ID / version</th><th>Title</th><th>Categories</th><th>Topic tags</th><th>Jurisdiction</th></tr></thead>{''.join(body)}</table>
<h2>What changed</h2><p>Tags.LabelType separates category and topic labels. Category names use the category: prefix to avoid existing name collisions. SourceEndpoints.DefaultCategoryCodes supports approved defaults. DocumentVersions.ClassificationJson records provenance and classifier-owned links. No new tables were added.</p>
<h2>Scope and limitations</h2><p>{len(rows)} current active document versions have saved classifier results in this snapshot. The classifier uses the title and first 800 words, rather than every page of long documents. Saved predictions still require quality review. Endpoint defaults remain unconfirmed. Classification accuracy on unseen documents is not established. Retrieval uses current active document versions, publication-date bounds when supplied, and existing 1536-dimensional embeddings. It returns evidence chunks, not generated answers.</p>
{''.join(sections)}<h2>Inspect and reproduce</h2><p>Run sql/classification_inspect.sql in SSMS. Use the commands in CLASSIFICATION_README.md for live classification, search and refreshing this page. Team members need their own authorized credentials to run live calls.</p>
<script>const groups=[...document.querySelectorAll('tbody.document')];function filter(){{const q=document.getElementById('search').value.toLowerCase();const category=document.getElementById('category').value;let n=0;for(const g of groups){{const show=g.textContent.toLowerCase().includes(q)&&(!category||g.dataset.categories.split(' ').includes(category));g.hidden=!show;if(show)n++;}}document.getElementById('shown').textContent=n+' documents shown';}}document.getElementById('search').addEventListener('input',filter);document.getElementById('category').addEventListener('change',filter);filter();</script></html>'''
    target=ROOT/'reports/classification_sql_showcase.html'
    target.write_text(page,encoding='utf-8')
    print(target)


if __name__=='__main__':main()
