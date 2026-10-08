# Schema v2 — Tables and Columns

## 1. Purpose

Schema v2 is the relational document store for the V2G Intelligence Platform. It holds approved public sources, stable document identities, and append-only text versions so TimelyRAG can return cited, time-aware answers. Lookup and join tables keep jurisdiction, categories, and tags normalized. Chunk and embedding tables are defined here for the RAG pipeline; vector bytes live in Qdrant.

Companion diagram: [`erd-v2.png`](erd-v2.png) (same folder). DDL: `../schema/ddl-v2-timelyrag.sqlite.sql` (and SQL Server variants).

---

## 2. Table overview

| Table / view | Role |
| --- | --- |
| `jurisdictions` | Canonical geography / policy shelves (e.g. `bc`, `us-ca`, `intl`) |
| `content_categories` | Content shelves (Funding, Regulation, Standards, …) |
| `source_categories` | Publisher site-type labels (utility, association, standard body, …) |
| `tags` | Canonical tag vocabulary |
| `sources` | Approved publishers the platform may crawl and cite |
| `source_suggested_tags` | Many-to-many sticky tags expected from a publisher |
| `documents` | One logical page / URL (stable identity across editions) |
| `document_versions` | Append-only text snapshots with TimelyRAG validity fields |
| `document_version_tags` | Many-to-many tags on a specific edition |
| `document_change_events` | Audit trail for create / update / withdraw / restore |
| `chunks` | Slim text slices for retrieval (populated by the RAG lane) |
| `embeddings` | Chunk ↔ embedding model ↔ vector-store point id |
| `v_document_current` | View: each document joined to its active version |

---

## 3. Tables and columns

Types below match the SQLite DDL. SQL Server uses sized `NVARCHAR` / `BIT` / `DATETIME2` equivalents. Timestamps are ISO-8601 UTC strings in SQLite.

### 3.1 `jurisdictions`

Canonical place labels so filters and citations do not drift (`California` vs `United States / California`).

| Column | Type | Role | Project relevance |
| --- | --- | --- | --- |
| `jurisdiction_id` | TEXT PK | Stable slug | FK target for `sources` and `documents`; filter key in citations |
| `name` | TEXT UNIQUE | Display label | UI and footnote shelf name |
| `created_at` | TEXT | Insert time | Seed / audit |

Examples: `us-ca` (United States / California), `bc` (British Columbia), `intl` (International).

---

### 3.2 `content_categories`

Content shelves so retrieval does not mix open funding calls with policy briefs.

| Column | Type | Role | Project relevance |
| --- | --- | --- | --- |
| `category_id` | TEXT PK | Stable slug | FK on `document_versions`; shelf filter |
| `name` | TEXT UNIQUE | Display name | Partner-facing label |
| `description` | TEXT | Short definition | Classification guidance |

Seeded: `funding`, `regulation`, `pilot`, `research`, `news`, `standards`, `other`. Classification attaches to the **version**, so a new edition can change shelf without rewriting the document row.

---

### 3.3 `source_categories`

Site-type labels for publishers (from the starter sheet), without free text on every source row.

| Column | Type | Role | Project relevance |
| --- | --- | --- | --- |
| `source_category_id` | TEXT PK | Stable slug | FK on `sources`; crawl / filter by site type |
| `name` | TEXT UNIQUE | Display name | Matches sheet wording |
| `description` | TEXT | Optional notes | Clarify ambiguous types |

Examples: `industry-association`, `funder-innovation-ecosystem`, `standard-protocol`.

---

### 3.4 `tags`

One row per tag string. Join tables attach tags; no JSON arrays on parents.

| Column | Type | Role | Project relevance |
| --- | --- | --- | --- |
| `tag_id` | INTEGER PK | Surrogate key | Stable join key for M:N tables |
| `tag` | TEXT UNIQUE | Canonical string | Filter / citation chips; no spelling drift |
| `created_at` | TEXT | Insert time | Vocabulary audit |

---

### 3.5 `sources`

Allow-list of publishers plus crawl plan. Documents hang off an approved source.

| Column | Type | Role | Project relevance |
| --- | --- | --- | --- |
| `source_id` | TEXT PK | Publisher id | Provenance key on documents (e.g. `CA-04`, `BC-05`, `STD-05`) |
| `organization` | TEXT | Human name | Citation label |
| `discovery_url` | TEXT | Entry URL | Crawl / discovery start |
| `jurisdiction_id` | TEXT FK | Place shelf | Publisher geography filter |
| `rank` | INTEGER | Crawl priority | Ops ordering (`0` = first) |
| `source_category_id` | TEXT FK | Site type | Shelf without free text |
| `resource_area` | TEXT | Coverage notes | What ingest should expect |
| `content_to_collect` | TEXT | Intended content | Operator brief for crawl |
| `selected_for_mvp` | INTEGER 0/1 | MVP flag | First crawl set |
| `fetch_method` | TEXT | Fetch mode | `rss` \| `html` \| `pdf` \| `api` \| `manual` |
| `tos_notes` | TEXT | Terms / robots | Legal ops before scheduled crawl |
| `owner` | TEXT | Ops owner | Handoff accountability |
| `team_notes` | TEXT | Internal notes | Rank / rationale |
| `created_at` | TEXT | Insert time | Audit |

Examples: VGIC (`CA-04`), NorthX (`BC-05`), OpenADR Alliance (`STD-05`). Free-text jurisdiction / category / JSON tags from v1 are replaced by FKs and `source_suggested_tags`.

---

### 3.6 `source_suggested_tags`

Many-to-many: tags expected from a publisher before a specific page is ingested.

| Column | Type | Role | Project relevance |
| --- | --- | --- | --- |
| `source_id` | TEXT PK/FK | Publisher | Which source suggests the tag |
| `tag_id` | INTEGER PK/FK | Vocabulary entry | Sticky default tags for filters |

Composite PK `(source_id, tag_id)`. Example: NorthX (`BC-05`) ↔ funding, commercialization, climate tech, BC, Canada.

---

### 3.7 `documents`

Stable identity for one logical page / URL. Cite one `doc_id` across stacked text versions.

| Column | Type | Role | Project relevance |
| --- | --- | --- | --- |
| `doc_id` | TEXT PK | Logical id | Citation anchor across versions and chunks |
| `source_id` | TEXT FK | Publisher | Provenance root |
| `canonical_url` | TEXT | Stable URL | Citations + dedupe (`UNIQUE` with `source_id`) |
| `title` | TEXT | Display title | UI and footnotes |
| `publisher` | TEXT | Page publisher string | Shown on citations |
| `jurisdiction_id` | TEXT FK | Doc place shelf | May match source shelf |
| `content_type` | TEXT | Payload type | Parser choice (`html` / `pdf`) |
| `language` | TEXT | Language code | Retrieval filters (default `en`) |
| `is_time_sensitive` | INTEGER 0/1 | Change-tracking gate | TimelyRAG: `1` pages get prioritized re-fetch and version bumps |
| `created_at` | TEXT | First registration | Audit |
| `updated_at` | TEXT | Last metadata update | Audit |

There is **no** `current_version` column. Latest edition is derived: `document_versions.status = 'active'` (or view `v_document_current`).

Example: `CA-04:vgic-vgi-policy-brief` under VGIC, `is_time_sensitive = 1`. Heuristic in the mock: Regulation / Standards pages tend to be time-sensitive; Funding / News / Pilot / Research typically are not.

---

### 3.8 `document_versions`

Append-only full-text editions. Core of TimelyRAG: never overwrite a prior snapshot.

| Column | Type | Role | Project relevance |
| --- | --- | --- | --- |
| `doc_id` | TEXT PK/FK | Parent document | Ties photocopy to logical page |
| `version` | INTEGER PK | Edition number (≥ 1) | Versioning spine for citations |
| `supersedes_version` | INTEGER | Self-FK to prior edition | Replace chain (`NULL` on first edition) |
| `published_at` | TEXT | Publisher publish time | Citation date |
| `retrieved_at` | TEXT | Fetch time | Crawl audit; TimelyRAG retrieve stamp |
| `valid_from` | TEXT | Validity window start | Time-aware retrieval |
| `valid_to` | TEXT | Validity end; `NULL` = current | Closed when superseded |
| `content_hash` | TEXT | SHA-256 of stored text | Change detection; same hash → no new edition |
| `etag` | TEXT | HTTP ETag | Cheap revalidation on re-fetch |
| `last_modified_http` | TEXT | HTTP Last-Modified | Cache / crawl helpers |
| `raw_text` | TEXT | Full snapshot body | Source of truth for quotes and chunking |
| `status` | TEXT | Lifecycle | `active` \| `superseded` \| `withdrawn` \| `stub` |
| `content_category_id` | TEXT FK | Content shelf | Edition-level classification |
| `student_category` | TEXT | Finer free label | e.g. `policy-brief` under Regulation |
| `classification_confidence` | REAL | Score in `[0,1]` | Classifier output when present |
| `notes` | TEXT | Operator notes | Why a version exists |
| `created_at` | TEXT | Row insert time | Audit |

**Rules:** (1) Same `content_hash` → do not invent a new edition. (2) Time-sensitive bump → insert version N; mark prior `superseded`; close prior `valid_to`; set `supersedes_version`; write an `updated` event. (3) Non-time-sensitive pages typically stay at v1 with `valid_to` NULL.

Example (VGIC brief): v1 superseded with closed `valid_to`; v2 active, `supersedes_version = 1`, `valid_to` NULL, `content_category_id = regulation`.

---

### 3.9 `document_version_tags`

Many-to-many tags on a **specific edition**, so filters can differ between editions of the same page.

| Column | Type | Role | Project relevance |
| --- | --- | --- | --- |
| `doc_id` | TEXT PK/FK | Edition key part | Which page |
| `version` | INTEGER PK/FK | Edition key part | Edition-scoped tags |
| `tag_id` | INTEGER PK/FK | Vocabulary entry | Tag chip for that photocopy |

PK `(doc_id, version, tag_id)`. Example: VGIC brief v2 ↔ cybersecurity, depot, VGI, California, policy.

---

### 3.10 `document_change_events`

Audit trail: proves create / update / withdraw / restore with before/after hashes (no silent overwrite).

| Column | Type | Role | Project relevance |
| --- | --- | --- | --- |
| `event_id` | INTEGER PK | Sequence | Stable audit id |
| `doc_id` | TEXT FK | Which page | Scope of the change |
| `from_version` | INTEGER | Prior edition | `NULL` on create |
| `to_version` | INTEGER | Resulting edition | What became current |
| `detected_at` | TEXT | Detection time | Ops timeline |
| `change_kind` | TEXT | Event type | `created` \| `updated` \| `withdrawn` \| `restored` |
| `content_hash_before` | TEXT | Hash before | Proves prior bytes |
| `content_hash_after` | TEXT | Hash after | Must match the version row |
| `summary` | TEXT | Short log line | Human-readable audit |

---

### 3.11 `chunks`

Passage-level slices for retrieval. Slim by design: citation, jurisdiction, dates, and tags are joined from documents/versions (or copied into Qdrant at embed time), not re-stored on every slice.

| Column | Type | Role | Project relevance |
| --- | --- | --- | --- |
| `chunk_id` | TEXT PK | Passage id | Stable id for embeddings |
| `doc_id` | TEXT FK | Parent document | FK part → `document_versions` |
| `doc_version` | INTEGER FK | Which edition was chunked | Must track the active edition |
| `chunk_index` | INTEGER | Order in edition (≥ 0) | Reconstruct reading order |
| `text` | TEXT | Passage body | What retrieval returns |
| `token_estimate` | INTEGER | Approx tokens | Context-window packing |
| `content_hash` | TEXT | Chunk SHA-256 | Re-embed / dedupe without rewriting siblings |

`UNIQUE (doc_id, doc_version, chunk_index)`. DDL owned with Schema v2; rows filled by the RAG lane.

---

### 3.12 `embeddings`

One vector metadata row per `(chunk_id, model)`. Vector bytes live in Qdrant; SQL stores the point id.

| Column | Type | Role | Project relevance |
| --- | --- | --- | --- |
| `chunk_id` | TEXT PK/FK | Which passage | Parent chunk |
| `model` | TEXT PK | Embedding model name | Multiple models side by side |
| `embedding_id` | TEXT | Vector-store point id | Join SQL ↔ Qdrant hit |
| `dimensions` | INTEGER | Vector width | Validate model expectations |
| `created_at` | TEXT | Embed time | Audit / GC older models |

At embed time, copy `retrieved_at`, `valid_from`, `valid_to`, `is_time_sensitive`, and citation ids into the Qdrant payload. Hybrid ranking (`α·semantic + (1−α)·time_score`) is application logic, not a SQL column.

---

### 3.13 View `v_document_current`

Not a table. Joins each document to its active version (`status = 'active'`). Exposes `current_version` as an alias of `v.version` — derived, not stored on `documents`.

Useful fields: document citation columns (`doc_id`, `source_id`, `canonical_url`, `title`, `publisher`, `jurisdiction_id`, `is_time_sensitive`) plus active version fields (`current_version`, `status`, `published_at`, `retrieved_at`, `valid_from`, `valid_to`, `content_hash`, `content_category_id`, `student_category`).

---

## 4. Relationships

Schema v2 has twelve foreign-key relationships. Most are **one-to-many (1 : N)**. Tags use **many-to-many (M : N)** join tables. Versions may optionally reference one prior edition (**0..1 supersede**). Read the ERD left-to-right / top-to-bottom as: shelves → publisher → page → edition → slices → vectors.

### 4.1 Quick index

| # | Parent → child | Cardinality | FK / join |
| --- | --- | --- | --- |
| 1 | `jurisdictions` → `sources` | 1 : N | `sources.jurisdiction_id` |
| 2 | `jurisdictions` → `documents` | 1 : N | `documents.jurisdiction_id` |
| 3 | `source_categories` → `sources` | 1 : N | `sources.source_category_id` |
| 4 | `content_categories` → `document_versions` | 1 : N | `document_versions.content_category_id` |
| 5 | `sources` → `documents` | 1 : N | `documents.source_id` |
| 6 | `documents` → `document_versions` | 1 : N | `document_versions.doc_id` |
| 7 | `documents` → `document_change_events` | 1 : N | `document_change_events.doc_id` |
| 8 | `document_versions` → prior `document_versions` | 0..1 | `(doc_id, supersedes_version)` |
| 9 | `sources` ↔ `tags` | M : N | `source_suggested_tags` PK `(source_id, tag_id)` |
| 10 | `document_versions` ↔ `tags` | M : N | `document_version_tags` PK `(doc_id, version, tag_id)` |
| 11 | `document_versions` → `chunks` | 1 : N | `(chunks.doc_id, chunks.doc_version)` |
| 12 | `chunks` → `embeddings` | 1 : N | `embeddings.chunk_id` (+ `model` in PK) |

### 4.2 Lookups → publishers and pages (1 : N)

**1. `jurisdictions` → `sources`**

- **FK:** `sources.jurisdiction_id` → `jurisdictions.jurisdiction_id`
- **Meaning:** One geography shelf holds many approved publishers. Filters and citations stay shelf-correct (e.g. `bc` → NorthX `BC-05`; `us-ca` → VGIC `CA-04`; `intl` → OpenADR `STD-05`).

**2. `jurisdictions` → `documents`**

- **FK:** `documents.jurisdiction_id` → `jurisdictions.jurisdiction_id`
- **Meaning:** Each logical page hangs on one place shelf. The page shelf usually matches the publisher’s shelf but is stored on the document so citations remain correct if needed independently.

**3. `source_categories` → `sources`**

- **FK:** `sources.source_category_id` → `source_categories.source_category_id`
- **Meaning:** Site-type labels (utility, funder, standard body, industry association, …) without free-text drift on every source row. Example: `industry-association` → VGIC; `funder-innovation-ecosystem` → NorthX; `standard-protocol` → OpenADR.

**4. `content_categories` → `document_versions`**

- **FK:** `document_versions.content_category_id` → `content_categories.category_id`
- **Meaning:** Content shelf (Funding / Regulation / Standards / …) lives on the **edition**, not the document row, so classification can change when a new photocopy is ingested without rewriting the stable `doc_id`.

### 4.3 Publisher → page → edition → audit (1 : N)

**5. `sources` → `documents`**

- **FK:** `documents.source_id` → `sources.source_id`
- **Meaning:** Provenance root. Every citable page belongs to one approved publisher. One publisher can own many pages over time (e.g. OpenADR `STD-05` can accumulate protocol/PDF pages; VGIC owns `CA-04:vgic-vgi-policy-brief`).

**6. `documents` → `document_versions`**

- **FK:** `document_versions.doc_id` → `documents.doc_id`  
- **PK on child:** `(doc_id, version)`
- **Meaning:** Stable page identity with append-only text editions. Citations keep one `doc_id` while TimelyRAG stacks dated photocopies (e.g. VGIC brief versions 1 and 2).

**7. `documents` → `document_change_events`**

- **FK:** `document_change_events.doc_id` → `documents.doc_id`
- **Meaning:** Audit that the store recorded creates/updates/withdrawals with before/after hashes. Partners can see that text was not silently overwritten (e.g. VGIC brief: `created` → v1, then `updated` 1→2).

### 4.4 Version supersede (0..1 self-link)

**8. `document_versions` → prior `document_versions`**

- **FK:** `(document_versions.doc_id, document_versions.supersedes_version)` → `(document_versions.doc_id, document_versions.version)`
- **Cardinality:** optional — at most one prior edition; first edition has `supersedes_version` NULL
- **Meaning:** Edition N may name the edition it replaced. On a time-sensitive bump: insert version N; set `supersedes_version` to N−1; mark prior `status = 'superseded'`; close prior `valid_to`. Example: VGIC brief v2 has `supersedes_version = 1`; v1 has `status = superseded`.

This is not a separate table. The self-FK on `supersedes_version` is the replace chain used by TimelyRAG and by change-event logging.

### 4.5 Tags (M : N via join tables)

Many-to-many cannot be stored as a single FK on either side without repeating rows. Join tables carry composite primary keys and FKs to both parents.

**9. `sources` ↔ `tags` via `source_suggested_tags`**

- **Join PK / FKs:** `(source_id, tag_id)`  
  - `source_id` → `sources.source_id`  
  - `tag_id` → `tags.tag_id`
- **Meaning:** Sticky tags expected from a publisher before a specific page is ingested. One tag can sit on many publishers; one publisher can suggest many tags. Example: NorthX (`BC-05`) ↔ funding, NorthX, commercialization, climate tech, BC, Canada.

**10. `document_versions` ↔ `tags` via `document_version_tags`**

- **Join PK / FKs:** `(doc_id, version, tag_id)`  
  - `(doc_id, version)` → `document_versions(doc_id, version)`  
  - `tag_id` → `tags.tag_id`
- **Meaning:** Tags attach to a **specific edition**, so April and September photocopies of the same page can filter differently. Example: VGIC brief v2 ↔ cybersecurity, depot, VGI, California, policy.

### 4.6 RAG layer (1 : N)

DDL for these tables is part of Schema v2; rows are filled by the chunk/embed pipeline.

**11. `document_versions` → `chunks`**

- **FK:** `(chunks.doc_id, chunks.doc_version)` → `(document_versions.doc_id, document_versions.version)`
- **Meaning:** One edition is sliced into many slim search passages. Chunks must point at the edition that was chunked (typically the active version), not at the document alone.

**12. `chunks` → `embeddings`**

- **FK:** `embeddings.chunk_id` → `chunks.chunk_id`  
- **PK on child:** `(chunk_id, model)`
- **Meaning:** Same chunk text can have one vector metadata row per embedding model. Vector bytes live in Qdrant; SQL stores `embedding_id` (point id) and `dimensions`. Re-embed under a new model without rewriting chunk text.

### 4.7 How the graph is used end-to-end

```
jurisdictions / source_categories / content_categories / tags   (lookups)
        ↓
     sources  ──M:N──  source_suggested_tags  ──  tags
        ↓
     documents  (is_time_sensitive, jurisdiction_id, source_id)
        ↓
 document_versions  (raw_text, content_hash, TimelyRAG dates, status)
        ├── 0..1 supersedes prior version
        ├── M:N document_version_tags ── tags
        ├── 1:N document_change_events
        ↓
     chunks  (slim slices of one version)
        ↓
     embeddings  (chunk_id, model → Qdrant point id)
```

- **Citations** walk `sources` → `documents` → `document_versions` (plus jurisdiction / category names).
- **TimelyRAG / versioning** use `is_time_sensitive`, version validity columns, `status`, the supersede self-FK, and `document_change_events`.
- **Filters** use lookup FKs and the two tag join tables.
- **Retrieval handoff** hangs slim `chunks` and per-model `embeddings` under a version; Qdrant payloads copy time metadata at embed time.

There is no stored “current version” pointer on `documents`. Current edition is derived (`status = 'active'` or view `v_document_current`).

---

## 5. ERD

Entity-relationship diagram for Schema v2:

![Schema v2 ERD](erd-v2.png)

File: [`erd-v2.png`](erd-v2.png) (this folder). Mermaid/PNG may label the version column `ver`; the live column name is `version`.
