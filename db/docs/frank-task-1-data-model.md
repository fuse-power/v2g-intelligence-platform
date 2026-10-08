# Task 1 Data Model — Schema v2 (TimelyRAG)

**Frank Amankwah**  
**Fuse / V2G Intelligence Platform Capstone**  
**Lane:** Task 1 — Database & storage schema  
**Schema:** v2 (live)  
**Live store:** [`artifacts/v2g.sqlite3`](../artifacts/v2g.sqlite3)  
**DDL:** [`artifacts/ddl-v2-timelyrag.sqlite.sql`](../artifacts/ddl-v2-timelyrag.sqlite.sql) · [`artifacts/ddl-v2-timelyrag.sqlserver.sql`](../artifacts/ddl-v2-timelyrag.sqlserver.sql)  
**ERD:** [`artifacts/frank-task-1-erd-v2.png`](../artifacts/frank-task-1-erd-v2.png)  
**Companions:** [Schema design](frank-task-1-schema-v2-timelyrag.md) · [Blueprint](frank-task-1-blueprint-erd-v2.md) · [Relations brief](frank-task-1-erd-relations-explained.md)  
**PDF:** [`artifacts/frank-task-1-data-model.pdf`](../artifacts/frank-task-1-data-model.pdf)

This document formalizes the **existing** Schema v2. It does not invent tables. Counts below were spot-checked against the live SQLite file.

---

## 1. Purpose / scope

Schema v2 is the **relational document store** for public V2G / VGI material (funding, regulation, pilots, research, standards, news) so the Capstone can deliver **cited, time-aware answers** via TimelyRAG.

| Goal | What the model provides |
| --- | --- |
| **Provenance** | Approved `sources` → stable `documents` → dated `document_versions` |
| **Citations** | `doc_id`, version, publisher, URL, jurisdiction travel with later RAG answers |
| **TimelyRAG** | Authoritative `retrieved_at`, `valid_from`, `valid_to` on versions; `is_time_sensitive` gates change tracking |
| **Normalization** | Jurisdiction, content category, source category, and tags in lookup/join tables (3NF-ish) |
| **Handoff** | Task 2 (crawl), Task 3 (classify), Task 4 (chunk/embed/rank), Task 5 (UI) share one spine |

**In scope (Task 1):** twelve tables + view `v_document_current`; SQLite local + Azure SQL / SQL Server portability; slim `chunks` / `embeddings` DDL (empty until Task 4).

**Out of scope:** Qdrant vector bytes, auth/users, live crawl scheduling, classifier training, Streamlit UI — see §9.

### Live row counts (`artifacts/v2g.sqlite3`)

| Table | Rows | Table | Rows |
| --- | ---: | --- | ---: |
| `jurisdictions` | 4 | `documents` | 18 |
| `content_categories` | 7 | `document_versions` | 19 |
| `source_categories` | 15 | `document_version_tags` | 89 |
| `tags` | 83 | `document_change_events` | 19 |
| `sources` | 20 | `chunks` | 0 |
| `source_suggested_tags` | 97 | `embeddings` | 0 |

View `v_document_current`: **18** rows (one active version per document). Five documents have `is_time_sensitive = 1`.

---

## 2. Conceptual model

Think of the store as a **filing cabinet for pages Fuse may cite**, not a scratch notepad.

| Real world | Entity |
| --- | --- |
| Geography / policy shelf (BC, US/CA, …) | `jurisdictions` |
| Content shelf (Funding, Regulation, …) | `content_categories` |
| Site-type label (utility, association, …) | `source_categories` |
| Tag vocabulary (“VGI”, “funding”, …) | `tags` |
| Approved publisher (VGIC, NorthX, OpenADR, …) | `sources` |
| Sticky tags expected from a publisher | `source_suggested_tags` |
| One logical page / URL | `documents` |
| Dated photocopy of that page | `document_versions` |
| Tags on a photocopy | `document_version_tags` |
| “Edition 2 replaced edition 1” | `document_change_events` + `supersedes_version` |
| Highlighted search slice | `chunks` (Task 4) |
| Vector point under an embedding model | `embeddings` (Task 4) → Qdrant |

### Mermaid ER (Schema v2 — no invented tables)

```mermaid
erDiagram
    jurisdictions ||--o{ sources : "jurisdiction_id"
    jurisdictions ||--o{ documents : "jurisdiction_id"
    source_categories ||--o{ sources : "source_category_id"
    content_categories ||--o{ document_versions : "content_category_id"
    sources ||--o{ documents : "source_id"
    sources ||--o{ source_suggested_tags : "source_id"
    tags ||--o{ source_suggested_tags : "tag_id"
    tags ||--o{ document_version_tags : "tag_id"
    documents ||--o{ document_versions : "doc_id"
    documents ||--o{ document_change_events : "doc_id"
    document_versions ||--o| document_versions : "supersedes"
    document_versions ||--o{ document_version_tags : "doc_id,version"
    document_versions ||--o{ chunks : "doc_id,version"
    chunks ||--o{ embeddings : "chunk_id"

    jurisdictions {
        TEXT jurisdiction_id PK
        TEXT name UK
    }
    content_categories {
        TEXT category_id PK
        TEXT name UK
    }
    source_categories {
        TEXT source_category_id PK
        TEXT name UK
    }
    tags {
        INTEGER tag_id PK
        TEXT tag UK
    }
    sources {
        TEXT source_id PK
        TEXT jurisdiction_id FK
        TEXT source_category_id FK
    }
    documents {
        TEXT doc_id PK
        TEXT source_id FK
        TEXT jurisdiction_id FK
        INTEGER is_time_sensitive
    }
    document_versions {
        TEXT doc_id PK_FK
        INTEGER version PK
        TEXT valid_from
        TEXT valid_to
        TEXT retrieved_at
        TEXT content_category_id FK
        TEXT status
    }
    chunks {
        TEXT chunk_id PK
        TEXT doc_id FK
        INTEGER doc_version FK
        TEXT text
    }
    embeddings {
        TEXT chunk_id PK_FK
        TEXT model PK
        TEXT embedding_id
    }
```

Rendered partner ERD: [`artifacts/frank-task-1-erd-v2.png`](../artifacts/frank-task-1-erd-v2.png) (column `version` labeled `ver` in the PNG for Mermaid; live column remains `version`).

---

## 3. Logical model

### 3.1 Entities and key attributes

| Entity | Key attributes (logical) |
| --- | --- |
| **Jurisdiction** | Stable slug id, display name |
| **Content category** | Id + name (Funding … Other) |
| **Source category** | Id + site-type name from starter sheet |
| **Tag** | Surrogate id + canonical string |
| **Source** | Publisher id, org name, discovery URL, rank, MVP flag, fetch method; FKs to jurisdiction + source category |
| **Document** | Stable `doc_id`, canonical URL, title, publisher, content type, language, **`is_time_sensitive`**; FKs to source + jurisdiction. **No** `current_version` |
| **Document version** | Composite identity `(doc_id, version)`; raw text; SHA-256 hash; status; TimelyRAG dates; optional supersede pointer; FK to content category |
| **Change event** | Audit: created / updated / withdrawn / restored with before/after hashes |
| **Chunk** | Slim: owning version, index, text, token estimate, content hash |
| **Embedding** | `(chunk_id, model)` → Qdrant point id + dimensions |

### 3.2 Relationships and cardinalities

| Relationship | Cardinality | Notes |
| --- | --- | --- |
| Jurisdiction → Sources | 1 : N | e.g. `us-ca` → VGIC (`CA-04`) |
| Jurisdiction → Documents | 1 : N | page shelf may match source shelf |
| Source category → Sources | 1 : N | e.g. `industry-association` |
| Content category → Versions | 1 : N | e.g. `regulation` |
| Source → Documents | 1 : N | one publisher, many pages |
| Sources ↔ Tags | M : N | via `source_suggested_tags` |
| Document → Versions | 1 : N | append-only editions |
| Document → Change events | 1 : N | audit trail |
| Version → prior Version | 0..1 | `supersedes_version` self-FK |
| Versions ↔ Tags | M : N | via `document_version_tags` |
| Version → Chunks | 1 : N | Task 4 |
| Chunk → Embeddings | 1 : N | one row per embedding model |

### 3.3 Normalization decisions (3NF-ish)

| Decision | Rationale |
| --- | --- |
| Lookups for jurisdiction / categories / tags | One canonical label; no `California` vs `United States / California` drift |
| Tags via join tables | Avoid JSON/`TEXT[]` arrays; filterable M:N |
| Source category on `sources` only | Removed denorm copy from versions |
| Drop `documents.current_version` | Latest = `status = 'active'` (or max version / view) — no pointer to keep honest |
| Slim `chunks` | Citation, jurisdiction, dates, tags joined or copied to Qdrant at embed time |
| `embeddings` separate from `chunks` | Re-embed under a new `model` without rewriting chunk text |
| TimelyRAG dates on versions only | Authoritative validity window lives with the photocopy |

Business rules that shape the logical model:

1. Same `content_hash` → do not invent a silent new edition.
2. Time-sensitive bump → insert version N; prior `status = 'superseded'`; close prior `valid_to`; set `supersedes_version`; write `updated` event.
3. Non-time-sensitive → typically stay at version 1 with `valid_to` NULL.
4. Status domain: `active` \| `superseded` \| `withdrawn` \| `stub`.

---

## 4. Physical model

### 4.1 Engines

| Layer | Choice | File |
| --- | --- | --- |
| Capstone local | **SQLite** | `artifacts/v2g.sqlite3` (+ mirror `v2g-v2.sqlite3`) |
| Azure / group port | **SQL Server / Azure SQL** | `artifacts/ddl-v2-timelyrag.sqlserver.sql` |
| Optional draft | Postgres | `artifacts/ddl-v2-timelyrag.postgres.sql` |

Same logical tables and keys; types differ by engine.

### 4.2 Type map (SQLite → SQL Server)

| SQLite | SQL Server / Azure SQL |
| --- | --- |
| `TEXT` ids/labels | `NVARCHAR(n)` sized per DDL |
| `TEXT` long body (`raw_text`, `chunks.text`) | `NVARCHAR(MAX)` |
| `INTEGER` 0/1 flags | `BIT` |
| `INTEGER` counters / version | `INT` |
| `INTEGER PRIMARY KEY AUTOINCREMENT` | `INT IDENTITY(1,1)` |
| `REAL` | `REAL` |
| ISO-8601 `TEXT` timestamps | `DATETIME2(3)` (UTC) |
| `UNIQUE (source_id, canonical_url)` | same; `canonical_url` capped at `NVARCHAR(768)` for Azure index key limit |

### 4.3 Primary keys, foreign keys, indexes

**PKs**

| Table | PK |
| --- | --- |
| `jurisdictions` | `jurisdiction_id` |
| `content_categories` | `category_id` |
| `source_categories` | `source_category_id` |
| `tags` | `tag_id` |
| `sources` | `source_id` |
| `source_suggested_tags` | `(source_id, tag_id)` |
| `documents` | `doc_id` |
| `document_versions` | `(doc_id, version)` |
| `document_version_tags` | `(doc_id, version, tag_id)` |
| `document_change_events` | `event_id` |
| `chunks` | `chunk_id` |
| `embeddings` | `(chunk_id, model)` |

**Notable FKs:** `sources` → jurisdictions, source_categories; `documents` → sources, jurisdictions; `document_versions` → documents, content_categories, self `(doc_id, supersedes_version)`; join tables → parents; `chunks` → `(doc_id, version)`; `embeddings` → `chunks`.

**Indexes (both DDLs):**

| Index | On |
| --- | --- |
| `idx_documents_jurisdiction` | `documents(jurisdiction_id)` |
| `idx_documents_time_sensitive` | `documents(is_time_sensitive)` |
| `idx_doc_versions_hash` | `document_versions(content_hash)` |
| `idx_doc_versions_published` | `document_versions(published_at)` |
| `idx_doc_versions_retrieved` | `document_versions(retrieved_at)` |
| `idx_doc_versions_category` | `document_versions(content_category_id)` |
| `idx_doc_versions_status` | `document_versions(status)` |
| `idx_doc_versions_valid_to` | `document_versions(valid_to)` |
| `idx_chunks_doc` | `chunks(doc_id, doc_version)` |
| `idx_embeddings_model` | `embeddings(model)` |
| `idx_embeddings_point` | `embeddings(embedding_id)` |

Also: `UNIQUE (source_id, canonical_url)` on documents; `UNIQUE (doc_id, doc_version, chunk_index)` on chunks.

### 4.4 View `v_document_current`

Joins each document to its **active** version (`status = 'active'`). Exposes `current_version` as an alias of `v.version` — derived, not a stored column on `documents`.

```sql
-- SQLite / conceptual
SELECT d.doc_id, d.source_id, d.canonical_url, d.title, d.publisher,
       d.jurisdiction_id, d.is_time_sensitive,
       v.version AS current_version, v.status,
       v.published_at, v.retrieved_at, v.valid_from, v.valid_to,
       v.content_hash, v.content_category_id, v.student_category
FROM documents d
JOIN document_versions v
  ON v.doc_id = d.doc_id AND v.status = 'active';
```

Live mock: 18 active versions ↔ 18 view rows.

---

## 5. Entity catalog

Every table in Schema v2.

### Lookups

| Table | Purpose | PK | Important FKs / notes |
| --- | --- | --- | --- |
| **`jurisdictions`** | Canonical geography / policy shelves | `jurisdiction_id` | Live: `bc`, `ca`, `intl`, `us-ca` |
| **`content_categories`** | Content shelves | `category_id` | Seeded: funding, regulation, pilot, research, news, standards, other |
| **`source_categories`** | Site-type labels from starter sheet | `source_category_id` | e.g. `industry-association`, `funder-innovation-ecosystem` |
| **`tags`** | Canonical tag vocabulary | `tag_id` | UNIQUE `tag`; 83 rows live |

### Core corpus

| Table | Purpose | PK | Important FKs / columns |
| --- | --- | --- | --- |
| **`sources`** | Approved publishers Fuse may read | `source_id` | → jurisdictions, source_categories; `rank`, `selected_for_mvp`, `fetch_method` |
| **`source_suggested_tags`** | M:N sticky tags for a publisher | `(source_id, tag_id)` | → sources, tags |
| **`documents`** | Stable logical page identity | `doc_id` | → sources, jurisdictions; `canonical_url`, `is_time_sensitive`; **no** `current_version` |
| **`document_versions`** | Append-only text snapshots + TimelyRAG dates | `(doc_id, version)` | → documents, content_categories; self-FK supersedes; `raw_text`, `content_hash`, `status`, `valid_*`, `retrieved_at` |
| **`document_version_tags`** | M:N tags on an edition | `(doc_id, version, tag_id)` | → document_versions, tags |
| **`document_change_events`** | Audit trail | `event_id` | → documents; `change_kind`, from/to version, hashes |

### RAG-ready (DDL owned by Task 1; rows by Task 4)

| Table | Purpose | PK | Important FKs / columns |
| --- | --- | --- | --- |
| **`chunks`** | Slim text slices | `chunk_id` | → document_versions via `(doc_id, doc_version)`; `chunk_index`, `text`, `token_estimate`, `content_hash` |
| **`embeddings`** | Chunk ↔ model ↔ Qdrant point | `(chunk_id, model)` | → chunks; `embedding_id`, `dimensions`, `created_at` |

### View

| Object | Purpose |
| --- | --- |
| **`v_document_current`** | Document + active version fields for “what is current?” queries |

---

## 6. Relationship matrix

| From | To | Cardinality | Join key(s) |
| --- | --- | --- | --- |
| `jurisdictions` | `sources` | 1 : N | `jurisdiction_id` |
| `jurisdictions` | `documents` | 1 : N | `jurisdiction_id` |
| `source_categories` | `sources` | 1 : N | `source_category_id` |
| `content_categories` | `document_versions` | 1 : N | `content_category_id` |
| `sources` | `documents` | 1 : N | `source_id` |
| `sources` ↔ `tags` | via `source_suggested_tags` | M : N | `(source_id, tag_id)` |
| `documents` | `document_versions` | 1 : N | `doc_id` |
| `documents` | `document_change_events` | 1 : N | `doc_id` |
| `document_versions` | `document_versions` | 0..1 supersede | `(doc_id, supersedes_version)` |
| `document_versions` ↔ `tags` | via `document_version_tags` | M : N | `(doc_id, version, tag_id)` |
| `document_versions` | `chunks` | 1 : N | `(doc_id, version)` → `(doc_id, doc_version)` |
| `chunks` | `embeddings` | 1 : N | `chunk_id` (+ `model` in PK) |

---

## 7. Data lifecycle mapping

**Path:** ingest → version → chunk → embed

```
[Lookups seeded]
      ↓
sources ──(M:N)── source_suggested_tags ── tags
      ↓
documents  (is_time_sensitive, canonical_url, jurisdiction_id)
      ↓
document_versions  (raw_text, content_hash, TimelyRAG dates, status)
      ├── document_version_tags ── tags
      ├── document_change_events
      ↓
chunks  (slim slices of one version)          ← Task 4
      ↓
embeddings (chunk_id, model → Qdrant point)   ← Task 4
      ↓
Qdrant payload copies valid_from / valid_to / retrieved_at / is_time_sensitive
```

| Stage | Owner | Writes |
| --- | --- | --- |
| **1. Seed lookups** | Task 1 / ops | jurisdictions, categories, tags |
| **2. Register source** | Task 1 / 2 | `sources` (+ suggested tags) |
| **3. Ingest page** | Task 2 | `documents` + version 1 + `created` event + version tags |
| **4. Classify** | Task 3 | `content_category_id`, optional `student_category`, `classification_confidence` |
| **5. Re-fetch / supersede** | Task 2 (gated by `is_time_sensitive`) | new version; close prior `valid_to`; `updated` event |
| **6. Chunk** | Task 4 | `chunks` rows for a version |
| **7. Embed** | Task 4 | `embeddings` + Qdrant upsert with copied time metadata |
| **8. Rank** | Task 4 | `α·semantic + (1−α)·time_score` (not a SQL column) |

---

## 8. Sample instance — VGIC policy brief (live)

Populated keys from `artifacts/v2g.sqlite3` for **`CA-04:vgic-vgi-policy-brief`**.

| Layer | Populated values |
| --- | --- |
| **Jurisdiction** | `us-ca` → *United States / California* |
| **Source** | `CA-04` · Vehicle-Grid Integration Council · `industry-association` · rank `0` |
| **Document** | `doc_id = CA-04:vgic-vgi-policy-brief` · `is_time_sensitive = 1` · URL `https://www.vgicouncil.org/resources/vgi-policy-brief-2026` · title *Advancing Vehicle-Grid Integration in California (September 2026 edition)* |
| **Version 1** | `status = superseded` · `valid_from = 2026-04-10T17:00:00Z` · `valid_to = 2026-09-02T18:00:00Z` · `content_category_id = regulation` · hash `fb6e61dffac9ada5…` |
| **Version 2** | `status = active` · `supersedes_version = 1` · `valid_from = 2026-09-02T18:00:00Z` · `valid_to` NULL · hash `96980beafe1be74c…` |
| **Tags (v2)** | California, VGI, cybersecurity, depot, policy |
| **Change events** | `created` → v1; `updated` 1→2 |
| **Chunks / embeddings** | empty (Task 4) |

`v_document_current` returns this document with `current_version = 2`.

### NorthX path (source ready; document not yet in mock)

Rank-1 source **`BC-05`** (NorthX Climate Tech) already exists: jurisdiction `bc`, category `funder-innovation-ecosystem`, suggested tags include NorthX, funding, commercialization, climate tech. When Task 2 ingests a call/guide page:

1. Reuse `source_id = BC-05` (do not invent a second publisher).
2. Insert `documents` with e.g. `BC-05:<slug>`, `jurisdiction_id = bc`, typically `is_time_sensitive = 0`.
3. Insert `document_versions` v1 (`status = active`, `valid_to` NULL, category often `funding`).
4. Attach tags via `document_version_tags`; write `created` event.
5. Task 4 chunks + embeds; Qdrant gets copied validity metadata.

---

## 9. Out of scope

| Concern | Where it lives instead |
| --- | --- |
| **Qdrant vector bytes / collections** | Task 4 vector store (SQL only stores point id + model) |
| **Hybrid rank math** (`α·semantic + (1−α)·time_score`) | Task 4 RAG layer |
| **Question time-period extraction** | Task 4 query layer |
| **Auth / users / roles** | Not in Schema v2 |
| **Live crawl scheduler / robots / rate limits** | Task 2 ops |
| **Classifier model training** | Task 3 (may write confidence onto versions) |
| **Streamlit / product UI** | Task 5 |
| **New tables beyond this catalog** | Not part of Task 1 deliverable |

**Explicit boundary:** TimelyRAG validity is authoritative in SQL on `document_versions`. At embed time, Task 4 **copies** dates into Qdrant payload — slim `chunks` must not re-grow denormalized citation or validity columns.

---

## 10. Links — ERD, DDLs, companions

| Artifact | Path |
| --- | --- |
| **ERD PNG** | [`artifacts/frank-task-1-erd-v2.png`](../artifacts/frank-task-1-erd-v2.png) |
| **SQLite DDL** | [`artifacts/ddl-v2-timelyrag.sqlite.sql`](../artifacts/ddl-v2-timelyrag.sqlite.sql) |
| **SQL Server / Azure SQL DDL** | [`artifacts/ddl-v2-timelyrag.sqlserver.sql`](../artifacts/ddl-v2-timelyrag.sqlserver.sql) |
| **Postgres DDL (draft)** | [`artifacts/ddl-v2-timelyrag.postgres.sql`](../artifacts/ddl-v2-timelyrag.postgres.sql) |
| **Live DB** | [`artifacts/v2g.sqlite3`](../artifacts/v2g.sqlite3) |
| **Schema design narrative** | [`frank-task-1-schema-v2-timelyrag.md`](frank-task-1-schema-v2-timelyrag.md) |
| **Blueprint + ERD write-up** | [`frank-task-1-blueprint-erd-v2.md`](frank-task-1-blueprint-erd-v2.md) |
| **Relations / partner brief** | [`frank-task-1-erd-relations-explained.md`](frank-task-1-erd-relations-explained.md) |
| **This data model (PDF)** | [`artifacts/frank-task-1-data-model.pdf`](../artifacts/frank-task-1-data-model.pdf) |

---

## Closing (speakable)

Schema v2 is Fuse’s normalized V2G document store: lookup shelves for jurisdiction, categories, and tags; approved sources such as VGIC (`CA-04`) and NorthX (`BC-05`); stable documents; append-only versions with TimelyRAG dates; and slim chunk/embedding tables ready for Task 4. Latest edition is derived from active versions (view `v_document_current`), not a pointer column. The live SQLite file already holds the migrated mock—eighteen documents, nineteen versions, five time-sensitive pages, chunks empty for RAG. That is the Task 1 data model Frank can hand to partners without inventing new tables.
