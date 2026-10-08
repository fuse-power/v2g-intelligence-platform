# Schema v2 + TimelyRAG — Revised Relational Design

**Author lane:** Frank Amankwah (Task 1 — Database & storage schema)  
**Project:** Fuse Capstone — V2G Intelligence Platform  
**Status:** Design + DDL draft (implements TimelyRAG review decisions)  
**Baseline:** current mock `v2g.sqlite3` / `schema/ddl.sqlite.sql` on `cursor/task-1-database-aeb1`  
**DDL drafts:** [`artifacts/ddl-v2-timelyrag.sqlite.sql`](../artifacts/ddl-v2-timelyrag.sqlite.sql), [`artifacts/ddl-v2-timelyrag.postgres.sql`](../artifacts/ddl-v2-timelyrag.postgres.sql)

---

## 0. Paste-ready note for the team

> **Proposed schema changes from TimelyRAG review:** We are normalizing the document store so jurisdiction, content category, and tags live in lookup/join tables instead of being repeated as free text (and instead of JSON tag arrays). `documents.current_version` is dropped—latest edition is derived from `document_versions` (`status = 'active'` / max version). `chunks` is slimmed to chunk-only fields; embedding model + Qdrant point id move to a new `embeddings` table keyed by `(chunk_id, model)`. One `document_versions` table remains for all docs; non-policy material stays at version 1 with no expiry. An `is_time_sensitive` flag on documents gates change-tracking for policies/regulations. TimelyRAG validity (`retrieved_at`, `valid_from`, `valid_to`) stays in SQL on versions; at embed time those dates are copied into **vector metadata** (Qdrant), not denormalized back onto slim chunks. Ranking uses `α·semantic + (1−α)·time_score` with a neutral time score when the doc is not time-sensitive.

---

## 1. Before / after comparison

| Area | Before (v1 / current mock) | After (v2) |
| --- | --- | --- |
| **Jurisdiction** | Free `TEXT` on `sources` and `documents` (inconsistent labels: `California` vs `United States / California`) | `jurisdictions` lookup; `sources.jurisdiction_id`, `documents.jurisdiction_id` FKs |
| **Content category** | Free `TEXT` on `document_versions` (+ copied onto empty `chunks`) | `content_categories` lookup; `document_versions.content_category_id` FK |
| **Source category** | Free `TEXT` on `sources` **and** denormalized onto `document_versions` | Lookup `source_categories`; FK on `sources` only — **removed** from versions |
| **Tags** | JSON/`TEXT[]` on versions (and reserved on chunks); `suggested_tags` JSON on sources | `tags` + `document_version_tags` (+ `source_suggested_tags`) |
| **`canonical_url` / `source_id`** | On `documents` **and** reserved again on `chunks` | Stay on `documents` / `sources` only; chunks join up |
| **Dates on chunks** | Reserved `published_at` / `retrieved_at` on chunks | **Not** on chunks; live on `document_versions`; copied to **Qdrant payload** at embed time |
| **`documents.current_version`** | Integer pointer maintained by app | **Dropped**; derive latest from versions |
| **`chunks`** | Fat citation denorm + `embedding_id` | Slim: `chunk_id`, `doc_id`, `doc_version`, `chunk_index`, `text`, `token_estimate`, `content_hash` |
| **Embeddings** | `chunks.embedding_id` only | New `embeddings` table: `(chunk_id, model)` PK + `embedding_id`, `dimensions`, `created_at` |
| **Versioning** | One `document_versions` table | **Unchanged shape** — still one table for all documents |
| **Time sensitivity** | Implicit via category / ops | Explicit `documents.is_time_sensitive` (0/1) |
| **TimelyRAG dates** | `retrieved_at`, `valid_from`, `valid_to` on versions | Kept; ops close `valid_to` on supersede; ISO-8601; vector metadata carries copies |

---

## 2. Design goals (Frank’s decisions)

1. **One fact, one place** — no repeated jurisdiction / category / tags / URL / source_id / dates on chunks.
2. **Model-swappable embeddings** — re-embed under a new `model` without rewriting chunk text.
3. **TimelyRAG-ready SQL** — validity windows and retrieval timestamps authoritative in `document_versions`; ranking/time logic in the RAG layer (Task 4).
4. **Cheap change tracking** — only `is_time_sensitive = 1` documents need periodic re-fetch / version bumps; others stay version 1 with `valid_to` NULL.

---

## 3. ER narrative

1. **`jurisdictions`** — canonical geographic / policy shelves (e.g. British Columbia, United States / California).
2. **`content_categories`** — content shelves: Funding, Regulation, Pilot, Research, News, Standards, Other.
3. **`source_categories`** — site-type labels from the starter sheet (Industry association, Utility / programs, …).
4. **`tags`** — vocabulary of tag strings; many-to-many via join tables.
5. **`sources`** — approved publishers; FK to jurisdiction + source category; suggested tags via join.
6. **`documents`** — stable logical page identity; FK to source + jurisdiction; `is_time_sensitive`; **no** `current_version`.
7. **`document_versions`** — append-only text snapshots with hash, status, TimelyRAG dates; FK to content category; tags via join. Still **one table for all documents**.
8. **`document_change_events`** — audit trail of created / updated / withdrawn / restored (used heavily when `is_time_sensitive`).
9. **`chunks`** — Task 4 text slices only (slim).
10. **`embeddings`** — one row per `(chunk_id, model)` linking to a Qdrant point id.

Citation and temporal fields for RAG are **joined** from documents/versions (SQL) or **copied into Qdrant point payload** at embed time — never re-stored on slim `chunks`.

### Mermaid ER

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
        TEXT canonical_url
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
        INTEGER chunk_index
        TEXT text
    }
    embeddings {
        TEXT chunk_id PK_FK
        TEXT model PK
        TEXT embedding_id
        INTEGER dimensions
    }
```

---

## 4. Full table list (columns, PKs, FKs)

ISO-8601 UTC strings in SQLite (`TEXT`); map to `TIMESTAMPTZ` in Postgres.

### 4.1 Lookups

#### `jurisdictions`

| Column | Type | Notes |
| --- | --- | --- |
| `jurisdiction_id` | TEXT | **PK** (stable slug, e.g. `us-ca`, `bc`, `intl`) |
| `name` | TEXT NOT NULL | Display label; **UNIQUE** |
| `created_at` | TEXT NOT NULL | ISO-8601 |

#### `content_categories`

| Column | Type | Notes |
| --- | --- | --- |
| `category_id` | TEXT | **PK** (e.g. `regulation`) |
| `name` | TEXT NOT NULL | **UNIQUE** — Funding \| Regulation \| Pilot \| Research \| News \| Standards \| Other |
| `description` | TEXT | optional |

#### `source_categories`

| Column | Type | Notes |
| --- | --- | --- |
| `source_category_id` | TEXT | **PK** |
| `name` | TEXT NOT NULL | **UNIQUE** site-type label |
| `description` | TEXT | optional |

#### `tags`

| Column | Type | Notes |
| --- | --- | --- |
| `tag_id` | INTEGER | **PK** AUTOINCREMENT |
| `tag` | TEXT NOT NULL | **UNIQUE** (canonical string) |
| `created_at` | TEXT NOT NULL | |

### 4.2 Core corpus

#### `sources`

| Column | Type | Notes |
| --- | --- | --- |
| `source_id` | TEXT | **PK** |
| `organization` | TEXT NOT NULL | |
| `discovery_url` | TEXT NOT NULL | |
| `jurisdiction_id` | TEXT NOT NULL | **FK → jurisdictions** |
| `rank` | INTEGER NOT NULL | 0 = highest priority |
| `source_category_id` | TEXT | **FK → source_categories** |
| `resource_area` | TEXT | |
| `content_to_collect` | TEXT | |
| `selected_for_mvp` | INTEGER NOT NULL DEFAULT 0 | 0/1 |
| `fetch_method` | TEXT | rss \| html \| pdf \| api \| manual |
| `tos_notes` | TEXT | |
| `owner` | TEXT | |
| `team_notes` | TEXT | |
| `created_at` | TEXT NOT NULL | |

*Removed:* free-text `jurisdiction`, `source_category`, JSON `suggested_tags` (→ join).

#### `source_suggested_tags`

| Column | Type | Notes |
| --- | --- | --- |
| `source_id` | TEXT | **PK†**, **FK → sources** |
| `tag_id` | INTEGER | **PK†**, **FK → tags** |

#### `documents`

| Column | Type | Notes |
| --- | --- | --- |
| `doc_id` | TEXT | **PK** |
| `source_id` | TEXT NOT NULL | **FK → sources** |
| `canonical_url` | TEXT NOT NULL | with `source_id`: **UNIQUE** |
| `title` | TEXT NOT NULL | |
| `publisher` | TEXT NOT NULL | |
| `jurisdiction_id` | TEXT NOT NULL | **FK → jurisdictions** |
| `content_type` | TEXT NOT NULL | html / pdf / … |
| `language` | TEXT NOT NULL DEFAULT `'en'` | |
| `is_time_sensitive` | INTEGER NOT NULL DEFAULT 0 | **0/1** — policies/regulations typically 1 |
| `created_at` | TEXT NOT NULL | |
| `updated_at` | TEXT NOT NULL | bump on new version / metadata edit |

*Removed:* `current_version`, free-text `jurisdiction`.

**Latest version (app / view):**

```sql
-- Preferred: active edition
SELECT v.*
FROM document_versions v
WHERE v.doc_id = :doc_id AND v.status = 'active';

-- Or max version number
SELECT MAX(version) FROM document_versions WHERE doc_id = :doc_id;
```

#### `document_versions`

| Column | Type | Notes |
| --- | --- | --- |
| `doc_id` | TEXT | **PK†**, **FK → documents** |
| `version` | INTEGER | **PK†**, `CHECK (>= 1)` |
| `supersedes_version` | INTEGER | self-FK `(doc_id, supersedes_version)` |
| `published_at` | TEXT NOT NULL | ISO-8601 |
| `retrieved_at` | TEXT NOT NULL | ISO-8601 — TimelyRAG |
| `valid_from` | TEXT | ISO-8601 — TimelyRAG |
| `valid_to` | TEXT | ISO-8601; **NULL = still current** |
| `content_hash` | TEXT NOT NULL | SHA-256 hex (app-checked) |
| `etag` | TEXT | |
| `last_modified_http` | TEXT | |
| `raw_text` | TEXT NOT NULL | |
| `status` | TEXT NOT NULL | active \| superseded \| withdrawn \| stub |
| `content_category_id` | TEXT | **FK → content_categories** |
| `student_category` | TEXT | team-refined free label (Task 3 may later normalize) |
| `classification_confidence` | REAL | NULL or [0,1] |
| `notes` | TEXT | |
| `created_at` | TEXT NOT NULL | |

*Removed:* denorm `source_category`, JSON `tags` (→ join).

**Rules (unchanged + TimelyRAG):**

- Non-time-sensitive docs: keep **version 1**, leave `valid_to` **NULL** (no expiry).
- Time-sensitive: on new version, set prior row `status = 'superseded'` and **close** prior `valid_to` (ISO-8601, typically = new `valid_from` or new `retrieved_at` — app chooses one consistent convention).
- Hash dedupe / no silent overwrite: same as v1 store rules.

#### `document_version_tags`

| Column | Type | Notes |
| --- | --- | --- |
| `doc_id` | TEXT | **PK†** |
| `version` | INTEGER | **PK†** |
| `tag_id` | INTEGER | **PK†**, **FK → tags** |
| | | Composite **FK → document_versions(doc_id, version)** |

#### `document_change_events`

Unchanged role vs v1:

| Column | Type | Notes |
| --- | --- | --- |
| `event_id` | INTEGER | **PK** AUTOINCREMENT |
| `doc_id` | TEXT NOT NULL | **FK → documents** |
| `from_version` | INTEGER | |
| `to_version` | INTEGER NOT NULL | |
| `detected_at` | TEXT NOT NULL | |
| `change_kind` | TEXT NOT NULL | created \| updated \| withdrawn \| restored |
| `content_hash_before` | TEXT | |
| `content_hash_after` | TEXT NOT NULL | |
| `summary` | TEXT | |

Ops note: emit / prioritize change detection when `documents.is_time_sensitive = 1`.

### 4.3 Chunks + embeddings (Task 4 tables; Task 1 owns DDL)

#### `chunks` (slim)

| Column | Type | Notes |
| --- | --- | --- |
| `chunk_id` | TEXT | **PK** |
| `doc_id` | TEXT NOT NULL | part of FK |
| `doc_version` | INTEGER NOT NULL | **FK → document_versions(doc_id, version)** |
| `chunk_index` | INTEGER NOT NULL | `CHECK (>= 0)`; **UNIQUE** with doc_id, doc_version |
| `text` | TEXT NOT NULL | |
| `token_estimate` | INTEGER | |
| `content_hash` | TEXT NOT NULL | |

*Removed from v1 chunks:* `source_id`, `canonical_url`, `published_at`, `retrieved_at`, `jurisdiction`, categories, `tags`, `embedding_id`, `created_at`.

#### `embeddings`

| Column | Type | Notes |
| --- | --- | --- |
| `chunk_id` | TEXT | **PK†**, **FK → chunks** |
| `model` | TEXT | **PK†** (e.g. `text-embedding-3-small`) |
| `embedding_id` | TEXT NOT NULL | Qdrant / vector-store point id |
| `dimensions` | INTEGER NOT NULL | |
| `created_at` | TEXT NOT NULL | ISO-8601 |

**PK:** `(chunk_id, model)` — same chunk text can have multiple model embeddings.

---

## 5. Migration notes (from current `v2g.sqlite3` mock)

Source of truth for current bytes: `artifacts/v2g-analyzed.sqlite3` (same as `artifacts/v2g.sqlite3`). Empty `chunks` → no chunk/embedding row migration needed for the mock.

### 5.1 Suggested order

1. Create lookup tables; seed `content_categories` with the seven shelves.
2. Distinct-map jurisdiction strings → `jurisdictions` (reconcile `California` → `United States / California` or keep both with team sign-off).
3. Distinct-map `sources.source_category` → `source_categories`.
4. `ALTER` / rebuild `sources` with FKs; explode `suggested_tags` JSON into `tags` + `source_suggested_tags`.
5. Rebuild `documents`: map jurisdiction; set `is_time_sensitive` (recommend **1** when active version `content_category` ∈ {Regulation, Standards}, else **0** — confirm with team); **drop** `current_version`.
6. Rebuild `document_versions`: map `content_category` → `content_category_id`; drop `source_category` + `tags` columns; explode tags into `document_version_tags`.
7. Recreate slim `chunks` + new `embeddings` (both empty in mock).
8. Keep `document_change_events` as-is (FK still to `documents`).
9. Fix known mock validity gap on `CA-04:vgic-vgi-policy-brief` v1 `valid_to` while migrating (set to v2 `valid_from` for contiguous coverage).
10. Replace app helpers that read `documents.current_version` with active-version queries; stop writing denorm fields into chunks.

### 5.2 Illustrative seed mapping (jurisdictions)

| Mock string(s) | Proposed `jurisdiction_id` | `name` |
| --- | --- | --- |
| British Columbia; British Columbia / Canada | `bc` | British Columbia |
| Canada; Canada / North America; Canada / International | `ca` *(or split)* | Canada *(team may split intl)* |
| California; United States / California | `us-ca` | United States / California |
| International | `intl` | International |

Exact folding of compound labels is a **team decision** before production load; DDL does not invent policy geography.

### 5.3 `is_time_sensitive` seed heuristic (mock)

| Rule | Result |
| --- | --- |
| Latest version `content_category` in (`Regulation`, `Standards`) | `1` |
| Else (Funding, News, Pilot, Research, …) | `0` |

Change-tracking jobs skip `0`. Those docs remain at version 1 with `valid_to` NULL unless manually versioned.

---

## 6. TimelyRAG operational checklist

What Frank / Sandeep’s notes require — **SQL vs RAG layer**.

| Concern | Where it lives | Notes |
| --- | --- | --- |
| `retrieved_at`, `valid_from`, `valid_to` | **SQL** `document_versions` | Already present; keep ISO-8601 |
| Close old version `valid_to` when new version arrives | **SQL** write path | App transaction with insert + update prior row |
| Non-policy: version 1, no expiry | **SQL** + ops | `is_time_sensitive = 0` → no auto version churn; `valid_to` stays NULL |
| Change tracking only for policies/regulations | **SQL flag + crawler** | Gate on `documents.is_time_sensitive` |
| Copy validity dates into each chunk’s **vector metadata** | **RAG / Qdrant** (Task 4) | At embed upsert time; **not** columns on slim `chunks` |
| Extract time period from question (default today) | **RAG query layer** (Task 4) | Not a SQL column |
| Rank `α·semantic + (1−α)·time_score` | **RAG ranking** (Task 4) | Do not invent further math here |
| Non-time-sensitive → neutral time score | **RAG ranking** (Task 4) | Use `is_time_sensitive` (join via chunk → version → document) or payload flag mirrored at embed time |
| Embedding model changes | **SQL** `embeddings` + Qdrant | New `(chunk_id, model)` row; old model rows retained until GC |

**Explicit boundary:** vector metadata lives with embeddings / Qdrant payloads. Slim `chunks` must not re-grow denormalized citation or validity columns.

---

## 7. What stays in Task 1 vs Task 4

### Task 1 (this schema / store)

- Lookup tables, FKs, joins, slim `chunks` DDL, `embeddings` DDL
- `is_time_sensitive` on documents
- Versioning rules + `valid_*` / `retrieved_at` on `document_versions`
- Change events table
- Migrate mock DB + update `DocumentStore` / loaders / tests when implementing
- SQLite local + Postgres-oriented DDL drafts (SQL Server type map later if group ports)

### Task 4 (RAG — out of Task 1 implementation)

- Populate `chunks` and `embeddings`
- Qdrant collections / point payloads (including copied `valid_from` / `valid_to` / `retrieved_at` / `is_time_sensitive`)
- Question time-period extraction
- Hybrid rank `α·semantic + (1−α)·time_score` and neutral score for non-time-sensitive
- Choosing embedding `model` strings and dimensions in production

### Still out for both (other tasks)

- Live crawl scheduling (Task 2), classifier filling `classification_confidence` (Task 3), Streamlit UI (Task 5)

---

## 8. Engine notes

| Layer | Choice |
| --- | --- |
| Capstone local | SQLite — `artifacts/ddl-v2-timelyrag.sqlite.sql` |
| Postgres draft | `artifacts/ddl-v2-timelyrag.postgres.sql` |
| Possible group port | SQL Server Standard — same tables; `BIT` / `DATETIME2` / `NVARCHAR` map |

---

## 9. One line for supervisors

> Schema v2 normalizes jurisdictions, categories, and tags; slims chunks; isolates embeddings by model; and keeps TimelyRAG validity in `document_versions` while leaving time-aware ranking and vector metadata to Task 4.
