# Schema v2 ERD — Relations, Mappings & Normalization (Partner Brief)

**For:** Frank Amankwah · Task 1 · Fuse / V2G Intelligence Platform  
**Companion:** [ERD PNG](../artifacts/frank-task-1-erd-v2.png) · [Blueprint](frank-task-1-blueprint-erd-v2.md) · [Schema design](frank-task-1-schema-v2-timelyrag.md) · [DDL](../artifacts/ddl-v2-timelyrag.sqlite.sql)  
**Live DB:** `artifacts/v2g.sqlite3`

Use this when you need to walk a partner through the diagram in plain language.

---

## 1. Big picture

**One sentence:** Schema v2 is a normalized filing cabinet for public V2G / VGI material—approved publishers, stable page identities, dated text editions, and (later) slim search slices with vectors—so TimelyRAG can cite *where* an answer came from and *when* that text was valid.

**Layers (top → bottom on the ERD):**

| Layer | Tables | Role |
| --- | --- | --- |
| **Lookups** | `jurisdictions`, `source_categories`, `content_categories`, `tags` | Labeled shelves—one canonical name each |
| **Sources** | `sources` + `source_suggested_tags` | Approved publishers Fuse may read |
| **Documents** | `documents` | One logical page / URL (stable `doc_id`) |
| **Versions** | `document_versions` + `document_version_tags` + `document_change_events` | Dated photocopies + tags + audit trail |
| **Chunks / embeddings** | `chunks`, `embeddings` | Text slices for RAG; vector points per model (Task 4 fills these) |

Think: shelf labels → publisher → page → edition → highlighter snippets → vectors.

---

## 2. Normalization — what was wrong, what we fixed, why it matters

**What was wrong in v1**

Jurisdiction, category, and tags were typed as free text (or JSON arrays) on multiple rows. The same place showed up as both `California` and `United States / California`. Source category was copied onto versions. Chunks were planned to re-store URL, jurisdiction, dates, tags, and even `embedding_id`. `documents.current_version` was a pointer the app had to keep honest.

**What we did in v2**

- Lookup tables for jurisdiction, content category, source category, and tags.
- Foreign keys instead of free strings (`sources.jurisdiction_id`, `documents.jurisdiction_id`, `document_versions.content_category_id`, …).
- Join tables for many-to-many tags: `source_suggested_tags`, `document_version_tags`.
- Dropped `current_version`; latest edition is derived (`status = 'active'` or view `v_document_current`).
- Slimmed `chunks`; moved model + Qdrant point id into `embeddings`.

**Why it matters for TimelyRAG / clean RAG**

One fact, one place. Filters and citations join cleanly instead of matching messy strings. Validity dates stay authoritative on versions and get copied into Qdrant at embed time—not duplicated onto every chunk. Change tracking can target only time-sensitive pages. Re-embedding under a new model does not rewrite chunk text.

---

## 3. Every table — one job, key columns, PK

| Table | One job | Key columns | PK |
| --- | --- | --- | --- |
| **`jurisdictions`** | Geography / policy shelf | `name` | `jurisdiction_id` (e.g. `bc`, `us-ca`) |
| **`content_categories`** | Content shelf (Funding … Other) | `name`, `description` | `category_id` |
| **`source_categories`** | Site-type label (utility, regulator, …) | `name` | `source_category_id` |
| **`tags`** | Canonical tag vocabulary | `tag` | `tag_id` |
| **`sources`** | Approved publisher | `organization`, `discovery_url`, `rank`, `selected_for_mvp`, FKs | `source_id` (e.g. `BC-05`, `STD-05`) |
| **`source_suggested_tags`** | Sticky tags expected from a publisher | — | `(source_id, tag_id)` |
| **`documents`** | Logical page identity | `canonical_url`, `title`, `is_time_sensitive` | `doc_id` |
| **`document_versions`** | One text photocopies of a page | `raw_text`, `content_hash`, `status`, `retrieved_at`, `valid_from`, `valid_to`, `supersedes_version` | `(doc_id, version)` |
| **`document_version_tags`** | Tags on a specific edition | — | `(doc_id, version, tag_id)` |
| **`document_change_events`** | Audit of created / updated / withdrawn / restored | `change_kind`, `from_version`, `to_version`, hashes | `event_id` |
| **`chunks`** | Slim RAG text slice | `chunk_index`, `text`, `content_hash` | `chunk_id` |
| **`embeddings`** | Link chunk ↔ vector model ↔ Qdrant point | `embedding_id`, `dimensions` | `(chunk_id, model)` |
| **`v_document_current`** *(view)* | Active edition joined to each document | — | — |

Live mock (spot-check): 4 jurisdictions · 7 content categories · 15 source categories · 83 tags · 20 sources · 18 documents · 19 versions · chunks/embeddings still empty for Task 4.

---

## 4. Every relationship — parent → child, cardinality, FK

| Parent → child | Cardinality | FK / join | Plain words |
| --- | --- | --- | --- |
| `jurisdictions` → `sources` | **1 : N** | `sources.jurisdiction_id` | One shelf (e.g. BC) has many publishers |
| `jurisdictions` → `documents` | **1 : N** | `documents.jurisdiction_id` | One shelf has many pages |
| `source_categories` → `sources` | **1 : N** | `sources.source_category_id` | One site-type labels many publishers |
| `content_categories` → `document_versions` | **1 : N** | `document_versions.content_category_id` | One content shelf holds many editions |
| `sources` → `documents` | **1 : N** | `documents.source_id` | One publisher has many pages |
| `sources` ↔ `tags` | **M : N** | `source_suggested_tags` | A publisher can suggest many tags; a tag can sit on many publishers |
| `documents` → `document_versions` | **1 : N** | `document_versions.doc_id` | One page has many editions |
| `documents` → `document_change_events` | **1 : N** | `document_change_events.doc_id` | One page has many audit events |
| `document_versions` → self | **0..1** supersede | `(doc_id, supersedes_version)` | Edition 2 may point at edition 1 it replaced |
| `document_versions` ↔ `tags` | **M : N** | `document_version_tags` | An edition has many tags; a tag can mark many editions |
| `document_versions` → `chunks` | **1 : N** | `(doc_id, doc_version)` | One edition is sliced into many chunks |
| `chunks` → `embeddings` | **1 : N** | `embeddings.chunk_id` (+ `model` in PK) | One chunk can have one vector per embedding model |

---

## 5. Mapping — how a real Rank-1 item lands (ingest → embed)

### Example A — NorthX Climate Tech (`BC-05`) RSS / web item

NorthX is already a **source** row: Rank-1, jurisdiction `bc`, category `funder-innovation-ecosystem`, suggested tags include `NorthX`, `funding`, `commercialization`. No document rows yet in the mock—here is the path when Task 2 ingests a call/guide page:

1. **Lookups already exist** — `jurisdictions.bc`, tags like `funding` / `NorthX`.
2. **`sources`** — reuse `BC-05` (do not invent a second publisher row).
3. **`documents`** — insert one row: `doc_id` (e.g. `BC-05:some-slug`), `source_id = BC-05`, `canonical_url`, title, `jurisdiction_id = bc`, `is_time_sensitive = 0` (funding/news-style unless team flags otherwise).
4. **`document_versions`** — version `1`, `status = 'active'`, `raw_text`, SHA-256 `content_hash`, `retrieved_at` / `valid_from`, `valid_to` NULL, `content_category_id = funding` (or whatever Task 3 assigns).
5. **`document_version_tags`** — attach tags from the item (often overlapping `source_suggested_tags`).
6. **`document_change_events`** — `change_kind = 'created'`, `to_version = 1`.
7. **Task 4** — split `raw_text` into **`chunks`**, then write **`embeddings`** rows and upsert Qdrant points with payload copied from the version/document.

### Example B — OpenADR Alliance (`STD-05`) PDF / protocol page

Same spine: source `STD-05` (jurisdiction `intl`, category `standard-protocol`, suggested tags `OpenADR`, `demand response`, `DER`, …). On ingest:

- `documents.is_time_sensitive` typically **1** for standards/regulation.
- First fetch → version 1 + `created` event.
- Later PDF revision with a **new** `content_hash` → version 2, prior row `superseded`, prior `valid_to` closed, `updated` event (see §6).

### Example already in the live DB — VGIC policy brief (`CA-04`)

`CA-04:vgic-vgi-policy-brief` shows the full version path: v1 `superseded` (valid through `2026-09-02`), v2 `active` with `supersedes_version = 1`, and a change event `updated` 1→2. Tags differ by edition (v2 adds `cybersecurity`, `depot`).

---

## 6. Versioning + change events

**Supersedes.** `document_versions.supersedes_version` is a self-FK on the same `doc_id`. Edition 2 saying `supersedes_version = 1` means “this photocopy replaces edition 1.”

**Status.** `active` | `superseded` | `withdrawn` | `stub`. Prefer “current” = `status = 'active'` (or use `v_document_current`). There is **no** `documents.current_version` column.

**content_hash.** SHA-256 of the stored text. Same hash → do not invent a silent new edition. New text → append a new version row; never overwrite the old photocopy.

**When `document_change_events` fire**

| Kind | Typical trigger |
| --- | --- |
| `created` | First version inserted |
| `updated` | New version after a hash change |
| `withdrawn` | Page taken down / edition withdrawn |
| `restored` | Brought back after withdraw |

Live mock: 18 `created`, 1 `updated` (the VGIC brief).

**`is_time_sensitive` gate.** On `documents` (0/1). Mock heuristic: Regulation / Standards → 1 (e.g. BCUC proceedings, ISO 15118, OpenADR-class standards); Funding / News / Pilot / Research → 0. Change-detection and periodic re-fetch prioritize `1`. Non-sensitive pages stay at version 1 with `valid_to` NULL unless someone versions them on purpose.

On a time-sensitive bump: insert new version → mark old `superseded` → set `supersedes_version` → **close** old `valid_to` (usually aligned with new `valid_from` / `retrieved_at`) → write an `updated` event.

---

## 7. Chunks vs embeddings — SQL vs Qdrant

**Why slim chunks.** A chunk is only: which edition it belongs to, its index, its text, token estimate, and its own hash. URL, jurisdiction, category, tags, and TimelyRAG dates are **joined** from documents/versions—or copied into the vector store at embed time. That stops citation fields from drifting out of sync across thousands of slices.

**Why embeddings keyed by `(chunk_id, model)`.** Same chunk text can live under `text-embedding-3-small` today and another model tomorrow without rewriting `chunks`. Old model rows can stick around until garbage collection.

**What stays where**

| Concern | SQL | Qdrant payload (at embed) |
| --- | --- | --- |
| Full text + hash + status + validity windows | `document_versions` (authoritative) | copies of `retrieved_at`, `valid_from`, `valid_to`, `is_time_sensitive`, citation ids |
| Chunk text | `chunks` | usually the chunk text (or a pointer) for retrieval |
| Model + point id + dimensions | `embeddings` | the vector itself + point id |
| Lookups / tags / source | join tables | optional denorm for filters |

Ranking math (`α·semantic + (1−α)·time_score`) is Task 4—not a SQL column. Non-time-sensitive docs get a neutral time score.

---

## 8. Quick “how to read the ERD”

Open [`artifacts/frank-task-1-erd-v2.png`](../artifacts/frank-task-1-erd-v2.png).

- **Boxes** = tables. Color groups: pink lookups, teal sources, orange documents, purple versions, blue chunks, salmon embeddings, red/blue join tables.
- **Crow’s foot (fork)** on a line end = “many.” The other end with a single bar = “one.” So `sources`—<`documents` reads “one source, many documents.”
- **Double bar / circle** near an end marks mandatory vs optional participation (exact glyph set depends on the render; the fork vs single bar is the cardinality that matters in meetings).
- **Self-loop** on `document_versions` labeled `supersedes` = optional prior edition.
- **Join boxes** (`source_suggested_tags`, `document_version_tags`) sitting between two entities = many-to-many.
- Mermaid/PNG labels the version column **`ver`**; the live SQLite column is still **`version`**.

Point left-to-right / top-to-bottom: shelves → publisher → page → edition → slices → vectors. That is the whole story.

---

## Speakable closer

Schema v2 is Fuse’s normalized V2G filing cabinet: Rank-1 publishers like NorthX (`BC-05`) and OpenADR (`STD-05`) hang on jurisdiction and site-type shelves; each page gets a stable `doc_id`; every text change becomes a new version with TimelyRAG dates and an audit event; tags and categories are lookups and joins, not free text; Task 4 will hang slim chunks and per-model embeddings under those versions while Qdrant holds the vectors and a copy of the time metadata. That is what the ERD is showing.
