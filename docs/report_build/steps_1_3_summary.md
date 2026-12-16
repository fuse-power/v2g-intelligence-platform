# Steps 1–3 summary — gate before LaTeX (Step 4)

**For:** Frank / Sarvin review  
**Branch tip used:** `origin/dev` @ `52c05ae` (work branch `cursor/partner-report-steps-1-3-45e3`)  
**DB probe time:** 2026-12-15 ~22:50 America/Vancouver · Azure SQL `v2g-knowledge`  
**Do not start Step 4 (LaTeX)** until NEED gaps below are accepted or filled.

---

## What was delivered

| # | Deliverable | Path |
| --- | --- | --- |
| 1 | Repo findings (11 items: architecture → maintainer gaps) | `docs/report_build/repo_findings.md` |
| 2 | Reconciled source list CSV (+ markdown summary) | `docs/report_build/stats/reconciled_sources.csv`, `…/reconciled_sources_summary.md` |
| 3 | Read-only stats script | `docs/report_build/compute_stats.py` |
| 4 | Stats CSVs | `docs/report_build/stats/` |
| 5 | PDF figures | `report/figures/` (6 files) |
| — | Starter spreadsheet copy | `docs/report_build/V2G_Starter_Resource_List.xlsx` |

Reproduce:

```powershell
.\.venv\Scripts\python.exe -m pip install openpyxl matplotlib   # if needed
.\.venv\Scripts\python.exe docs/report_build/compute_stats.py
```

Requires local `.env` `DATABASE_CONNECTION_STRING` (never commit). Script rebuilds the ODBC string for Driver 17/18 reliability and runs **SELECT-only** queries.

---

## Headline stats (live Azure, this probe)

| Metric | Value |
| --- | ---: |
| Sources (registry) | 20 |
| Sources with ≥1 document | 16 |
| SourceEndpoints | 39 |
| Documents / current view | 417 / 417 |
| DocumentVersions | 424 |
| Chunks / Embeddings | 3185 / 3185 |
| Tags (category / topic) | 117 (10 / 107) |
| ClassificationJson non-null versions | 424 / 424 |
| AskInteraction / QuestionLog | 194 / 176 |

**Documents by ingestion method:** feed/json **224** · crawl/html **107** · feed/xml **33** · crawl/pdf **31** · manual-pdf **22** (but **2043** chunks).

**By jurisdiction (docs):** ca **261** · intl **59** · us-ca **58** · bc **39**.

**Starter-list reconciliation (49 sheet rows):** Used–automated **16** · Excluded **4** (BC-01, BC-02, BC-07, STD-01) · Reviewed–not used **29** · Used–manual-only **0** (manual-pdf content is hybrid under CA-04).

**Eval snapshot (Frank Q021–Q040, 2026-12-03, retrieval-only):** Hit@5 **0.800** · nDCG@5 **0.584** (rss **0.726** · manual_pdf **0.442**).

**Chunk / embed / RAG constants:** 500 / 100 tokens · `text-embedding-3-small` @ 1536 · top-50 → rerank keep-5 · date weight 0.2 (0.5 if year) · `MAX_PER_DOC=2` · answer `gpt-4o-mini`.

---

## Every `[NEED: …]` gap (explicit gate list)

Copy-paste checklist for Frank/Sarvin (**7 open** + 1 cleared). From `repo_findings.md`, input hunt, exploration follow-up, and Sarvin email.

1. **`[NEED: partner final report brief]`** — Exact text of the 11 investigation items was not in the Project store, repo, or Desktop Capstone folders. Findings used the assigned span “architecture through maintainer gaps” as 11 sections; confirm wording matches Sarvin’s brief.
2. **`[NEED: Sarvin requirements email]` — CLEARED** — Full text at `docs/report_build/sarvin-handover-requirements.md` (Library: `/cursor/stores/bc-3a4704b6-6834-4d68-b832-27f1da5676d3/docs/report_build/sarvin-handover-requirements.md`). Checklist mapping in that file.
3. **`[NEED: production ingest schedule / Azure Function or cron owner]`** — CLI ingest exists; no committed scheduler found this pass.
4. **`[NEED: re-run deadline probe on current MAX_PER_DOC=2]`** — Nov-19 diagnosis assumed single best-per-doc; code now allows 2 chunks/doc.
5. **`[NEED: single mapping table / which field Ask filters on in production (DocumentType vs Tags)]`** — Retrieval display categories vs Isaac `labels.json` enums diverge.
6. **`[NEED: latest full answer-eval artifact on current dev]`** — Frank JSON is `--skip-answers`; answer/citation/RAGAS null. Follow-up eval code landed on `dev` (PR #36) but no new scored answer artifact was located in `data/evaluation-results/`.
7. **`[NEED: which remote branches are fully abandoned vs still reference-only]`** — Several `origin/anahid/*`, `frank/*`, `isaac-*`, `codex/*`, `feature/*` remotes remain; merge status not fully audited branch-by-branch. Known concrete case: `origin/frank/task-1-and-5` still **~22 commits ahead of `dev`**; PR **#4 closed without merge** (superseded by later UI/schema path).
8. **`[NEED: HARD-001…015 / EVAL-006+ scored baseline]`** — `rag-deadline-eval-plan.md` HARD set + variant checklist still unchecked; Fuse template has EVAL-001…005 filled and EVAL-006…020 blank; no `followup_evaluation_results_*` files under `data/`.

### Cleared / not blocking (for awareness)

- **`[NEED: Sarvin requirements email]`** — CLEARED 2026-12-15; see `sarvin-handover-requirements.md`.
- Azure SQL access: **worked** after ODBC string rebuild (not a NEED).
- Week-1 spreadsheet: **found** and copied into `docs/report_build/`.
- Orphan source causes: grounded in prior probe + reconfirmed 0 docs (not NEED unless Sarvin wants different exclusion labels).

---

## Suggested review questions before Step 4

1. Are the four Excluded sources (BC-01/02/07, STD-01) the narrative Sarvin wants, or should any be “Reviewed – not used”?
2. Should CA-04’s heavy `manual-pdf` chunk mass be called out as “Used – manual download” in the prose even though the source also crawls?
3. Is Qdrant to be described as abandoned, or as a deferred option?
4. Which eval numbers are partner-facing: Frank Hit/nDCG only, Anahid slice, and/or a new full run?

---

## Absolute paths (this machine)

```
C:\Users\User\Documents\v2g-intelligence-platform\docs\report_build\repo_findings.md
C:\Users\User\Documents\v2g-intelligence-platform\docs\report_build\steps_1_3_summary.md
C:\Users\User\Documents\v2g-intelligence-platform\docs\report_build\compute_stats.py
C:\Users\User\Documents\v2g-intelligence-platform\docs\report_build\V2G_Starter_Resource_List.xlsx
C:\Users\User\Documents\v2g-intelligence-platform\docs\report_build\stats\reconciled_sources.csv
C:\Users\User\Documents\v2g-intelligence-platform\docs\report_build\stats\reconciled_sources_summary.md
C:\Users\User\Documents\v2g-intelligence-platform\docs\report_build\stats\table_counts.csv
C:\Users\User\Documents\v2g-intelligence-platform\docs\report_build\stats\sources.csv
C:\Users\User\Documents\v2g-intelligence-platform\docs\report_build\stats\endpoints.csv
C:\Users\User\Documents\v2g-intelligence-platform\docs\report_build\stats\endpoint_methods.csv
C:\Users\User\Documents\v2g-intelligence-platform\docs\report_build\stats\docs_by_jurisdiction.csv
C:\Users\User\Documents\v2g-intelligence-platform\docs\report_build\stats\docs_by_ingestion_method.csv
C:\Users\User\Documents\v2g-intelligence-platform\docs\report_build\stats\classification_summary.csv
C:\Users\User\Documents\v2g-intelligence-platform\docs\report_build\stats\run_metadata.json
C:\Users\User\Documents\v2g-intelligence-platform\report\figures\table_counts.pdf
C:\Users\User\Documents\v2g-intelligence-platform\report\figures\docs_per_source.pdf
C:\Users\User\Documents\v2g-intelligence-platform\report\figures\chunks_per_source.pdf
C:\Users\User\Documents\v2g-intelligence-platform\report\figures\docs_by_jurisdiction.pdf
C:\Users\User\Documents\v2g-intelligence-platform\report\figures\endpoint_methods.pdf
C:\Users\User\Documents\v2g-intelligence-platform\report\figures\docs_by_ingestion_method.pdf
```
