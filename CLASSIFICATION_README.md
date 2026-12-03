# V2G document and query classification

This component classifies documents and questions with GPT-4o mini, validates the output, saves document labels in Azure SQL, and uses labels to filter vector retrieval. It uses an existing LLM; it does not train a new foundation model.

## Which application do I use?

| Tool | Purpose | Your action |
|---|---|---|
| Azure SQL Database | Shared cloud storage for documents, versions, labels, chunks and embeddings | Obtain authorized database access |
| SQL Server Management Studio (SSMS) | Desktop client for querying and inspecting Azure SQL | Inspect saved labels and run read-only SQL |
| Visual Studio Code (VS Code) | Code editor with an integrated terminal | Run the Python classifier here |
| OpenAI API | Runs GPT-4o mini classification and query embeddings | Configure an authorized key locally |
| PowerPoint / browser | Present slides / view an HTML evidence snapshot | Demonstrate saved evidence without credentials |

SSMS and VS Code are different clients. Closing SSMS does not stop the Python classifier. A shared database does not automatically distribute Python code, dependencies, or API credentials. VS Code is not the separate Visual Studio product.

## Verified status on November 4, 2026

- Azure SQL snapshot: 414 documents, 1,014 chunks, 1,014 embeddings and 13 user tables.
- All 414 current documents have saved classifications verified against SQL provenance and expected label links. 408 were newly classified and six earlier results retained. Zero missing or stale classifications. 117 empty category/tag results are completed predictions for review. Input: title plus first 800 words. 82 documents exceed 800 words; 135 have fewer than 50 words. Coverage is complete for the audited snapshot, but accuracy and endpoint defaults await team review. An empty label array still has saved classification provenance.
- Query and document inference, SQL writeback and classification-aware vector retrieval have run live. Two retrieval examples returned five chunks each, one with label filters and one with broader fallback.
- The targeted suite has 26 automated tests. Mocked API tests check integration behavior; they do not measure model accuracy.
- One assisted human-reviewed development document improved from 0/1 to 1/1 category exact match after prompt revision. This is not an unseen accuracy estimate. Larger reviewed evaluation remains necessary.
- Endpoint defaults are unconfirmed. Predictions are not all reviewed: document 28's POLICY_LEGISLATION assignment should be checked against the short text, and document 20's empty categories against the funding definition.
- No hosted UI, automatic ingestion scheduling, or RAG answer generation is included. The HTML report is a static snapshot.

## Team installation on Windows

Use a separate clone if you already have unrelated changes. Obtain the classification branch from the PR, then open the repository folder in VS Code.

```powershell
git clone --branch codex/classification-sql-integration https://github.com/fuse-power/v2g-intelligence-platform.git
cd v2g-intelligence-platform
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Copy the example only on a fresh clone; do not overwrite an existing configured `.env`. Set `OPENAI_API_KEY` and `DATABASE_CONNECTION_STRING` in your local `.env`. Use the database administrator's authorized connection details. The shared database is `v2g-knowledge` on `fusev2gcapstone-sql.database.windows.net`. Keep passwords and API keys out of Git, screenshots and chat. The ODBC driver named in the connection string must be installed (the example specifies Driver 17). Azure firewall/private-network rules must allow your connection. Python 3.10+ is required by the repository's type syntax.

In VS Code, select the `.venv` interpreter. The commands below explicitly use that interpreter and do not depend on terminal activation. Run them from the repository root in the bottom Terminal panel, not in an editor tab or the top file-search box.

The shared database already has the classification migration. Do not reapply schema changes for a demonstration. For a separate copy of the project database, an administrator must inspect `sql/classification_reuse_up.sql` and the existing schema first. This is an additive migration, not a complete database creation script. The migration command also seeds canonical label rows:

```powershell
.\.venv\Scripts\python.exe -m src.classification.sql_pipeline migrate
```

## Run classification

First use the synthetic example to test classification without changing SQL (a paid API call):

```powershell
.\.venv\Scripts\python.exe -m src.classification.run --task document --input examples/classification_v1/document_sample.json --output data/classification_v1/sample_result.json
Get-Content data/classification_v1/sample_result.json
```

Append `--prepare-only` to prepare messages without calling the API. This creates requests, not predictions. The input sample is synthetic, not an evaluation reference.

Classify actual shared SQL documents and save results to SQL and a local JSON file:

```powershell
.\.venv\Scripts\python.exe -m src.classification.sql_pipeline classify --document-ids 20 21 28 --output data/classification_v1/my_batch_results.json
Get-Content data/classification_v1/my_batch_results.json
```

Replace the IDs with the documents you intend to classify. Each document triggers a paid API call and an individual SQL transaction. `Committed d20v1` means document ID 20, version 1 was saved. It does not mean 20 documents. Earlier successful documents remain committed if a later item fails. Reruns can change predictions and replace classifier-owned links, so coordinate shared batches with the team.

## Classify or resume the entire current corpus

```powershell
.\.venv\Scripts\python.exe -m src.classification.bulk --batch-size 50 --workers 4 --output data/classification_v1/full_corpus_run.json
```

This makes paid API calls and commits results to shared SQL. It checks all current documents and skips saved results only when their identity, input hash, prompt hash/version, model and valid output match. Each worker has its own SQL connection. The run records progress after every document and continues past individual failures. Rerun to resume incomplete work. Empty text is reported instead of being sent to the LLM. Unconfirmed endpoint defaults stay unset.

Read-only completion audit:

```powershell
.\.venv\Scripts\python.exe -m src.classification.audit --output data/classification_v1/full_corpus_audit.json
```

The audit checks current coverage, input/prompt provenance and the presence of predicted SQL label links. It measures execution and persistence completeness, not classification accuracy. The HTML evidence page includes searchable results and the supplied excerpt for team review.

## Retrieve evidence

```powershell
.\.venv\Scripts\python.exe -m src.classification.sql_pipeline retrieve --question "What regulatory proceedings discuss demand response and bidirectional charging in California?" --output data/classification_v1/sql_retrieval_filtered.json
Get-Content data/classification_v1/sql_retrieval_filtered.json
```

This classifies the question, embeds it with `text-embedding-3-small` at 1,536 dimensions, and reads current active SQL chunks. It makes API calls but does not write document labels. Date-bounded questions require explicit `--date-from` and/or `--date-to` values in YYYY-MM-DD. Dates filter publication dates; they do not reconstruct historical document versions.

Label matching is OR within categories and OR within topics, with AND between those groups. When no result matches, the code broadens category/topic filters while retaining jurisdiction/date constraints. The Python interface also supports `uncertain=True`. Partial corpus classification can omit relevant unclassified documents even when filtered matches exist. Cosine distance is not model confidence.

## Inspect and present

In SSMS, select `v2g-knowledge` and execute `sql/classification_inspect.sql`. In VS Code, refresh the saved evidence page with:

```powershell
.\.venv\Scripts\python.exe -m src.classification.showcase
```

Open `reports/classification_sql_showcase.html` in a browser. Recipients can view the shared HTML without API/SQL access, but the page does not run classification. Refresh it to obtain a new snapshot. Stored retrieval examples appear only when their local result files exist.

For prompt engineering, use Ctrl+P in VS Code, type `config/classification_v1/document_system_v1.txt`, and press Enter. Explain the task, ten category definitions, exclusions, examples and JSON contract. Then open `tag_definitions_v1_1.txt` and `query_system_v1.txt`. The file name remains v1, while the recorded document prompt version is v1.3-draft and query version v1.2-draft. Content hashes identify the exact prompt/input.

## SQL storage and compatibility

No new tables were created. Three columns were added:

- `Tags.LabelType`: separates category and topic labels. Categories use `category:CODE` to avoid legacy name collisions. Existing broad synonyms are not silently merged.
- `SourceEndpoints.DefaultCategoryCodes`: nullable JSON array. NULL means unconfirmed; [] means confirmed with no defaults. SQL classification reads these endpoint values instead of treating source-type suggestions as approved.
- `DocumentVersions.ClassificationJson`: latest output, model, hashes, time, defaults status and link ownership. SQL does not retain a full run history.

`DocumentVersionTags` links both types to DocumentId and Version. Writeback rejects stale inputs and preserves unrelated links, replacing only its recorded ownership. Teammates who query every Tags row as a topic must filter `LabelType='topic'`. Review any external tag readers before merging. Do not edit links owned by the classifier concurrently. The guarded down migration is for administrator review and has not been applied.

## Validation and evaluation

Offline software checks:

```powershell
.\.venv\Scripts\python.exe -m unittest tests.classification.test_specification tests.classification.test_llm_integration tests.classification.test_single_review tests.classification.test_sql_pipeline tests.classification.test_bulk -v
```

Live inference can vary, including at temperature zero. Schema validity proves the format, not semantic correctness. The classifier reads the title and at most the first 800 whitespace-delimited words, so later evidence can be missed. Allowed labels can be multiple or empty. Review category/tag relevance, jurisdiction and time intent against the actual supplied excerpt.

`src.classification.evaluate` computes multilabel precision, recall, F1 and exact match against reviewed answers. Default mode requires two adjudicated reviewers. `--single-reviewer` explicitly permits one completed named review and marks results preliminary. Do not use model predictions as gold labels. Use a broader held-out reviewed set before reporting general accuracy.

## Code map

| File | Responsibility |
|---|---|
| `service.py` | Prompt assembly, bounded text, LLM call, strict output validation |
| `run.py` | File-based preparation and live classification |
| `persist.py` | SQL reading, mapping and atomic writeback |
| `sql_pipeline.py` | Migration, SQL classification and vector retrieval commands |
| `retrieval.py` | Classification-to-filter planning |
| `evaluate.py` / `baseline.py` | Reviewed metrics and comparison baseline |
| `bulk.py` / `audit.py` | Resumable corpus processing and read-only completion checks |
| `showcase.py` | Read-only HTML evidence export |

All Python files above are in `src/classification`. The runnable classifier is the submitted work. The slide deck explains it, the HTML shows saved evidence, and the tests check implementation behavior.
