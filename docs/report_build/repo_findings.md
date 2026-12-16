# Partner final report — repo findings (Steps 1–3)

**Checkout:** `fuse-power/v2g-intelligence-platform` · branch `cursor/partner-report-steps-1-3-45e3` (from `origin/dev` @ `52c05ae`)  
**Live DB probe:** Azure SQL `v2g-knowledge` on `fusev2gcapstone-sql` · read-only · **2026-12-15 ~22:50 America/Vancouver** (`docs/report_build/stats/run_metadata.json`)  
**Starter list:** `docs/report_build/V2G_Starter_Resource_List.xlsx` (copy of Week-1 sheet; 49 sources)  
**Stats script:** `docs/report_build/compute_stats.py` → CSVs under `docs/report_build/stats/` · figures under `report/figures/`

Investigation items below follow the brief span **architecture → maintainer gaps** (11 sections). Exact partner-brief wording was not found in repo/store; see `[NEED: partner final report brief]`.

Every factual claim cites code, config, commit, spreadsheet, or a live SQL CSV. Unknowns use `[NEED: …]`.

---

## 1. Architecture

**What ships:** a Python monorepo with ingestion → Azure SQL TimelyRAG store → chunk/embed → vector retrieval + temporal rerank → cited answer → Streamlit UI, deployed on Render Docker.

| Stage | Location | Evidence |
| --- | --- | --- |
| Ingestion | `src/ingestion/` (`rss_reader.py`, `crawler.py`, `endpoint_crawler.py`, `pdf_*`) | `README.md` RSS / PDF Blob sections; `python -m src.ingestion` runs RSS only (`src/ingestion/__main__.py`) |
| Store | Azure SQL `v2g-knowledge` via `src/database/connection.py` | Live counts in `stats/table_counts.csv` |
| Chunk / embed | `src/rag/chunking.py`, `src/embeddings/embeddings.py` | Chunk 500 / overlap 100; model `text-embedding-3-small` @ 1536 dims |
| RAG | `src/rag/retrieval.py` | `TOP_K=50`, `KEEP=5`, `DATE_WEIGHT=0.2` / `0.5` with year, `MAX_PER_DOC=2`, answer `gpt-4o-mini` |
| Classification | `src/classification/` + `config/classification_v1/labels.json` | Labels JSON; SQL pipeline `sql_pipeline.py` |
| Evaluation | `src/evaluation/` | `README.md`; runner `run.py` / `run_followup.py` |
| UI | `src/ui/Dashboard.py` + pages | Ask / Sources / Documents |
| Deploy | `Dockerfile`, `render.yaml` | ODBC 18; secrets `sync: false` |

**Dual backends:** Streamlit may use Azure **or** SQLite mock (`src/ui/connection.py`, `docs/HANDOVER.md`). Ingestion/RAG scripts use Azure / local SQL Server (`src/database/connection.py`), **not** the SQLite mock.

```
Public sources → SourceEndpoints (feed|crawl|manual*) → Documents → DocumentVersions
       → Chunks → Embeddings (Azure VECTOR)
Ask: embed Q → VECTOR_DISTANCE top-50 → temporal rerank → gpt-4o-mini + citations
```

---

## 2. Data model / schema (TimelyRAG)

**Canonical live docs:** `docs/schema/overview.md`, `timelyrag-erd-live.mmd` / `.pdf`, `ssms-erd-audit.md` (audit dated **2026-11-22**; row counts refreshed **2026-12-15** below).

**Live spine (endpoint-centric):**  
`Jurisdictions` / `SourceCategories` → `Sources` → `SourceEndpoints` → `Documents` → `DocumentVersions` → `Chunks` → `Embeddings`  
plus `Tags` / `DocumentVersionTags`, `DocumentChangeEvents`, view `VDocumentCurrent`, Ask logs `AskInteraction` + `QuestionLog`.

**Live row counts (2026-12-15):** Sources **20** · Endpoints **39** · Documents **417** · Versions **424** · Chunks **3185** · Embeddings **3185** · Tags **117** · AskInteraction **194** · QuestionLog **176** · `VDocumentCurrent` **417** (`stats/table_counts.csv`).

**Drift vs midterm Schema v3 / SQLite mock** (`docs/schema/ssms-erd-audit.md`, `docs/HANDOVER.md`):

- Documents FK **only** `EndpointId` (no live `SourceId` / `JurisdictionId` columns).
- `Embeddings.Embedding` is an in-DB **`vector`** column (not external Qdrant point id).
- `DocumentVersions.ClassificationJson` present; **424/424** non-null on this probe (`stats/classification_summary.csv`).
- PascalCase live names vs snake_case midterm DDL / SQLite mock.
- Ask logging tables sit **beside** the TimelyRAG spine (no FKs into docs/chunks).

---

## 3. Source corpus & starter-list reconciliation

**Starter sheet:** 49 sources (`Source List`); governance sheet says MVP ~6–10, not “ingest everything” (`docs/report_build/V2G_Starter_Resource_List.xlsx`; store summary `docs/starter-resources.md`).

**Live registry:** 20 `dbo.Sources` rows — all map to Rank 0/1 IDs on the sheet (`stats/sources.csv`).

**Reconciled CSV:** `docs/report_build/stats/reconciled_sources.csv` (+ `reconciled_sources_summary.md`).

| Status | Count | Notes |
| --- | ---: | --- |
| Used – automated ingestion | 16 | Have documents; methods include feed and/or crawl (some hybrid with manual-pdf) |
| Used – manual download | 0 | No source is *only* manual endpoints with docs; manual-pdf docs sit under CA-04 hybrid |
| Excluded | 4 | BC-01, BC-02, BC-07, STD-01 — registered, 0 docs (policy / blocked / inactive) |
| Reviewed – not used | 29 | On starter list; no `dbo.Sources` row |

**Orphans (0 docs):** documented in store `internal/orphan-sources-no-docs.md` (2026-12-03); reconfirmed 0 docs on this probe.

**Corpus skew:** CA-04 alone has **2400 / 3185** chunks; **22** `manual-pdf` docs hold **2043** chunks (`stats/docs_by_ingestion_method.csv`, `stats/sources.csv`).

**Repo `config/sources.yaml`:** still a single Example Source placeholder — **not** the live catalogue.

---

## 4. Ingestion pipeline

| Method | Endpoints (active/inactive) | Documents | Chunks | Code |
| --- | --- | ---: | ---: | --- |
| `crawl` / html | 21 / 2 | 107 | 410 | `src/ingestion/crawler.py`, `endpoint_crawler.py` |
| `crawl` / pdf | 4 / 1 | 31 | 475 | PDF crawler path |
| `feed` / json | 1 / 0 | 224 | 224 | Canada.ca-style JSON in `rss_reader.py` |
| `feed` / xml | 4 / 0 | 33 | 33 | RSS/Atom via `feedparser` |
| `manual-pdf` / pdf | 1 / 0 | 22 | 2043 | Manual PDF ingest + blob (`pdf_reader.py`, `pdf_blob_uploader.py`) |
| `manual_upload` / pdf | 5 / 0 | **0** | 0 | Endpoints exist; no documents attached on this probe |

Evidence: `stats/endpoint_methods.csv`, `stats/docs_by_ingestion_method.csv`, `stats/endpoints.csv`.

**Scheduling / orchestration:** `[NEED: production ingest schedule / Azure Function or cron owner]` — repo has CLI entrypoints but no committed scheduler definition found in this pass.

**Blob storage:** `AZURE_STORAGE_CONNECTION_STRING` + container `manual-documents` (`README.md`, `render.yaml`).

---

## 5. Chunking

| Parameter | Value | Evidence |
| --- | --- | --- |
| Splitter | LlamaIndex `SentenceSplitter` | `src/rag/chunking.py` |
| `CHUNK_SIZE` | **500** tokens | constant in `chunking.py` |
| `CHUNK_OVERLAP` | **100** tokens | same |
| Skip rule | Versions that already have chunks | `SELECT_VERSIONS` left join |
| Hash | SHA-256 of UTF-8 `ChunkText` | `make_chunks` |
| Live rows | **3185** chunks | `stats/table_counts.csv` |

CLI: `python -m src.rag.chunking [--local-db] [--dry-run]`.

---

## 6. Embeddings / vector storage

| Parameter | Value | Evidence |
| --- | --- | --- |
| Model | `text-embedding-3-small` | `src/embeddings/embeddings.py`, `src/rag/retrieval.py` |
| Dimensions | **1536** | `EMBEDDING_DIMENSIONS` |
| Batch size | 100 | `BATCH_SIZE` |
| Storage | Azure SQL `dbo.Embeddings.Embedding` (`VECTOR(1536)`) | insert SQL in `embeddings.py`; retrieval `VECTOR_DISTANCE('cosine', …)` |
| Live rows | **3185** (= chunk count) | `stats/table_counts.csv` |

**Not used in production path:** external Qdrant. Midterm DDL/docs mentioned Qdrant-style `embedding_id` (`docs/schema/archive/schema-v3-*.md`); live design stores vectors in SQL. Proposal/context still mention Qdrant free tier as planning envelope (`docs/project-context.md`) — treated as **abandoned / superseded** for the live stack (see §10).

---

## 7. Retrieval / TimelyRAG temporal ranking

Pipeline (`src/rag/retrieval.py`, `src/evaluation/README.md`):

1. Optional conversation rewrite (`src/rag/conversation.py`).
2. Embed question → `VECTOR_DISTANCE` cosine → top **`TOP_K=50`**.
3. Optional category filter (`USE_CATEGORY_FILTER`, `MIN_FILTERED=15`, `CATEGORIES` list of human-readable types).
4. Rerank:  
   `Score = (1 - date_weight) * (1 - Distance) + date_weight * recency(PublishedAt)`  
   - `DATE_WEIGHT = 0.2`  
   - `DATE_WEIGHT_WITH_YEAR = 0.5` if a four-digit year appears  
   - `RECENCY_DECAY_DAYS = 365`; `MISSING_RECENCY = 0.5` when `PublishedAt` is NULL  
5. Cap **`MAX_PER_DOC = 2`**, keep **`KEEP = 5`**.
6. Answer with **`gpt-4o-mini`**, temperature **0**, inline `[n]` citations.

**Known failure mode (grounded diagnosis):** NorthX “when is the deadline?” follow-up — deadline chunks present in top-50 but dropped from top-5 by per-document cap + NULL publish dates + year-weighted recency (`docs/rag-deadline-eval-plan.md`, `internal/rag-deadline-eval-evidence.md`, live run **2026-11-19**). Note: that diagnosis described best-per-doc keeping **one** chunk; **current** code uses `MAX_PER_DOC = 2` — `[NEED: re-run deadline probe on current MAX_PER_DOC=2]`.

---

## 8. Classification

| Piece | Evidence |
| --- | --- |
| Label config | `config/classification_v1/labels.json` — 10 categories (e.g. `FUNDING_INCENTIVES`) + topic tags |
| Live tags | **10** `category` + **107** `topic` = **117** (`stats/classification_summary.csv`) |
| Persist | `DocumentVersions.ClassificationJson` — **424/424** non-null on probe |
| SQL / migrate | `src/classification/sql_pipeline.py`, `sql/classification_reuse_up.sql` (referenced by pipeline) |
| UI | Neutral “content” labels after Isaac-key rename (`src/ui/classification_labels.py`; recent `dev` merge `fcaa048` / PR #35) |

**Taxonomy tension:** retrieval `CATEGORIES` in `retrieval.py` use display strings (“Funding and Incentives”, …) while Isaac config uses `POLICY_LEGISLATION`-style enums — `[NEED: single mapping table / which field Ask filters on in production (DocumentType vs Tags)]`. Ownership notes in store: `internal/sandeep-vs-isaac-classification-ownership.md`.

---

## 9. Evaluation

| Artifact | What it shows |
| --- | --- |
| Framework | `src/evaluation/` — uses production `search` / `rerank` / optional `answer` (`README.md`) |
| Dataset | `src/evaluation/datasets/generated_questions.json` (100 Qs historically; file-level `verified: false` / `pending_review` per Anahid note) |
| Anahid Q001–Q020 | Store `docs/anahid-eval-q1-20.md` — per-question `verified: true`; categories rss / manual_pdf / crawl_html / crawl_pdf |
| Frank Q021–Q040 | Store `docs/frank-eval-metrics-q21-40.md` + local `data/evaluation-results/evaluation_results_20261203T115734880915Z.json` |
| Frank retrieval scores (2026-12-03, `--skip-answers`) | Overall Hit@5 **0.800**, nDCG@5 **0.584**; rss nDCG **0.726**; manual_pdf nDCG **0.442** |
| Follow-ups | `run_followup.py`, `datasets/followup_questions.json`; recent `dev` commits `d4b5ae1` / `0099be0` / merge PR #36 |
| Deadline plan | `docs/rag-deadline-eval-plan.md` |

Answer/RAGAS fields in the Frank JSON are **null** (retrieval-only run). Full answer+citation eval across all 40/100 questions: `[NEED: latest full answer-eval artifact on current dev]`.

---

## 10. Abandoned / superseded approaches

Grounded in code comments, archive docs, branches, and deploy notes — not speculation.

| Approach | Evidence | Status |
| --- | --- | --- |
| **Qdrant as primary vector store** | Midterm DDL `embedding_id` / archive schema docs; proposal budget line in `project-context.md` | Superseded by Azure SQL `VECTOR` column in live path |
| **Streamlit Community Cloud as primary host** | `docs/streamlit-cloud.md`; README warns ODBC often missing | Superseded by **Render Docker** (`render.yaml`, `docs/render.md`) for Azure SQL |
| **SQLite mock as “production TimelyRAG”** | `src/database/data/v2g.sqlite3`; handover warns mock ≠ live | Local demo only; 0 chunks/embeddings historically for Ask |
| **`v2g-knowledge-v3` DB** | Preferences + handover audit | Treated redundant unless Sarvin says otherwise |
| **Ingest-everything starter list** | Governance sheet + `starter-resources.md` | Explicit non-goal; 29 sheet sources never registered |
| **Auto-crawl BC Bid / ISO normative text** | Orphan note; Frank Rank-1 playbook | Policy-excluded / blocked |
| **Remote branches not on `dev` tip** | `origin/anahid/blob_storage`, `anahid/rss_reader`, `anahid/evaluation`, `anahid/eval-with-filtering`, `codex/classification-sql-integration`, `feature/v2g-document-classification-2026`, `frank/demo-rag`, `frank/task-1-and-5`, `isaac-kwarteng-addo`, `sandeep` | Historical / partial; much landed via merges — `[NEED: which remote branches are fully abandoned vs still reference-only]` |
| **`frank/task-1-and-5` stale UI/schema** | Store audits: ~**22** commits not in `dev`; GitHub PR **#4 closed unmerged** | Superseded by multipage Streamlit + live schema path on `dev` |
| **Legacy `crawler.py` SQLite path** | `src/ingestion/crawler.py` hardcodes `v2g-v2.sqlite3` / snake_case | Not the Azure `document_repository` path; treat as leftover |
| **HARD / spreadsheet eval baseline** | `docs/rag-deadline-eval-plan.md` checklist unchecked; EVAL-006…020 blank in template | `[NEED: HARD-001…015 / EVAL-006+ scored baseline]` |

---

## 11. Maintainer gaps

| Gap | Evidence | Risk |
| --- | --- | --- |
| Secrets only in `.env` / Render dashboard | `docs/HANDOVER.md`; `.env` gitignored | New maintainers need credential handoff; never commit |
| Azure firewall / ODBC string fragility | First connect timed out; rebuilt Driver 18 string succeeded | Documented in `compute_stats.connect()` rebuild logic |
| Schema docs vs live counts drift | Audit 2026-11-22 vs probe 2026-12-15 (AskInteraction 55→194, Tags 113→117, ClassificationJson 414→424, …) | Docs go stale quickly |
| Sources KPI vs registry | Dashboard counts sources **with docs** (16) vs Sources page **20** (`internal/sources-vs-dashboard-count.md`) | Partner confusion |
| Orphan publishers | BC-01/02/07, STD-01 | Registry overstates usable corpus |
| Chunk mass concentration | CA-04 / manual-pdf | Retrieval bias toward VGIC PDFs |
| Category string mismatch | `retrieval.CATEGORIES` vs `labels.json` enums | Filter bugs / silent misses |
| Ingest schedule undocumented | No cron/Function found this pass | Corpus freshness unknown |
| Python version skew | Devcontainer 3.11 vs Docker / `.python-version` 3.12 (`HANDOVER.md`) | Env surprise |
| Partner requirements email | Saved `docs/report_build/sarvin-handover-requirements.md` | **CLEARED** |
| Exact 11-item brief text | Not located in store/repo | `[NEED: partner final report brief]` |
| HARD / Fuse template eval rows | Plan checklist + EVAL-006…020 empty | `[NEED: HARD-001…015 / EVAL-006+ scored baseline]` |

**Cross-check:** exploration brief (code citations, no live re-count) at Project store `internal/partner-report-grounded-findings-brief.md`. Live counts in this folder’s `stats/` supersede that brief’s “NEED newer than 2026-11-22 audit” note.

---

## Inputs checklist

| Input | Status |
| --- | --- |
| Week-1 spreadsheet | Found (repo + store + Desktop); copied to `docs/report_build/` |
| Azure SQL read-only | Connected; CSVs/figures produced |
| Sarvin / TimelyRAG requirements email | **CLEARED** — `docs/report_build/sarvin-handover-requirements.md` |
| Eval outputs | Store markdown + local `data/evaluation-results/*` used |
| Abandoned approaches | Git remotes + archive docs + handover notes |

---

## Related artifacts produced this pass

- `docs/report_build/compute_stats.py`
- `docs/report_build/stats/*.csv` (+ summary markdown + `run_metadata.json`)
- `report/figures/*.pdf` (6 figures)
- `docs/report_build/steps_1_3_summary.md` (gate for Step 4)
