# TimelyRAG schema (canonical = live Azure)

**Canonical source of truth:** live Azure SQL `v2g-knowledge` (`dbo`), audited 2026-11-22.

Midterm Schema v3 (snake_case, Documents→Sources/Jurisdictions FKs) is **historical only** — see [`archive/`](./archive/).

| Asset | Role |
| --- | --- |
| [`overview.md`](./overview.md) | Tables, FKs, `VDocumentCurrent`, Ask logging lane |
| [`timelyrag-erd-live.mmd`](./timelyrag-erd-live.mmd) | Mermaid ERD (paste into [mermaid.live](https://mermaid.live)) |
| [`timelyrag-erd-live.pdf`](./timelyrag-erd-live.pdf) | Mermaid Live PDF export (2026-11-22) |
| [`timelyrag-erd-live.md`](./timelyrag-erd-live.md) | Export steps + diagram vs SQL name map |
| [`ssms-erd-audit.md`](./ssms-erd-audit.md) | Live vs midterm inventory / FK checklist |
| [`archive/`](./archive/) | Midterm ERD + Schema v3 docs (do not treat as live) |

DDL for empty/demo create lives on `dev` under [`src/database/schema/`](../../src/database/schema/) (midterm-shaped). Prefer this folder for **what Azure actually has today**.
