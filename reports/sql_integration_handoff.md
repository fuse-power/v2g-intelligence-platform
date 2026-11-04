# SQL classification and retrieval handoff

The user authorized the existing-table reuse approach. The migration is now applied to v2g-knowledge. No new tables were created. This supersedes earlier reports that described SQL writeback as blocked.

## Changes

- Tags.LabelType: category or topic, default topic for all existing labels. Category label text uses category:CODE to avoid the existing case-insensitive procurement tag collision. Existing topic IDs and source suggestions are unchanged. Canonical topic codes reuse existing names when equal after case/space normalization, otherwise receive new rows. Broad legacy synonyms are not silently merged.
- SourceEndpoints.DefaultCategoryCodes: nullable JSON category array. NULL means unconfirmed, [] means deliberately no defaults. All existing endpoints remain NULL. Python validates codes against the ten allowed values. The SQL constraint validates array shape, not taxonomy membership.
- DocumentVersions.ClassificationJson: latest classification result, model, hashes, timestamp, defaults status, and ownership of links. No confidence score is invented. Prior run files remain local; SQL holds the latest run, not a complete run-history archive.
- DocumentVersionTags: existing columns reused for both category and topic links. Writeback preserves unrelated links, replaces its own prior links, refuses stale inputs and commits atomically per document. Use a dedicated non-autocommit connection. External tools should not claim ownership of the same links while this classifier manages them.

Any external query that treats all Tags rows as topic tags must now add LabelType='topic'. The inspected repository and SQL modules contained no existing tag-reader implementation to update. Other teammates' code outside this checkout must be reviewed by them. The migration seeds label rows but does not label every document automatically.

## Evidence

The initial three real current documents (52, 309, 19) were read from SQL, classified live, and committed. A later batch added 20, 21 and 28, bringing the November 4 snapshot to six classified versions. Saved result: data/classification_v1/sql_classification_results.json. Document 52 returned REGULATORY_PROCEEDINGS with demand_response, v2g_bidirectional and managed_smart_charging. Document 309 returned FUNDING_INCENTIVES with commercialization_innovation. Document 19 returned no supported labels and still has saved provenance.

Two live questions ran through query classification, text-embedding-3-small (1536 dimensions), SQL filters and exact cosine search over existing Embeddings/Chunks. One matched category filters; one used broader label fallback. Both returned five chunks. Evidence: sql_retrieval_filtered.json and sql_retrieval_results.json. Live database checks also verified idempotent repeat writes, preservation of unrelated manual tags, rollback restoration, stale-input rejection, current-version retrieval and uncertainty fallback.

## Demonstration commands

Run from the CAPTSTONE project root in the VS Code terminal with .venv active.

Read-only refresh of the shareable evidence page:

```powershell
python -m src.classification.showcase
```

Open reports/classification_sql_showcase.html in a browser. Share this HTML file for a credential-free snapshot. It does not refresh itself. No hosted service is deployed.

Live classification (paid API calls and SQL writes to the listed documents):

```powershell
python -m src.classification.sql_pipeline classify --document-ids 52 309 19 --output data/classification_v1/sql_classification_results.json
```

Live retrieval (query classification plus embedding API call; SQL read only):

```powershell
python -m src.classification.sql_pipeline retrieve --question "What regulatory proceedings discuss demand response and bidirectional charging in California?" --output data/classification_v1/sql_retrieval_filtered.json
```

For historical cutoff/range requests, supply --date-from and/or --date-to in YYYY-MM-DD format. The code refuses unresolved required bounds. These filter publication dates among current active versions; they do not reconstruct historical snapshots.

Software tests, no network:

```powershell
python -m unittest tests.classification.test_specification tests.classification.test_llm_integration tests.classification.test_single_review tests.classification.test_sql_pipeline -v
```

Earlier opt-in live SQL checks passed with test changes rolled back. These checks depend on local seeded evidence and are not part of the portable 21-test suite.

## Retrieval limitations

Label filters match any requested category and any requested topic within each group. If nothing matches, retrieval relaxes category/topic filters but retains location/date constraints. Callers can pass uncertain=True to bypass labels. Sources explicitly tagged secondary sort after others; an unmarked source is not verified as primary. Latest sorts publication date first. Exact cosine distances are not confidence values.

Only six document versions are classified, so filtered search has limited coverage and can omit relevant unclassified documents even when some matches exist. Classify the rest of the corpus in an agreed batch before claiming full category-search coverage. A full RAG answer-generation layer, hosted UI, comprehensive quality evaluation, and automated ingestion-to-classification scheduling are not included.

## Rollback

The initial two unsuccessful migration attempts rolled back fully (timestamp requirement and existing procurement name collision). The successful additive migration is sql/classification_reuse_up.sql. Before migration, original label IDs and version links were backed up locally in data/classification_v1/sql_backup_before_reuse.json; this is a label backup, not a full database backup.

sql/classification_reuse_down.sql provides an administrator-reviewed schema rollback. It deliberately refuses to run while classifications, defaults, or category references remain. Export current evidence and agree data cleanup before attempting rollback. It has not been applied. Document content, chunks and embeddings are never deleted by these scripts.

## Accurate meeting statement

We built and demonstrated an LLM-based multilabel document and query classifier using GPT-4o mini, transactional Azure SQL writeback, and classification-aware vector retrieval. We did not train a new foundation model. Accuracy on unseen documents remains unestablished. Instructors can inspect saved SQL labels, provenance, and returned evidence, and run the commands with authorized access.

References: https://learn.microsoft.com/en-us/sql/t-sql/functions/vector-distance-transact-sql?view=sql-server-ver17 and https://developers.openai.com/api/docs/guides/embeddings .
