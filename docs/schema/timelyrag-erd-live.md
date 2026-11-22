# TimelyRAG live ERD (Mermaid)

Live Azure SQL `v2g-knowledge` (`dbo`) as of the 2026-11-22 SSMS / `INFORMATION_SCHEMA` audit.

| File | Use |
| --- | --- |
| [`timelyrag-erd-live.mmd`](./timelyrag-erd-live.mmd) | Source diagram (canonical) |
| [`timelyrag-erd-live.pdf`](./timelyrag-erd-live.pdf) | Mermaid Live PDF export (2026-11-22) |
| [`ssms-erd-audit.md`](./ssms-erd-audit.md) | Inventory / FK checklist |
| [`overview.md`](./overview.md) | Human-readable schema overview |

## Mermaid Live steps

1. Open [https://mermaid.live](https://mermaid.live).
2. Open `docs/schema/timelyrag-erd-live.mmd` and copy the full contents (use the current file — not an older paste with `Version PK`).
3. Paste into the Mermaid Live editor (replace the sample diagram).
4. Confirm the canvas shows 14 tables + `VDocumentCurrent` (view) and the Ask logging pair with no FK lines into docs.
5. Export: **Actions → PNG** / **SVG** / **PDF**. Prefer SVG for slides; PNG for chat/docs; keep the PDF in this folder when re-exporting.

## Mermaid Live rename notes (diagram ≠ SQL names)

Mermaid Live rejects some attribute names/types that collide with its ER grammar. The `.mmd` uses display aliases; comments map them back to live Azure columns:

| Diagram attribute | Live `dbo` column / type |
| --- | --- |
| `DocVersion` | `Version` |
| `DocStatus` | `Status` |
| `EmbeddingModel` | `Model` |
| `EmbeddingVector` | `Embedding` (`vector`) |
| `bool` | SQL `bit` |

Composite keys use `PK,FK` (documented Mermaid form). Re-paste the full current `.mmd` after any edit — a partial paste of an old `Version PK` line will fail again.

## What changed vs midterm

| Area | Midterm ERD | Live (this diagram) |
| --- | --- | --- |
| Naming | snake_case boxes | PascalCase `dbo.*` names |
| Documents topology | FKs to Sources + Jurisdictions + Endpoints | **EndpointId only** → `SourceEndpoints` → `Sources` → `Jurisdictions` |
| Supersedes | self-FK on versions | `SupersedesVersion` column only (no FK) |
| Embeddings | `embedding_id` / external point | + in-DB **`Embedding` (`vector`)** |
| Tags / classification | plain tags | `Tags.LabelType`; `DocumentVersions.ClassificationJson`; `SourceEndpoints.DefaultCategoryCodes` |
| Endpoint ops | method / content only | + `LastFetchedAt`, `LastFetchIsSuccessful`, `LastFetchError` |
| Chunks text col | `text` | `ChunkText` |
| PublishedAt | often drawn required | **nullable** on `DocumentVersions` |
| Current-doc helper | often omitted on PNG | **`VDocumentCurrent` view** (derived Source/Jurisdiction) |
| Ask logging | absent | **`AskInteraction`** + **`QuestionLog`** (no FKs to documents) |

Midterm paste baseline (historical): [`archive/erd-schema-midterm.mmd`](./archive/erd-schema-midterm.mmd).
