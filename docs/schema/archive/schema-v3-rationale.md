# Why Each Piece of the Store Exists

> **Historical (midterm Schema v3).** Live Azure overview: [`../overview.md`](../overview.md).

**TimelyRAG schema: design reasons for tables and columns**

Companion to [schema-v3-tables-and-columns.md](./schema-v3-tables-and-columns.md), which defines types and constraints. This document states the design reason for each object.

---

## Lookup and vocabulary

### `jurisdictions`

Funding, tariffs, and policy vary by geography. A fixed shelf of places keeps sources and documents on the same filter and citation geography, instead of free-text place names in every row.

| Column | Reason |
| --- | --- |
| `jurisdiction_id` | Integer primary key for foreign keys from `sources` and `documents`. |
| `jurisdiction_code` | Stable slug for filters and citations (`bc`, `us-ca`, `ca`, `intl`). |
| `name` | Display label in lists and the UI. |
| `created_at` | When the row was inserted. |

### `source_categories`

The approved list mixes funders, utilities, associations, standards bodies, and news publishers. This table holds **publisher site-type**. Expanded `description` text covers what an earlier draft put in a separate content-categories table.

| Column | Reason |
| --- | --- |
| `source_category_id` | Integer primary key for `sources.source_category_id`. |
| `source_category_code` | Stable site-type slug for seeds and joins. |
| `name` | Short label when filtering by publisher kind. |
| `description` | Role notes (funding portal, news, standards, regulator, and related). |

### `tags`

Topic labels (funding themes, programs, technologies) grow as the team inspects sites. A shared vocabulary attaches many tags to publishers and to specific editions without repeating strings in every row.

| Column | Reason |
| --- | --- |
| `tag_id` | Integer primary key for join tables. |
| `tag` | Unique canonical string used in filters. |
| `created_at` | When the vocabulary entry was added. |

---

## Publishers and ingest

### `sources`

Every citable page belongs to an approved public publisher. This table is the organization registry: identity, place, site-type, crawl priority, and MVP selection. It does not store ingest method or page URL; those live on endpoints and documents.

| Column | Reason |
| --- | --- |
| `source_id` | Integer primary key for endpoints, documents, and suggested tags. |
| `source_code` | Citation and UI code (`CA-04`, `BC-05`) that stays stable across reloads. |
| `organization` | Organization name in answers and source lists. |
| `discovery_url` | Organization entry URL for inspection and ToS review; not necessarily the ingest URL. |
| `jurisdiction_id` | Geography for the publisher. |
| `rank` | Crawl priority (`0` = highest), aligned with Fuse Rank 0–1 guidance. |
| `source_category_id` | Publisher site-type for filters and browsing. |
| `resource_area` | Coverage notes for operators. Operational; not a retrieval key. |
| `content_to_collect` | Collection brief for ingest owners. Operational. |
| `selected_for_mvp` | Marks the reduced source set for the MVP pipeline. |
| `tos_notes` | Terms-of-service and robots constraints for automated access. |
| `owner` | Team owner for operations. Operational. |
| `team_notes` | Internal working notes. Operational. |
| `created_at` | When the publisher was registered. |

### `source_endpoints`

One publisher may expose an RSS feed, a crawl page, and a manual PDF drop. Endpoints store URL, method, and payload shape. Every document must point at an endpoint so ingest path is always known. An earlier `fetch_method` column on sources is removed.

| Column | Reason |
| --- | --- |
| `endpoint_id` | Integer primary key referenced by every document. |
| `source_id` | Parent approved publisher. |
| `endpoint_name` | Short label for operators (for example News RSS, Manual PDF). |
| `url` | Ingest URL, or the PDF/hosting page for manual upload. |
| `ingestion_method` | `feed`, `crawl`, or `manual_upload` for collector routing. |
| `content_type` | `html`, `pdf`, or `xml` for extraction routing. |
| `is_active` | Pause an endpoint without deleting history. |

`UNIQUE (source_id, url)` blocks duplicate ingest URLs under one publisher.

### `source_suggested_tags`

Default tags expected from a publisher (for example a BC funder → funding / BC). These are priors for collectors and classifiers; they are not forced onto every edition.

| Column | Reason |
| --- | --- |
| `source_id` | Publisher that suggests the tag. |
| `tag_id` | Vocabulary entry suggested for that publisher. |

---

## Documents, editions, and change audit

### `documents`

A logical page needs a stable identity across weekly refreshes: same `doc_code` and canonical URL, with many text editions underneath. Citations and UI lists attach to the document. Validity windows and full text live on versions.

| Column | Reason |
| --- | --- |
| `document_id` | Integer primary key for versions, change events, chunks, and tags. |
| `doc_code` | Stable citation id (`CA-04:vgic-vgi-policy-brief`). |
| `source_id` | Approved publisher that owns the page. |
| `endpoint_id` | Required ingest path that produced this page. |
| `canonical_url` | Stable page URL; unique with `source_id` so re-fetches add editions instead of duplicate documents. |
| `title` | Title for UI and citations. |
| `publisher` | Citation publisher string (may differ slightly from `sources.organization`). |
| `jurisdiction_id` | Page-level geography for filters. |
| `document_type` | Page kind: `article`, `news`, `event`, or `policy`. |
| `blob_storage_path` | Azure Blob path when PDF bytes are stored; null in local mock unless a PDF is present. |
| `language` | Text language (default `en`). |
| `is_time_sensitive` | Whether the monitor should version this page for change tracking. |
| `created_at` | When the logical document was first registered. |
| `updated_at` | Last metadata update on the document row (not a validity window). |

There is no `current_version` column. The active edition is the version with `status = 'active'` (see `v_document_current`). Payload shape (`html` / `pdf`) stays on the endpoint.

### `document_versions`

Append-only text editions with retrieve stamps and validity windows. Semantically similar amendments stay distinguishable by time. Temporal reranking at query time lives in the retrieval layer; this table holds the fields that reranking needs.

| Column | Reason |
| --- | --- |
| `document_id` | Parent document; part of the composite primary key. |
| `version` | Edition number (≥ 1). |
| `supersedes_version` | Prior edition this row replaces, when known. |
| `published_at` | Publisher publish time when known. |
| `retrieved_at` | When this store captured the edition. |
| `valid_from` | Start of the validity window for as-of retrieval. |
| `valid_to` | End of validity; null means still current. |
| `content_hash` | SHA-256 of stored text for change detection. |
| `etag` | HTTP revalidation helper when the origin supports it. |
| `last_modified_http` | Companion HTTP revalidation helper. |
| `raw_text` | Full text snapshot; not overwritten in place. |
| `status` | `active`, `superseded`, `withdrawn`, or `stub`. |
| `classification_confidence` | Optional score when a classifier labels the edition. |
| `notes` | Operator notes on this edition. Optional. |
| `created_at` | When the version row was inserted. |

Earlier `content_category_id` and `student_category` columns are absent. Page kind is on `documents.document_type`; fine labels use tags.

### `document_version_tags`

Tags attach to a specific edition so two crawls of the same URL can carry different topics when classification changes.

| Column | Reason |
| --- | --- |
| `document_id` | Document half of the edition key. |
| `version` | Edition half of the edition key. |
| `tag_id` | Tag applied to that edition only. |

### `document_change_events`

Append-only log of detected create, update, withdraw, and restore transitions. Supports “what changed” digests without reconstructing history from silent overwrites.

| Column | Reason |
| --- | --- |
| `event_id` | Surrogate key for the detection event. |
| `document_id` | Document the transition concerns. |
| `from_version` | Prior edition; null on create. |
| `to_version` | Resulting edition. |
| `detected_at` | When the pipeline recorded the detection. |
| `change_kind` | `created`, `updated`, `withdrawn`, or `restored`. |
| `content_hash_before` | Hash before the change; null on create. |
| `content_hash_after` | Hash after the change. |
| `summary` | Short note for operators reviewing the change log. |

---

## Retrieval units

### `chunks`

Retrieval uses passage-sized slices of a **specific edition**, not the whole logical document. The RAG lane fills these rows so embeddings and citations point at dated text.

| Column | Reason |
| --- | --- |
| `chunk_id` | Surrogate key referenced by `embeddings`. |
| `document_id` | Parent document of the edition. |
| `doc_version` | Exact edition the chunk text came from. |
| `chunk_index` | Zero-based order within the edition. |
| `text` | Passage text for retrieval and citation. |
| `token_estimate` | Optional size hint for context budgeting. |
| `content_hash` | Hash of chunk text for idempotent re-chunk and re-embed. |

`UNIQUE (document_id, doc_version, chunk_index)` keeps one ordered slice set per edition.

### `embeddings`

Maps each chunk to a vector-store point id (for example Qdrant) per embedding model. Text stays in the relational store; vectors stay external. A second model can coexist without rewriting chunk rows.

| Column | Reason |
| --- | --- |
| `chunk_id` | Parent chunk; cascades on delete. |
| `model` | Embedding model id; part of the composite primary key. |
| `embedding_id` | External vector-store point id. |
| `dimensions` | Vector length for sanity checks across models. |
| `created_at` | When the mapping was written. |

---

## View

### `v_document_current`

Joins each document to its active edition so UI and “current corpus” queries do not re-implement `status = 'active'`. Exposes `source_code`, `document_type`, `endpoint_id`, `blob_storage_path`, and TimelyRAG date fields. No stored columns of its own.

---

## How the pieces fit

```
jurisdictions / source_categories / tags
        ↓
     sources ──1:N── source_endpoints
        ↓                 ↓
     documents ←──────────┘  (endpoint_id NOT NULL)
        ↓
 document_versions  (retrieved_at, valid_from, valid_to, raw_text, hash)
        ↓
     chunks → embeddings
```

- **Sources** register approved publishers; **endpoints** define how and where ingest runs.
- **Documents** hold stable citation identity; **versions** hold append-only text and temporal validity.
- **Change events** record detected transitions for audit and digests.
- **Tags** refine publishers (suggested) and editions (version tags) for filtered retrieval.
- **Chunks** and **embeddings** turn a dated edition into retrieval units linked to the vector store.

The schema supports reproducible answers with sources and dates. Semantic–temporal scoring at query time is implemented in the retrieval layer that reads these rows.
