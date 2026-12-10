# RAG evaluation

This package evaluates the existing RAG assistant without introducing a second
retrieval or answer-generation pipeline. Retrieval runs through
`src.rag.retrieval.search` and `rerank`; optional answer evaluation uses the
existing `answer` function and its retrieved chunk context.

## Architecture

### Existing RAG pipeline

- Ingestion stores each source as a document plus a `DocumentVersions` row,
  retaining publication, effective-validity, and retrieval/ingestion dates.
- `src.rag.chunking` splits raw text into 500-token chunks with 100-token
  overlap. `src.embeddings.embeddings` embeds chunks with
  `text-embedding-3-small` and stores vectors in SQL Server.
- `src.rag.retrieval.search` embeds a question and retrieves the 50 nearest
  chunks using SQL Server cosine distance.
- `rerank` blends similarity with publication-date recency (20% recency
  normally, 50% when a four-digit year is in the question), and keeps at most
  two chunks per document. Evaluation can additionally filter by effective
  date and preserve distinct versions within that same per-document limit;
  production defaults remain unchanged.
- `answer` gives those numbered source chunks to the existing `gpt-4o-mini`
  answer model, requires inline citations, and returns the answer with only
  the sources it cited.

1. `generate_dataset.py` reads `RawText` and document/version metadata directly
   from Azure SQL. It creates five questions per ingestion type: RSS, manual
   PDF, crawled HTML, and crawled PDF.
2. The generated JSON stays compact: question, reference answer, requested
   date when applicable, expected document/version, and verification state.
   The dataset and every question start unverified. Generation never approves
   data; team review is required before evaluation as truth.
3. `run.py` follows the production category-filter path: classify the question,
   search the matching categories, and retry without a category filter when
   fewer than 15 candidates are returned. Both searches retrieve up to 50
   chunks before reranking to five. Evaluation additionally preserves version
   diversity and filters by effective date; production defaults remain unchanged.
4. Results include summary metrics, question-category groups, and detailed
   per-question retrieval, temporal, citation, answer, and context data. They
   are written to JSON and CSV.

## Metrics

- **Recall@5**: unique relevant document IDs found in the first five
  document-level results divided by all relevant document IDs.
- **Hit Rate@5 (Success@5)**: whether at least one expected document appears
  in the first five unique document-level results. For questions with one
  expected document, this equals Recall@5; for multi-document questions, it
  reports any-hit success while Recall@5 measures source coverage.
- **Precision@5**: relevant document IDs among the first five unique
  document-level results divided by five. A short or empty list is not padded
  with hits.
- **Precision@1**: whether the first unique retrieved document is relevant,
  averaged across questions. With one expected document per question, it shows
  how often that source is ranked first; Precision@5 remains unchanged.
- **nDCG@5**: relevance discounted by rank and normalized by the ideal ranking.
  When expected versions are present, only the matching document/version pair
  is relevant; this makes nDCG sensitive to date-scoped version selection.
  Recall@5 and Precision@5 remain document-level metrics.
- **Correct-Version Accuracy**: fraction of expected document-version pairs
  retrieved correctly. For comparison questions, every expected version must
  be retrieved; partial version coverage contributes a partial score.
- **Valid-for-Requested-Date Accuracy**: fraction of relevant documents with a
  retrieved version whose `ValidFrom <= requested date < ValidTo` (an open
  `ValidTo` is unbounded). `PublishedAt`, `RetrievedAt`, and effective dates
  are preserved and evaluated separately; publication or ingestion dates do
  not substitute for effective validity.
- **Citation validation**: checks whether cited document/version IDs appear
  among retrieved documents and whether cited document IDs match expected
  sources. Missing and unexpected sources are reported. Citation existence is
  not evidence that the cited text supports the answer.
- **Faithfulness, Answer Relevancy, Answer Correctness, Context Precision,
  Context Recall**: optional RAGAS metrics. They evaluate generated answers and
  retrieved contexts against the question and reference answer; they do not
  generate a replacement answer. Context Precision measures whether relevant
  contexts rank highly, while Context Recall measures how much of the reference
  answer is supported by the retrieved contexts.

Questions expecting insufficient information have
`expected_response_type: "insufficient_information"` and a reference answer
that says the supplied sources do not contain the answer. Keep those examples
in the dataset to measure whether the assistant abstains instead of guessing.

## Generate a draft dataset

Configure Azure `DATABASE_CONNECTION_STRING` and `OPENAI_API_KEY` in `.env`,
then run from the repository root in PowerShell:

```powershell
python -m src.evaluation.generate_dataset `
  --output src/evaluation/datasets/generated_questions.json
```

The generator connects to Azure SQL (it has no local database option), reads
the four source groups by `IngestionMethod` and `ContentType`, and writes
exactly 20 draft questions. It uses each question's Azure `DocumentId` and
version as its expected source. It creates date-scoped questions only when the
date provenance is usable: RSS publication dates and crawled-PDF version
validity can be tested, but manual-PDF dates imported from a metadata workbook
are excluded as placeholders. Crawled HTML currently has no validity dates in
the database, so those questions cannot be evaluated for effective-date
filtering.

The model is configurable with `--model` or `EVAL_LLM_MODEL`; the default is
`gpt-5.2`. Generated data is always pending review and unverified. Review the
questions and answers against Azure `RawText`, then mark the dataset and every
question `verified: true` before reporting evaluation scores. The previous
local-PDF generator remains available as `generate_pdf_dataset.py`.

To append 40 additional questions that each require evidence from two or three
related active documents, run:

```powershell
python -m src.evaluation.generate_multidoc_dataset `
  --dataset src/evaluation/datasets/generated_questions.json
```

This creates 10 questions per ingestion type and appends them without replacing
the existing questions. Each new question stores all expected source IDs and
versions in its `relevant_documents` array. The questions remain unverified
until reviewers confirm that every listed source contributes to the reference
answer.

## Run the experiment

The runner expects the reviewed JSON dataset's `questions` array to contain
`question`, `category`, `relevant_documents` (or
`supporting_document_ids`), and optionally `requested_date`,
`expected_response_type`, and `reference_answer`. Configure the normal RAG
environment (`DATABASE_CONNECTION_STRING` and `OPENAI_API_KEY`) and run:

```powershell
python -m src.evaluation.run `
  --dataset src/evaluation/datasets/approved.json `
  --output-dir data/evaluation-results
```

The runner connects to Azure SQL by default. `--local-db` is only for an
explicit local run with matching `Chunks` and `Embeddings`.

The runner refuses datasets unless the dataset and each question have
`verified: true`. `--allow-unreviewed` is available only for explicit smoke
tests; do not use those results as ground truth.

Use `--skip-answers` to run retrieval, temporal, and version metrics without
calling the answer model. Otherwise the runner reuses the RAG assistant's
answer and retrieved chunks. A question with no explicit requested date is
evaluated against today's date, except a comparative question, which retains
all retrieved versions.

To additionally score answer quality, install a compatible RAGAS 0.2.x
environment and configure the RAGAS judge model, then run:

```powershell
python -m pip install "ragas>=0.2,<0.3" "langchain-community>=0.3.27,<0.4"
python -m src.evaluation.run `
  --dataset src/evaluation/datasets/approved.json `
  --answer-evaluator ragas
```

The LangChain community upper bound keeps RAGAS 0.2.x's legacy Vertex AI import
available; newer 0.4.x releases remove that import path.

The optional adapter computes Faithfulness, Answer Relevancy, Answer
Correctness, Context Precision, and Context Recall from existing answers,
retrieved contexts, and reference answers. RAGAS is intentionally not a
required project dependency.

Output files use a UTC timestamp so each run is preserved:

- `evaluation_results_YYYYMMDDTHHMMSSffffffZ.json`: overall metrics, category aggregates, and full
  per-question details. Overall and category aggregates appear before the
  question records. Each record places `expected_answer` beside
  `actual_answer`, lists actual citations and expected sources, and shows
  ranked retrieved chunks with similarity and rerank scores. Per-question
  scores are grouped under `metrics`.
- `evaluation_results_YYYYMMDDTHHMMSSffffffZ.csv`: one row per question, with nested details encoded
  as JSON cells.

`expected_response_type` is `answer` when the question should be answerable from
the corpus, or `insufficient_information` when the assistant should abstain.
Retrieved `rank` is the final reranked position; `similarity_score` is
`1 - cosine distance`, and `rerank_score` includes the configured recency
weight.

The default run computes retrieval, temporal/version, and citation metrics.
RAGAS answer and context metrics are only populated when
`--answer-evaluator ragas` is selected; they are not silently approximated by
the deterministic metrics.

## Follow-up evaluation

Follow-up cases use a separate dataset and runner; the standard evaluation
runner and `approved.json` are unchanged. Each case contains the prior
`conversation_history`, a `follow_up_question`, an
`expected_standalone_question` for reviewer comparison, and the same expected
answer/source fields used by the standard evaluation dataset. The follow-up
runner rewrites the question using the conversation helper, then passes that
standalone question through the existing retrieval, answer, citation, and
optional RAGAS evaluation.

The new dataset at `src/evaluation/datasets/followup_questions.json` is a draft
and must be reviewed before it is treated as ground truth. Run it with:

```powershell
python -m src.evaluation.run_followup `
  --dataset src/evaluation/datasets/followup_questions.json `
  --output-dir data/evaluation-results/followups
```

The runner writes separate `followup_evaluation_results_*.json` and CSV files.
It requires the dataset and each case to be marked `verified: true`, unless
`--allow-unreviewed` is used for an explicit smoke test. `--skip-answers`,
`--answer-evaluator ragas`, and `--local-db` behave like their standard-runner
counterparts.

## Synthetic version fixtures

`fixtures/synthetic_v2g_policy_v1.md` through `_v3.md` are fictional documents
with successive publication/effective/superseded dates, funding changes, and
eligibility changes. They are separate from `data/pdfs` and production source
documents. `fixtures/synthetic_test_dataset.json` contains current, historical,
and comparison cases. `tests/evaluation/test_metrics.py` uses mocked retrieval
rows from these version intervals to test version-aware reranking without a
database or live LLM.

Run the focused tests from the repository root:

```powershell
python -m unittest discover -s tests/evaluation -v
```
