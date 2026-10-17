# Schema v3 — Tables and Columns

## 1. Purpose

Schema v3 is the relational document store for the V2G Intelligence Platform. It holds approved public sources, ingest endpoints, stable document identities, and append-only text versions so TimelyRAG can return cited, time-aware answers.

**Design decisions (relative to Schema v2):**

1. **All primary and foreign keys are `INTEGER`.** Human-readable codes (`source_code`, `doc_code`, `jurisdiction_code`, `source_category_code`) remain as **UNIQUE** alternate keys for citations and UI.
2. **`content_categories` is removed.** Content-shelf intent lives in expanded **`source_categories`** descriptions (publisher site-type) and in **`documents.document_type`** (`article` | `news` | `event` | `policy`). Finer labels that previously lived in `student_category` migrate to **tags**.
3. **`source_endpoints` is introduced.** One source may have many ingest URLs (RSS feed, crawl page, manual PDF). Every document references an endpoint (`endpoint_id` NOT NULL).
4. **TimelyRAG validity** (`retrieved_at`, `valid_from`, `valid_to`) remains on `document_versions`.

DDL: `../schema/ddl-v3-timelyrag.sqlite.sql` (and SQL Server variants). ERD maintained separately; see DDL for authoritative structure.

### Naming conventions

Object names in DDL use **snake_case** (tables and columns), consistent with Schema v2 and Azure SQL naming in this repository. Common request-side PascalCase identifiers map as follows:

| Request-side name | DDL name |
| --- | --- |
| `SourceEndpoints` / `EndpointID` | `source_endpoints` / `endpoint_id` |
| `SourceID` | `source_id` (INT) + `source_code` (TEXT UNIQUE) |
| `DocumentID` | `document_id` (INT) + `doc_code` (TEXT UNIQUE) |
| `DocumentType` | `document_type` |
| `BlobStoragePath` | `blob_storage_path` |
| `IngestionMethod` | `ingestion_method` |
| `ContentType` (on endpoint) | `source_endpoints.content_type` |
| `IsActive` | `is_active` |

---

## 2. Rationale: no `content_categories`

Schema v2 used a separate content shelf (`funding`, `regulation`, `pilot`, …) on each **version**. That duplicated publisher intent already implied by site type and forced a second classification axis.

**Decision:** drop the table and its foreign key.

| Former signal | Where it lives in v3 |
| --- | --- |
| Funding / news / standards / regulation shelves | `source_categories.description` (expanded) for *who publishes what*; `documents.document_type` for *what kind of page* |
| Edition-level shelf changes | A new edition can change tags; `document_type` stays on the document (stable page kind). Reclassify by inserting a note and tags if needed |
| `student_category` free labels | Migrated into `tags` / `document_version_tags` (and a short note on the version) |

Filters in the UI use **document type**, **source category**, **jurisdiction**, and **tags** — not a content-category lookup.

---

## 3. Rationale: `endpoint_id` on every document

Ingest is not one URL per organization. The same publisher may expose an RSS news feed, a decisions crawl, and a manual PDF drop. Schema v3 models that as **`source_endpoints`**.

- **Sources** keep organization-level metadata: name, jurisdiction, rank, source category, MVP flag.
- **Endpoints** keep URL plus how to ingest (`feed` | `crawl` | `manual_upload`) and payload shape (`html` | `pdf` | `xml`).
- **Documents** always reference an endpoint. For manual PDFs: register the PDF (or hosting page) URL as an endpoint with `ingestion_method = 'manual_upload'`, then set `documents.blob_storage_path` when the bytes land in Azure Blob.

---

## 4. Table overview

| Table / view | Role |
| --- | --- |
| `jurisdictions` | Geography shelves; INT PK + `jurisdiction_code` |
| `source_categories` | Publisher site-type; descriptions absorb former content-shelf intent |
| `tags` | Canonical tag vocabulary |
| `sources` | Approved publishers; INT PK + `source_code` |
| `source_endpoints` | Per-source ingest URLs and methods |
| `source_suggested_tags` | Sticky tags expected from a publisher |
| `documents` | Logical page; INT PK + `doc_code`; requires `endpoint_id`; `document_type`; optional blob path |
| `document_versions` | Append-only text + TimelyRAG dates (no content category columns) |
| `document_version_tags` | Tags on a specific edition |
| `document_change_events` | Create / update / withdraw / restore audit |
| `chunks` | Slim retrieval slices (RAG lane fills rows) |
| `embeddings` | Chunk ↔ model ↔ vector-store point id |
| `v_document_current` | Document joined to its active version |

---

## 5. Tables and columns

Types match the SQLite DDL. SQL Server uses `INT IDENTITY`, `NVARCHAR`, `BIT`, `DATETIME2(3)`.

### 5.1 `jurisdictions`

| Column | Type | Role |
| --- | --- | --- |
| `jurisdiction_id` | INTEGER PK | Surrogate key |
| `jurisdiction_code` | TEXT UNIQUE | Stable slug (`bc`, `us-ca`, `ca`, `intl`) |
| `name` | TEXT UNIQUE | Display label |
| `created_at` | TEXT | Insert time |

### 5.2 `source_categories`

| Column | Type | Role |
| --- | --- | --- |
| `source_category_id` | INTEGER PK | Surrogate key |
| `source_category_code` | TEXT UNIQUE | Sheet site-type slug |
| `name` | TEXT UNIQUE | Display name |
| `description` | TEXT | Expanded notes (funding portals, news, standards, regulator, …) |

### 5.3 `tags`

| Column | Type | Role |
| --- | --- | --- |
| `tag_id` | INTEGER PK | Surrogate key |
| `tag` | TEXT UNIQUE | Canonical string |
| `created_at` | TEXT | Insert time |

### 5.4 `sources`

| Column | Type | Role |
| --- | --- | --- |
| `source_id` | INTEGER PK | Surrogate key |
| `source_code` | TEXT UNIQUE | Citation / UI id (`CA-04`, `BC-05`) |
| `organization` | TEXT | Human name |
| `discovery_url` | TEXT | Organization entry URL |
| `jurisdiction_id` | INTEGER FK | Place shelf |
| `rank` | INTEGER | Crawl priority (`0` = first) |
| `source_category_id` | INTEGER FK | Site type |
| `resource_area` | TEXT | Coverage notes |
| `content_to_collect` | TEXT | Operator brief |
| `selected_for_mvp` | INTEGER 0/1 | MVP flag |
| `tos_notes` | TEXT | Terms / robots |
| `owner` | TEXT | Ops owner |
| `team_notes` | TEXT | Internal notes |
| `created_at` | TEXT | Insert time |

`fetch_method` from v2 is **removed** — ingest method lives on `source_endpoints`.

### 5.5 `source_endpoints` (new)

| Column | Type | Role |
| --- | --- | --- |
| `endpoint_id` | INTEGER PK | Surrogate key |
| `source_id` | INTEGER FK | Parent publisher |
| `endpoint_name` | TEXT | Short label (e.g. “News RSS”, “Manual PDF”) |
| `url` | TEXT | Ingest URL |
| `ingestion_method` | TEXT | `feed` \| `crawl` \| `manual_upload` |
| `content_type` | TEXT | `html` \| `pdf` \| `xml` |
| `is_active` | INTEGER 0/1 | Ops toggle |

`UNIQUE (source_id, url)`.

### 5.6 `source_suggested_tags`

| Column | Type | Role |
| --- | --- | --- |
| `source_id` | INTEGER PK/FK | Publisher |
| `tag_id` | INTEGER PK/FK | Vocabulary entry |

### 5.7 `documents`

| Column | Type | Role |
| --- | --- | --- |
| `document_id` | INTEGER PK | Surrogate key (was TEXT `doc_id`) |
| `doc_code` | TEXT UNIQUE | Former TEXT doc id for citations (`CA-04:vgic-vgi-policy-brief`) |
| `source_id` | INTEGER FK | Publisher |
| `endpoint_id` | INTEGER FK NOT NULL | Ingest endpoint that produced this page |
| `canonical_url` | TEXT | Stable page URL (`UNIQUE` with `source_id`) |
| `title` | TEXT | Display title |
| `publisher` | TEXT | Citation publisher string |
| `jurisdiction_id` | INTEGER FK | Place shelf |
| `document_type` | TEXT | `article` \| `news` \| `event` \| `policy` |
| `blob_storage_path` | TEXT | Azure Blob path; NULL in local mock unless PDF |
| `language` | TEXT | Default `en` |
| `is_time_sensitive` | INTEGER 0/1 | Change-tracking gate |
| `created_at` / `updated_at` | TEXT | Audit |

No `current_version` column — derive from `document_versions.status = 'active'`.

Payload shape (`html`/`pdf`) lives on the **endpoint**, not on the document row.

### 5.8 `document_versions`

| Column | Type | Role |
| --- | --- | --- |
| `document_id` | INTEGER PK/FK | Parent document |
| `version` | INTEGER PK | Edition number (≥ 1) |
| `supersedes_version` | INTEGER | Self-FK to prior edition |
| `published_at` | TEXT | Publisher publish time |
| `retrieved_at` | TEXT | TimelyRAG retrieve stamp |
| `valid_from` / `valid_to` | TEXT | Validity window; `valid_to` NULL = current |
| `content_hash` | TEXT | SHA-256 of stored text |
| `etag` / `last_modified_http` | TEXT | HTTP revalidation helpers |
| `raw_text` | TEXT | Full snapshot |
| `status` | TEXT | `active` \| `superseded` \| `withdrawn` \| `stub` |
| `classification_confidence` | REAL | Optional classifier score |
| `notes` | TEXT | Operator notes |
| `created_at` | TEXT | Row insert time |

**Removed vs v2:** `content_category_id`, `student_category`.

### 5.9 `document_version_tags`

Tags attached to a specific document edition. Composite PK; FKs use integer `document_id`.

| Column | Type | Role |
| --- | --- | --- |
| `document_id` | INTEGER PK/FK | Parent document (with `version`) |
| `version` | INTEGER PK/FK | Edition number; FK to `document_versions(document_id, version)` ON DELETE CASCADE |
| `tag_id` | INTEGER PK/FK | Vocabulary entry → `tags.tag_id` |

Primary key: `(document_id, version, tag_id)`.

### 5.10 `document_change_events`

Append-only audit of create / update / withdraw / restore transitions.

| Column | Type | Role |
| --- | --- | --- |
| `event_id` | INTEGER PK | Surrogate key |
| `document_id` | INTEGER FK | Document under change |
| `from_version` | INTEGER | Prior edition (NULL on create) |
| `to_version` | INTEGER | Resulting edition |
| `detected_at` | TEXT | Detection / write time |
| `change_kind` | TEXT | `created` \| `updated` \| `withdrawn` \| `restored` |
| `content_hash_before` | TEXT | Hash before change (NULL on create) |
| `content_hash_after` | TEXT | Hash after change |
| `summary` | TEXT | Short operator-facing note |

### 5.11 `chunks`

Slim retrieval slices keyed by integer `chunk_id`. Rows are filled by the RAG lane.

| Column | Type | Role |
| --- | --- | --- |
| `chunk_id` | INTEGER PK | Surrogate key |
| `document_id` | INTEGER FK | Parent document (with `doc_version`) |
| `doc_version` | INTEGER FK | Edition; FK to `document_versions(document_id, version)` |
| `chunk_index` | INTEGER | Zero-based order within the edition |
| `text` | TEXT | Chunk payload |
| `token_estimate` | INTEGER | Optional token count |
| `content_hash` | TEXT | Hash of chunk text |

`UNIQUE (document_id, doc_version, chunk_index)`. Index: `(document_id, doc_version)`.

### 5.12 `embeddings`

Maps each chunk to a vector-store point for a given embedding model.

| Column | Type | Role |
| --- | --- | --- |
| `chunk_id` | INTEGER PK/FK | Parent chunk; ON DELETE CASCADE |
| `model` | TEXT PK | Embedding model identifier |
| `embedding_id` | TEXT | Vector-store point id (e.g. Qdrant) |
| `dimensions` | INTEGER | Vector dimensionality |
| `created_at` | TEXT | Insert time |

Primary key: `(chunk_id, model)`. Indexes on `model` and `embedding_id`.

### 5.13 View `v_document_current`

Joins each document to its active version and exposes `source_code`, `document_type`, `endpoint_id`, `blob_storage_path`, and TimelyRAG date fields.

---

## 6. Relationships

| # | Parent → child | Cardinality | FK |
| --- | --- | --- | --- |
| 1 | `jurisdictions` → `sources` | 1 : N | `sources.jurisdiction_id` |
| 2 | `jurisdictions` → `documents` | 1 : N | `documents.jurisdiction_id` |
| 3 | `source_categories` → `sources` | 1 : N | `sources.source_category_id` |
| 4 | `sources` → `source_endpoints` | 1 : N | `source_endpoints.source_id` |
| 5 | `sources` → `documents` | 1 : N | `documents.source_id` |
| 6 | `source_endpoints` → `documents` | 1 : N | `documents.endpoint_id` |
| 7 | `documents` → `document_versions` | 1 : N | `document_versions.document_id` |
| 8 | `documents` → `document_change_events` | 1 : N | `document_change_events.document_id` |
| 9 | `document_versions` → prior version | 0..1 | `(document_id, supersedes_version)` |
| 10 | `sources` ↔ `tags` | M : N | `source_suggested_tags` |
| 11 | `document_versions` ↔ `tags` | M : N | `document_version_tags` |
| 12 | `document_versions` → `chunks` | 1 : N | `(document_id, doc_version)` |
| 13 | `chunks` → `embeddings` | 1 : N | `embeddings.chunk_id` |

```
jurisdictions / source_categories / tags
        ↓
     sources ──1:N── source_endpoints
        ↓                 ↓
     documents ←──────────┘  (endpoint_id NOT NULL)
        ↓
 document_versions  (TimelyRAG dates)
        ↓
     chunks → embeddings
```

---

## 7. ERD

ERD maintained separately; see DDL for authoritative structure.
