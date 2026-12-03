# SSMS / Azure SQL vs TimelyRAG ERD audit

**Database:** `v2g-knowledge` (Azure SQL)  
**Branch context:** `dev` (docs under `docs/schema/`)  
**Audited:** 2026-11-22 (live `INFORMATION_SCHEMA` / `sys.*`; no secrets recorded)  
**Live ERD (canonical):** [`timelyrag-erd-live.mmd`](./timelyrag-erd-live.mmd) · [`timelyrag-erd-live.pdf`](./timelyrag-erd-live.pdf) · [`overview.md`](./overview.md)  
**Midterm ERD baseline (archive):** [`archive/erd-schema-midterm.png`](./archive/erd-schema-midterm.png) · [`archive/schema-v3-tables-and-columns.md`](./archive/schema-v3-tables-and-columns.md) · [`archive/schema-v3-rationale.md`](./archive/schema-v3-rationale.md)  
**Repo DDL baseline:** `dev` → `src/database/schema/ddl-v3-timelyrag.sqlserver.sql`  
**Classification alters (branch):** `origin/codex/classification-sql-integration` → `sql/classification_reuse_up.sql`

---

## Verdict

**Midterm ERD outdated; live redraw done.** Canonical diagram is
[`timelyrag-erd-live.mmd`](./timelyrag-erd-live.mmd) (PDF export alongside).
Keep this audit as the drift checklist vs the midterm archive — do not treat
[`archive/erd-schema-midterm.*`](./archive/) as current.

Live Azure has **structural** drift from the midterm TimelyRAG ERD (Documents
key shape, in-DB vector column, classification/fetch columns) **plus** two Ask
logging tables outside the midterm model. The table below is what the live
Mermaid already reflects (or must keep reflecting on future edits).

| Change class | Live ERD status | What the live diagram covers |
| --- | --- | --- |
| Ask logging | Present | `AskInteraction`, `QuestionLog` (side lane, no FKs into docs) |
| Classification | Present | `Tags.LabelType`; `DocumentVersions.ClassificationJson`; `SourceEndpoints.DefaultCategoryCodes` |
| Embeddings | Present | `Embeddings.Embedding` (`vector`) alongside `EmbeddingId` |
| Documents topology | Present | `EndpointId` only → `SourceEndpoints` → `Sources` (matches live `VDocumentCurrent`) |
| Endpoint ops | Present | `LastFetchedAt`, `LastFetchIsSuccessful`, `LastFetchError` |
| Naming | Present | Live **PascalCase** `dbo.*` names (see diagram vs SQL map) |
| Column renames / nullability | Present / annotate | `Chunks.ChunkText`; `PublishedAt` nullable; check-value notes as needed |

---

## 1. Live `dbo` inventory

### Tables (14)

| Table | Approx rows | Midterm ERD entity | Status vs midterm ERD |
| --- | --- | --- | --- |
| `Jurisdictions` | 4 | jurisdictions | Present |
| `SourceCategories` | 15 | source_categories | Present |
| `Tags` | 113 | tags | Present **+** `LabelType` |
| `Sources` | 20 | sources | Present |
| `SourceEndpoints` | 39 | source_endpoints | Present **+** fetch + category cols |
| `SourceSuggestedTags` | 97 | source_suggested_tags | Present |
| `Documents` | 417 | documents | Present; **missing** `SourceId` / `JurisdictionId` |
| `DocumentVersions` | 424 | document_versions | Present **+** `ClassificationJson`; `PublishedAt` NULL |
| `DocumentVersionTags` | 655 | document_version_tags | Present |
| `DocumentChangeEvents` | 317 | document_change_events | Present |
| `Chunks` | 3185 | chunks | Present; text col = `ChunkText` |
| `Embeddings` | 3185 | embeddings | Present **+** `Embedding` vector |
| `AskInteraction` | 55 | — | **NEW** (not on midterm ERD) |
| `QuestionLog` | 26 | — | **NEW** (not on midterm ERD) |

### Views (1)

| View | Rows | Midterm | Notes |
| --- | --- | --- | --- |
| `VDocumentCurrent` | 417 | `v_document_current` | Present (PascalCase). Joins `Documents` → active `DocumentVersions` → `SourceEndpoints` → `Sources` (jurisdiction/source come from `Sources`, not from `Documents` columns). |

No other `dbo` views. No dedicated blob-metadata table (path only on `Documents.BlobStoragePath`).

---

## 2. Entity map (midterm → live)

| Midterm / docs name | Live Azure object | Match notes |
| --- | --- | --- |
| Jurisdiction / `jurisdictions` | `dbo.Jurisdictions` | OK |
| `source_categories` | `dbo.SourceCategories` | OK |
| Source / `sources` | `dbo.Sources` | OK |
| SourceEndpoint / `source_endpoints` | `dbo.SourceEndpoints` | Extra operational + classification helper columns |
| Document / `documents` | `dbo.Documents` | No `SourceId` / `JurisdictionId` columns; FK only to `SourceEndpoints` |
| DocumentVersion / `document_versions` | `dbo.DocumentVersions` | Extra `ClassificationJson`; `PublishedAt` nullable |
| tags / categories | `dbo.Tags` (+ `LabelType` = `topic`\|`category`) | Categories are tag rows (`LabelType='category'`: **10**; topics: **107**), not a separate category table |
| `source_suggested_tags` | `dbo.SourceSuggestedTags` | OK |
| `document_version_tags` | `dbo.DocumentVersionTags` | OK |
| DocumentChangeEvent | `dbo.DocumentChangeEvents` | OK |
| Chunk | `dbo.Chunks` | `ChunkText` not `Text`/`text` |
| Embedding | `dbo.Embeddings` | Has live `vector` column `Embedding` (all 3185 rows populated) |
| VDocumentCurrent | `dbo.VDocumentCurrent` | OK; not drawn as a box on midterm PNG |
| AskInteraction | `dbo.AskInteraction` | Outside midterm ERD; UI/eval logging |
| QuestionLog | `dbo.QuestionLog` | Outside midterm ERD; Ask rewrite log (`RewrittenQuestion`) |

---

## 3. NEW or missing vs midterm ERD

### NEW in live DB (not on midterm ERD diagram)

1. **`AskInteraction`** — session/turn Q&A log (`Id`, `SessionId`, `Turn`, `Question`, `Answer`, `Citations`, `Model`, `CreatedAt`). Created/used from `src/ui/ask_logging.py`.
2. **`QuestionLog`** — Ask log with `RewrittenQuestion` (`Id`, `SessionId`, `Turn`, `Question`, `RewrittenQuestion`, `Answer`, `Citations`, `Model`, `CreatedAt`). From `src/rag/retrieval.py`. Dual-write with AskInteraction on the current Ask UI path.
3. **Classification extensions** (locked labels / ClassificationJson applied live):
   - `Tags.LabelType` (`topic`\|`category`)
   - `DocumentVersions.ClassificationJson` (JSON; **414** versions non-null)
   - `SourceEndpoints.DefaultCategoryCodes` (JSON array)
4. **`Embeddings.Embedding`** — Azure SQL `vector` column (native vectors; midterm ERD only showed `embedding_id` / external point id).
5. **Endpoint fetch telemetry:** `LastFetchedAt`, `LastFetchIsSuccessful`, `LastFetchError`.

### Missing / weakened vs midterm ERD (expected on diagram, different live)

| Midterm expectation | Live finding |
| --- | --- |
| `documents.source_id` FK → sources | **Column absent**; source via `EndpointId` |
| `documents.jurisdiction_id` FK → jurisdictions | **Column absent**; jurisdiction via Sources through endpoint |
| `document_versions` self-FK on supersedes | `SupersedesVersion` column exists; **no FK** constraint |
| Separate blob metadata entity | **None** — only `Documents.BlobStoragePath` (**53** docs non-empty) |
| Snake_case names | Live is **PascalCase** |

Nothing from the core TimelyRAG shelf is entirely absent as a *table* (lookups → sources/endpoints → documents/versions → change events → chunks/embeddings → current view all exist).

---

## 4. Core column drift (live vs midterm docs / SQL Server DDL)

Naming note: midterm docs/DDL use snake_case; live Azure uses PascalCase. Compared by semantic column.

### `Documents`

| Topic | Midterm / DDL | Live |
| --- | --- | --- |
| Publisher / source FKs | `source_id`, `jurisdiction_id`, `endpoint_id` | **`EndpointId` only** (no SourceId / JurisdictionId) |
| Blob | `blob_storage_path` nullable | `BlobStoragePath` nullable — OK |
| Types | article/news/event/policy | Same check — OK |

**Structural:** redraw Documents relationships around endpoint-only ownership.

### `DocumentVersions`

| Column | Midterm / DDL | Live |
| --- | --- | --- |
| `PublishedAt` | Docs allow NULL; original SQL Server DDL `NOT NULL` | **`YES` (nullable)** — matches V2G-1 alter + observed NULL publish dates (**111** null versions) |
| `ValidFrom` / `ValidTo` | nullable | nullable — OK |
| `ClassificationConfidence` | optional | present — OK |
| `ClassificationJson` | not in midterm ERD | **present** (+ ISJSON check) |
| `SupersedesVersion` | self-FK in DDL | column present; **FK missing** |

### `Chunks`

| Midterm | Live |
| --- | --- |
| `text` | **`ChunkText`** |

### `Embeddings`

| Midterm | Live |
| --- | --- |
| `(chunk_id, model)`, `embedding_id`, `dimensions`, `created_at` | Same + **`Embedding` vector** (nullable in catalog; all rows populated) |

### `SourceEndpoints`

| Midterm | Live |
| --- | --- |
| method `feed`\|`crawl`\|`manual_upload`; content `html`\|`pdf`\|`xml` | Also allows **`manual-pdf`** and content **`json`** |
| — | **`LastFetchedAt`**, **`LastFetchIsSuccessful`**, **`LastFetchError`**, **`DefaultCategoryCodes`** |

### `Tags`

| Midterm | Live |
| --- | --- |
| `tag_id`, `tag`, `created_at` | + **`LabelType`** NOT NULL default `topic` |

### `VDocumentCurrent`

Live definition (semantic): current/active version per document, with `SourceId`/`SourceCode`/`JurisdictionId` from `Sources` joined through `SourceEndpoints`. Exposes `BlobStoragePath`, TimelyRAG dates, `ContentHash`. View column nullability metadata for `PublishedAt` can disagree with base-table nullability — trust **`DocumentVersions.PublishedAt`**.

### Logging tables (for completeness)

| Table | Notable vs app DDL |
| --- | --- |
| `AskInteraction` | Matches Streamlit Ask logger (bigint identity) |
| `QuestionLog` | Present with `RewrittenQuestion`; live `Id` is **int** (app helper often creates bigint) — minor |

---

## 5. Foreign keys (live)

Present:

- `Sources` → `Jurisdictions`, `SourceCategories`
- `SourceEndpoints` → `Sources`
- `Documents` → `SourceEndpoints` only
- `DocumentVersions` → `Documents`
- `DocumentVersionTags` → `DocumentVersions`, `Tags`
- `DocumentChangeEvents` → `Documents`
- `Chunks` → `DocumentVersions` (`DocumentId`,`DocVersion`)
- `Embeddings` → `Chunks`
- `SourceSuggestedTags` → `Sources`, `Tags`

Absent vs midterm DDL:

- `Documents` → `Sources` / `Jurisdictions`
- `DocumentVersions` self-FK on `SupersedesVersion`

`AskInteraction` / `QuestionLog`: no FKs (standalone logs).

---

## 6. Blob metadata

- **No** separate blob catalog / file-metadata table in `dbo`.
- Blob linkage remains **`Documents.BlobStoragePath`** (and on `VDocumentCurrent`).
- **53** documents have a non-empty path.
- Midterm ERD already showed `blob_storage_path` on documents — no new blob entity required unless the team adds one later.

---

## 7. What to redraw (practical checklist)

1. Relabel boxes to live PascalCase (`Jurisdictions`, `Sources`, …) or dual-label.
2. Redraw **Documents**: single required FK to **SourceEndpoints**; show Source/Jurisdiction as derived via that path (as in `VDocumentCurrent`).
3. Add **`Embeddings.Embedding` (vector)**; keep `EmbeddingId` if still used as model/point metadata.
4. Extend **Tags** with `LabelType`; note category-vs-topic split (10 / 107).
5. Add **`ClassificationJson`** on DocumentVersions; optional `DefaultCategoryCodes` on SourceEndpoints.
6. Add endpoint fetch columns (ops lane).
7. Add **AskInteraction** + **QuestionLog** as a logging appendix (not core TimelyRAG spine).
8. Annotate `PublishedAt` nullable; `ChunkText` rename; broadened ingestion/content checks.
9. Optionally draw **`VDocumentCurrent`** as a view oval.
10. Note missing supersedes self-FK (column only).

---

## 8. Sources used (no secrets)

- Live Azure SQL `v2g-knowledge` via env `DATABASE_CONNECTION_STRING` (values not recorded).
- Store midterm ERD + schema docs listed above.
- Repo SQL Server DDL on `dev` under `src/database/schema/`.
- Classification up-script on `origin/codex/classification-sql-integration`.
- App creators: `src/ui/ask_logging.py`, `src/rag/retrieval.py`.
- Local mock `src/database/data/v2g.sqlite3` still matches midterm snake_case shape (includes `documents.source_id` / `jurisdiction_id`; no Ask/QuestionLog/ClassificationJson/vector) — **mock ≠ live Azure**.

---

## Bottom line

Live Azure TimelyRAG **core spine is still there**, but the midterm ERD is **stale**: Documents topology simplified to endpoint-centric keys, embeddings gained an in-database **vector** column, classification/fetch columns landed, and **AskInteraction + QuestionLog** sit beside the model. **Redraw yes — structural + logging, not logging-only.**
