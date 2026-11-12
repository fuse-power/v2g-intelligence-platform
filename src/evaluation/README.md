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
  normally, 50% when a four-digit year is in the question), keeps the best
  chunk per document, and returns five results.
- `answer` gives those numbered source chunks to the existing `gpt-4o-mini`
  answer model, requires inline citations, and returns the answer with only
  the sources it cited.

1. `generate_dataset.py` extracts page text and PDF metadata from the three
   files in `data/eval-pdf`, then asks the configured OpenAI model for concise
   question/reference-answer pairs. Page numbers and short source quotes are
   checked against the extracted pages.
2. The generated JSON records document/version IDs, publication/effective/
   ingestion dates where known, page citations, reasoning, and whether an
   insufficient-information answer is expected. Every generated dataset and
   question starts as `pending_review`, with `verified: false`. Generation
   never approves data; team review is required before evaluation as truth.
3. `run.py` retrieves and reranks the existing chunks, optionally obtains the
   assistant answer, and computes retrieval, temporal, and citation results.
   The evaluator uses version-preserving reranking and effective-date filtering
   only for evaluation. The RAG production defaults remain unchanged.
4. Results include summary metrics, question-category groups, and detailed
   per-question retrieval, temporal, citation, answer, and context data. They
   are written to JSON and CSV.

## Metrics

- **Recall@5**: unique relevant document IDs found in the first five
  document-level results divided by all relevant document IDs.
- **Precision@5**: relevant document IDs among the first five unique
  document-level results divided by five. A short or empty list is not padded
  with hits.
- **nDCG@5**: binary relevance discounted by rank and normalized by the ideal
  ranking. Multiple relevant documents are supported; repeated versions of a
  single document do not count as additional retrieval hits.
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
- **Faithfulness, Answer Relevancy, Answer Correctness**: optional RAGAS
  metrics. They evaluate the answer and retrieved context produced by the
  existing RAG pipeline; they do not generate a replacement answer.

Questions expecting insufficient information have
`expected_response_type: "insufficient_information"` and a reference answer
that says the supplied sources do not contain the answer. Keep those examples
in the dataset to measure whether the assistant abstains instead of guessing.

## Generate a draft dataset

Install the project's dependencies, configure `OPENAI_API_KEY` in `.env`, then
run from the repository root in PowerShell:

```powershell
python -m src.evaluation.generate_dataset `
  --output src/evaluation/datasets/generated_questions.json `
  --model gpt-5.2
```

The model is configurable with `--model` or `EVAL_LLM_MODEL`. The default is
`gpt-5.2`; the existing `OPENAI_API_KEY` is used. PDF text is extracted with
`pypdf`, including per-page text and available PDF metadata. Scanned-only PDFs
without selectable text fail explicitly rather than silently losing page
citations.

Generated document IDs default to stable local IDs derived from the PDF
filenames. To compare with documents already in the RAG database, create a JSON
mapping keyed by exact PDF filename and pass `--document-map`. Example:

```json
{
  "policy.pdf": {
    "document_id": 123,
    "version_id": 2,
    "version": 2,
    "published_at": "2025-03-01",
    "effective_from": "2025-04-01",
    "effective_to": null,
    "ingested_at": "2025-03-05"
  }
}
```

PDF metadata creation/modification timestamps are stored as metadata and are
not mislabeled as publication dates. The mapping is the place to supply
production IDs and dates when known. Review the generated questions, quotes,
answers, and IDs with the team; only after review should the dataset and each
approved question be marked `verified: true` and used as a reviewed dataset.

## Run the experiment

The runner expects the reviewed JSON dataset's `questions` array to contain
`question`, `category`, `relevant_documents` (or
`supporting_document_ids`), and optionally `requested_date`,
`expected_response_type`, and `reference_answer`. Configure the normal RAG
environment (`DATABASE_CONNECTION_STRING` and `OPENAI_API_KEY`) and run:

```powershell
python -m src.evaluation.run `
  --dataset src/evaluation/datasets/approved.json `
  --local-db `
  --output-dir data/evaluation-results
```

Use `--local-db` when your local SQL Server contains the same `Chunks` and
`Embeddings` used by the experiment. Without it, the runner connects to the
remote `DATABASE_CONNECTION_STRING`.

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
python -m pip install "ragas>=0.2,<0.3"
python -m src.evaluation.run `
  --dataset src/evaluation/datasets/approved.json `
  --answer-evaluator ragas
```

The optional adapter computes Faithfulness, Answer Relevancy, and Answer
Correctness from existing answers, retrieved contexts, and reviewed reference
answers. RAGAS is intentionally not a required project dependency.

Output files:

- `evaluation_results.json`: overall metrics, category aggregates, and full
  per-question details, including the question, reference answer and expected
  source citations, actual answer and cited sources, retrieved context,
  retrieval/version/citation metrics, and optional RAGAS answer scores.
- `evaluation_results.csv`: one row per question, with nested details encoded
  as JSON cells.

The default run computes retrieval, temporal/version, and citation metrics.
Faithfulness, Answer Relevancy, and Answer Correctness are only populated when
`--answer-evaluator ragas` is selected; they are not silently approximated by
the deterministic metrics.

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
