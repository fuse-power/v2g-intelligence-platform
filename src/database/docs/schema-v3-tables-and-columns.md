# Sources, Editions, Citations

**TimelyRAG Schema v3 for the V2G Intelligence Platform — tables and columns**

## Purpose

This document describes the Schema v3 relational store for the V2G Intelligence Platform. The store retains approved public sources, ingest endpoints, stable document identities, and append-only text editions so TimelyRAG can produce cited, time-aware answers. Structure and constraints are defined by the DDL; this guide is the human-readable companion.

---

## Design decisions

| # | Decision | Detail |
| --- | --- | --- |
| 1 | Integer surrogate keys | All primary and foreign keys are `INTEGER`. Human-readable codes (`source_code`, `doc_code`, `jurisdiction_code`, `source_category_code`) remain **UNIQUE** alternate keys for citations and UI. |
| 2 | No `content_categories` table | Publisher site-type is expressed through expanded **`source_categories`** descriptions. Page kind is **`documents.document_type`** (`article` \| `news` \| `event` \| `policy`). Fine-grained labels formerly stored in `student_category` migrate to **tags**. |
| 3 | Required `endpoint_id` | A source may expose multiple ingest URLs via **`source_endpoints`**. Every document references an endpoint (`endpoint_id` NOT NULL). |
| 4 | TimelyRAG on versions | `retrieved_at`, `valid_from`, and `valid_to` remain on **`document_versions`**. |

### Migration of former signals

| Former signal | Location in Schema v3 |
| --- | --- |
| Funding / news / standards / regulation shelves | `source_categories.description` (publisher role); `documents.document_type` (page kind) |
| Edition-level shelf changes | Tags on the new edition; `document_type` remains on the document |
| `student_category` free labels | `tags` / `document_version_tags` (optional short note on the version) |

UI filters use **document type**, **source category**, **jurisdiction**, and **tags**.

---

## Naming conventions

DDL identifiers use **snake_case**. Application-facing names map as follows:

| Application name | DDL name |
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

## Endpoints model

Ingest is not modeled as one URL per organization. The same publisher may expose an RSS feed, a decisions crawl, and a manual PDF drop.

| Layer | Responsibility |
| --- | --- |
| **Sources** | Organization metadata: name, jurisdiction, rank, source category, MVP flag |
| **Endpoints** | Ingest URL, method (`feed` \| `crawl` \| `manual_upload`), and payload shape (`html` \| `pdf` \| `xml`) |
| **Documents** | Always reference an endpoint (`endpoint_id` NOT NULL) |

For manual PDFs: register the PDF (or hosting page) URL as an endpoint with `ingestion_method = 'manual_upload'`, then set `documents.blob_storage_path` when bytes are stored in Azure Blob.

Schema v2 `fetch_method` on sources is removed; ingest method exists only on `source_endpoints`.

---

## Catalog

| Table / view | Role |
| --- | --- |
| `jurisdictions` | Geography shelves; INT PK + `jurisdiction_code` |
| `source_categories` | Publisher site-type; descriptions absorb former content-shelf intent |
| `tags` | Canonical tag vocabulary |
| `sources` | Approved publishers; INT PK + `source_code` |
| `source_endpoints` | Per-source ingest URLs and methods |
| `source_suggested_tags` | Sticky tags expected from a publisher |
| `documents` | Logical page; INT PK + `doc_code`; requires `endpoint_id`; `document_type`; optional blob path |
| `document_versions` | Append-only text + TimelyRAG dates |
| `document_version_tags` | Tags on a specific edition |
| `document_change_events` | Create / update / withdraw / restore audit |
| `chunks` | Slim retrieval slices (populated by the RAG lane) |
| `embeddings` | Chunk ↔ model ↔ vector-store point id |
| `v_document_current` | Document joined to its active version |

---

## Column reference

Types match the SQLite DDL. SQL Server equivalents use `INT IDENTITY`, `NVARCHAR`, `BIT`, and `DATETIME2(3)`.

### `jurisdictions`

| Column | Type | Constraints | Description |
| --- | --- | --- | --- |
| `jurisdiction_id` | INTEGER | PK | Surrogate key |
| `jurisdiction_code` | TEXT | UNIQUE | Stable slug (`bc`, `us-ca`, `ca`, `intl`) |
| `name` | TEXT | UNIQUE | Display label |
| `created_at` | TEXT | | Insert timestamp |

### `source_categories`

| Column | Type | Constraints | Description |
| --- | --- | --- | --- |
| `source_category_id` | INTEGER | PK | Surrogate key |
| `source_category_code` | TEXT | UNIQUE | Site-type slug |
| `name` | TEXT | UNIQUE | Display name |
| `description` | TEXT | | Expanded notes (funding portals, news, standards, regulator, and related roles) |

### `tags`

| Column | Type | Constraints | Description |
| --- | --- | --- | --- |
| `tag_id` | INTEGER | PK | Surrogate key |
| `tag` | TEXT | UNIQUE | Canonical string |
| `created_at` | TEXT | | Insert timestamp |

### `sources`

| Column | Type | Constraints | Description |
| --- | --- | --- | --- |
| `source_id` | INTEGER | PK | Surrogate key |
| `source_code` | TEXT | UNIQUE | Citation / UI identifier (`CA-04`, `BC-05`) |
| `organization` | TEXT | | Organization display name |
| `discovery_url` | TEXT | | Organization entry URL |
| `jurisdiction_id` | INTEGER | FK → `jurisdictions` | Geography shelf |
| `rank` | INTEGER | | Crawl priority (`0` = highest) |
| `source_category_id` | INTEGER | FK → `source_categories` | Publisher site-type |
| `resource_area` | TEXT | | Coverage notes |
| `content_to_collect` | TEXT | | Operator collection brief |
| `selected_for_mvp` | INTEGER | 0/1 | MVP selection flag |
| `tos_notes` | TEXT | | Terms of service / robots notes |
| `owner` | TEXT | | Operations owner |
| `team_notes` | TEXT | | Internal notes |
| `created_at` | TEXT | | Insert timestamp |

### `source_endpoints`

| Column | Type | Constraints | Description |
| --- | --- | --- | --- |
| `endpoint_id` | INTEGER | PK | Surrogate key |
| `source_id` | INTEGER | FK → `sources` | Parent publisher |
| `endpoint_name` | TEXT | | Short label (e.g. News RSS, Manual PDF) |
| `url` | TEXT | | Ingest URL |
| `ingestion_method` | TEXT | | `feed` \| `crawl` \| `manual_upload` |
| `content_type` | TEXT | | `html` \| `pdf` \| `xml` |
| `is_active` | INTEGER | 0/1 | Operational toggle |

Additional constraint: `UNIQUE (source_id, url)`.

### `source_suggested_tags`

| Column | Type | Constraints | Description |
| --- | --- | --- | --- |
| `source_id` | INTEGER | PK, FK → `sources` | Publisher |
| `tag_id` | INTEGER | PK, FK → `tags` | Vocabulary entry |

Composite primary key: `(source_id, tag_id)`.

### `documents`

| Column | Type | Constraints | Description |
| --- | --- | --- | --- |
| `document_id` | INTEGER | PK | Surrogate key |
| `doc_code` | TEXT | UNIQUE | Citation identifier (`CA-04:vgic-vgi-policy-brief`) |
| `source_id` | INTEGER | FK → `sources` | Publisher |
| `endpoint_id` | INTEGER | FK → `source_endpoints`, NOT NULL | Endpoint that produced this page |
| `canonical_url` | TEXT | UNIQUE with `source_id` | Stable page URL |
| `title` | TEXT | | Display title |
| `publisher` | TEXT | | Citation publisher string |
| `jurisdiction_id` | INTEGER | FK → `jurisdictions` | Geography shelf |
| `document_type` | TEXT | | `article` \| `news` \| `event` \| `policy` |
| `blob_storage_path` | TEXT | | Azure Blob path; NULL in local mock unless PDF |
| `language` | TEXT | | Default `en` |
| `is_time_sensitive` | INTEGER | 0/1 | Change-tracking gate |
| `created_at` | TEXT | | Insert timestamp |
| `updated_at` | TEXT | | Last update timestamp |

Notes:

- There is no `current_version` column; the active edition is derived from `document_versions.status = 'active'`.
- Payload shape (`html` / `pdf`) is stored on the **endpoint**, not on the document row.

### `document_versions`

| Column | Type | Constraints | Description |
| --- | --- | --- | --- |
| `document_id` | INTEGER | PK, FK → `documents` | Parent document |
| `version` | INTEGER | PK | Edition number (≥ 1) |
| `supersedes_version` | INTEGER | Self-FK | Prior edition within the same document |
| `published_at` | TEXT | | Publisher publish time |
| `retrieved_at` | TEXT | | TimelyRAG retrieve stamp |
| `valid_from` | TEXT | | Validity window start |
| `valid_to` | TEXT | | Validity window end; NULL = current |
| `content_hash` | TEXT | | SHA-256 of stored text |
| `etag` | TEXT | | HTTP revalidation helper |
| `last_modified_http` | TEXT | | HTTP revalidation helper |
| `raw_text` | TEXT | | Full text snapshot |
| `status` | TEXT | | `active` \| `superseded` \| `withdrawn` \| `stub` |
| `classification_confidence` | REAL | | Optional classifier score |
| `notes` | TEXT | | Operator notes |
| `created_at` | TEXT | | Row insert timestamp |

Removed relative to Schema v2: `content_category_id`, `student_category`.

### `document_version_tags`

Tags attached to a specific document edition. Composite primary key; foreign keys use integer `document_id`.

| Column | Type | Constraints | Description |
| --- | --- | --- | --- |
| `document_id` | INTEGER | PK, FK | Parent document (with `version`) |
| `version` | INTEGER | PK, FK | Edition; FK to `document_versions(document_id, version)` ON DELETE CASCADE |
| `tag_id` | INTEGER | PK, FK → `tags` | Vocabulary entry |

Primary key: `(document_id, version, tag_id)`.

### `document_change_events`

Append-only audit of create / update / withdraw / restore transitions.

| Column | Type | Constraints | Description |
| --- | --- | --- | --- |
| `event_id` | INTEGER | PK | Surrogate key |
| `document_id` | INTEGER | FK → `documents` | Document under change |
| `from_version` | INTEGER | | Prior edition (NULL on create) |
| `to_version` | INTEGER | | Resulting edition |
| `detected_at` | TEXT | | Detection / write time |
| `change_kind` | TEXT | | `created` \| `updated` \| `withdrawn` \| `restored` |
| `content_hash_before` | TEXT | | Hash before change (NULL on create) |
| `content_hash_after` | TEXT | | Hash after change |
| `summary` | TEXT | | Short operator-facing note |

### `chunks`

Slim retrieval slices keyed by integer `chunk_id`. Rows are populated by the RAG lane.

| Column | Type | Constraints | Description |
| --- | --- | --- | --- |
| `chunk_id` | INTEGER | PK | Surrogate key |
| `document_id` | INTEGER | FK | Parent document (with `doc_version`) |
| `doc_version` | INTEGER | FK | Edition; FK to `document_versions(document_id, version)` |
| `chunk_index` | INTEGER | | Zero-based order within the edition |
| `text` | TEXT | | Chunk payload |
| `token_estimate` | INTEGER | | Optional token count |
| `content_hash` | TEXT | | Hash of chunk text |

Additional constraint: `UNIQUE (document_id, doc_version, chunk_index)`. Index: `(document_id, doc_version)`.

### `embeddings`

Maps each chunk to a vector-store point for a given embedding model.

| Column | Type | Constraints | Description |
| --- | --- | --- | --- |
| `chunk_id` | INTEGER | PK, FK → `chunks` | Parent chunk; ON DELETE CASCADE |
| `model` | TEXT | PK | Embedding model identifier |
| `embedding_id` | TEXT | | Vector-store point id (e.g. Qdrant) |
| `dimensions` | INTEGER | | Vector dimensionality |
| `created_at` | TEXT | | Insert timestamp |

Primary key: `(chunk_id, model)`. Indexes on `model` and `embedding_id`.

### View `v_document_current`

Joins each document to its active version. Exposes `source_code`, `document_type`, `endpoint_id`, `blob_storage_path`, and TimelyRAG date fields.

---

## Relationships

| # | Parent → child | Cardinality | Foreign key |
| --- | --- | --- | --- |
| 1 | `jurisdictions` → `sources` | 1 : N | `sources.jurisdiction_id` |
| 2 | `jurisdictions` → `documents` | 1 : N | `documents.jurisdiction_id` |
| 3 | `source_categories` → `sources` | 1 : N | `sources.source_category_id` |
| 4 | `sources` → `source_endpoints` | 1 : N | `source_endpoints.source_id` |
| 5 | `sources` → `documents` | 1 : N | `documents.source_id` |
| 6 | `source_endpoints` → `documents` | 1 : N | `documents.endpoint_id` (NOT NULL) |
| 7 | `documents` → `document_versions` | 1 : N | `document_versions.document_id` |
| 8 | `documents` → `document_change_events` | 1 : N | `document_change_events.document_id` |
| 9 | `document_versions` → prior version | 0..1 | `(document_id, supersedes_version)` |
| 10 | `sources` ↔ `tags` | M : N | `source_suggested_tags` |
| 11 | `document_versions` ↔ `tags` | M : N | `document_version_tags` |
| 12 | `document_versions` → `chunks` | 1 : N | `(document_id, doc_version)` |
| 13 | `chunks` → `embeddings` | 1 : N | `embeddings.chunk_id` |

### Overview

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

## Out of scope / companion artifacts

This guide covers table and column semantics only. Authoritative DDL and related schema artifacts:

| Artifact | Path (relative to `src/database/`) |
| --- | --- |
| SQLite DDL | `schema/ddl-v3-timelyrag.sqlite.sql` |
| SQL Server DDL | `schema/ddl-v3-timelyrag.sqlserver.sql` |
| SQL Server DDL with seed data | `schema/ddl-v3-timelyrag-with-data.sqlserver.sql` |

ERD diagrams and migration notes are maintained separately.
