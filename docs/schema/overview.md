# TimelyRAG schema overview (live Azure)

**Database:** Azure SQL `v2g-knowledge` · schema `dbo`  
**Canonical diagram:** [`timelyrag-erd-live.mmd`](./timelyrag-erd-live.mmd) · PDF [`timelyrag-erd-live.pdf`](./timelyrag-erd-live.pdf)  
**Audit:** [`ssms-erd-audit.md`](./ssms-erd-audit.md) (2026-11-22)  
**Historical midterm:** [`archive/`](./archive/)

Live names are **PascalCase**. Mermaid attribute aliases (`DocVersion` → `Version`, etc.) are documented in [`timelyrag-erd-live.md`](./timelyrag-erd-live.md).

---

## Topology (endpoint-centric)

```
Jurisdictions ──┐
SourceCategories ┤── Sources ── SourceEndpoints ── Documents ── DocumentVersions ── Chunks ── Embeddings
                 │                 │                    │              │
                 │                 └── SourceSuggestedTags             ├── DocumentVersionTags
                 │                     Tags ───────────────────────────┘
                 │                                          └── DocumentChangeEvents
                 └── (jurisdiction / source reach documents only via EndpointId → Sources)
```

**Documents → `EndpointId` only.** There are no live FKs (or columns) `Documents→Sources` or `Documents→Jurisdictions`. Source and jurisdiction are derived through `SourceEndpoints` → `Sources` (see `VDocumentCurrent`).

`SupersedesVersion` on `DocumentVersions` is a **column only** — no self-FK constraint in live Azure.

---

## Catalog (14 tables + 1 view)

### Lookups / publishers

| Object | Role |
| --- | --- |
| `Jurisdictions` | Geography shelf (`JurisdictionCode`, `Name`) |
| `SourceCategories` | Publisher site-type |
| `Tags` | Vocabulary; **`LabelType`** = `topic` \| `category` |
| `Sources` | Approved publishers; FK → Jurisdictions, SourceCategories |
| `SourceEndpoints` | Ingest URLs; FK → Sources; fetch telemetry + `DefaultCategoryCodes` |
| `SourceSuggestedTags` | Sticky publisher tags (composite PK) |

### Core TimelyRAG spine

| Object | Role |
| --- | --- |
| `Documents` | Logical page; **required** `EndpointId` → `SourceEndpoints`; optional `BlobStoragePath` |
| `DocumentVersions` | Append-only editions (`Version`); TimelyRAG dates; `ClassificationJson`; `PublishedAt` **nullable** |
| `DocumentVersionTags` | Tags on a specific edition |
| `DocumentChangeEvents` | Create / update / withdraw / restore audit |
| `Chunks` | Retrieval slices; text column = **`ChunkText`** |
| `Embeddings` | Per chunk+model; `EmbeddingId` + in-DB **`Embedding` (`vector`)** |

### Current-document helper (view, not a table)

| Object | Role |
| --- | --- |
| `VDocumentCurrent` | Active version per document; joins Documents → DocumentVersions → SourceEndpoints → Sources so **`SourceId` / `JurisdictionId` appear on the view**, not as Documents columns |

### Ask logging lane (no FKs into docs/chunks)

| Object | Role |
| --- | --- |
| `AskInteraction` | Session/turn Q&A log (Streamlit Ask helper / eval) |
| `QuestionLog` | Ask log with `RewrittenQuestion` (RAG `ask()` path); dual-write with AskInteraction on current Ask UI |

These two sit beside the TimelyRAG spine. Do not draw FK lines from them into Documents or Chunks.

---

## Live foreign keys

Present:

- `Sources` → `Jurisdictions`, `SourceCategories`
- `SourceEndpoints` → `Sources`
- `Documents` → **`SourceEndpoints` only**
- `DocumentVersions` → `Documents`
- `DocumentVersionTags` → `DocumentVersions`, `Tags`
- `DocumentChangeEvents` → `Documents`
- `Chunks` → `DocumentVersions` (`DocumentId`, `DocVersion` / live `Version`)
- `Embeddings` → `Chunks`
- `SourceSuggestedTags` → `Sources`, `Tags`

Absent vs midterm DDL / ERD:

- `Documents` → `Sources` / `Jurisdictions`
- `DocumentVersions` self-FK on `SupersedesVersion`
- Any FKs from `AskInteraction` / `QuestionLog`

---

## Notable live columns (vs midterm)

| Area | Live fact |
| --- | --- |
| Documents keys | `EndpointId` only |
| Embeddings | `Embedding` Azure SQL `vector` column populated |
| Classification | `Tags.LabelType`; `DocumentVersions.ClassificationJson`; `SourceEndpoints.DefaultCategoryCodes` |
| Endpoint ops | `LastFetchedAt`, `LastFetchIsSuccessful`, `LastFetchError` |
| Chunks | `ChunkText` (not `text`) |
| Versions | `PublishedAt` nullable; `SupersedesVersion` without FK |
| Blob | No separate blob-metadata table — only `Documents.BlobStoragePath` |

---

## Local mock vs Azure

`src/database/data/v2g.sqlite3` (when present) still mirrors **midterm** snake_case shape (including `documents.source_id` / `jurisdiction_id`). **Mock ≠ live Azure.** Prefer this overview + the live Mermaid/PDF when documenting production TimelyRAG.
