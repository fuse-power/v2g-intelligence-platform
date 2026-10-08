-- V2G Intelligence Platform — Schema v2 + TimelyRAG (SQLite DDL draft)
-- Implements Frank Amankwah decisions after TimelyRAG review.
-- Companion design: docs/frank-task-1-schema-v2-timelyrag.md
--
-- Changes vs Task 1 v1 (schema/ddl.sqlite.sql):
--   + jurisdictions, content_categories, source_categories, tags
--   + source_suggested_tags, document_version_tags
--   + embeddings (chunk_id, model) PK
--   + documents.is_time_sensitive; DROP documents.current_version
--   - denorm source_category / tags JSON on document_versions
--   - fat chunks citation columns + embedding_id → slim chunks + embeddings
--
-- Temporal: append document_versions; close prior valid_to on supersede.
-- Vector metadata (validity dates, etc.) lives in Qdrant payloads at embed time —
-- not re-copied onto slim chunks.
-- Dates: ISO-8601 UTC TEXT.

PRAGMA foreign_keys = ON;

-- ---------------------------------------------------------------------------
-- Lookups
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS jurisdictions (
    jurisdiction_id    TEXT PRIMARY KEY,          -- stable slug, e.g. us-ca, bc
    name               TEXT NOT NULL UNIQUE,      -- display label
    created_at         TEXT NOT NULL              -- ISO-8601 UTC
);

CREATE TABLE IF NOT EXISTS content_categories (
    category_id        TEXT PRIMARY KEY,          -- e.g. regulation
    name               TEXT NOT NULL UNIQUE,      -- Funding|Regulation|Pilot|Research|News|Standards|Other
    description        TEXT
);

CREATE TABLE IF NOT EXISTS source_categories (
    source_category_id TEXT PRIMARY KEY,
    name               TEXT NOT NULL UNIQUE,      -- sheet site-type label
    description        TEXT
);

CREATE TABLE IF NOT EXISTS tags (
    tag_id             INTEGER PRIMARY KEY AUTOINCREMENT,
    tag                TEXT NOT NULL UNIQUE,
    created_at         TEXT NOT NULL
);

-- Seed content shelves (idempotent-ish: INSERT OR IGNORE)
INSERT OR IGNORE INTO content_categories (category_id, name, description) VALUES
    ('funding',    'Funding',    'Programs with open calls / incentives'),
    ('regulation', 'Regulation', 'Policy, filings, regulator material'),
    ('pilot',      'Pilot',      'Pilot / demonstration results'),
    ('research',   'Research',   'Research tasks, market studies'),
    ('news',       'News',       'Secondary news / digests'),
    ('standards',  'Standards',  'Protocols and standards catalogues'),
    ('other',      'Other',      'Catch-all (e.g. procurement portals)');

-- ---------------------------------------------------------------------------
-- Sources & documents
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS sources (
    source_id          TEXT PRIMARY KEY,          -- e.g. CA-04, NEWS-04
    organization       TEXT NOT NULL,
    discovery_url      TEXT NOT NULL,
    jurisdiction_id    TEXT NOT NULL REFERENCES jurisdictions(jurisdiction_id),
    rank               INTEGER NOT NULL,          -- 0 = first priority
    source_category_id TEXT REFERENCES source_categories(source_category_id),
    resource_area      TEXT,
    content_to_collect TEXT,
    selected_for_mvp   INTEGER NOT NULL DEFAULT 0, -- 0/1
    fetch_method       TEXT,                      -- rss | html | pdf | api | manual
    tos_notes          TEXT,
    owner              TEXT,
    team_notes         TEXT,
    created_at         TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS source_suggested_tags (
    source_id          TEXT NOT NULL REFERENCES sources(source_id) ON DELETE CASCADE,
    tag_id             INTEGER NOT NULL REFERENCES tags(tag_id),
    PRIMARY KEY (source_id, tag_id)
);

CREATE TABLE IF NOT EXISTS documents (
    doc_id             TEXT PRIMARY KEY,          -- logical id across versions
    source_id          TEXT NOT NULL REFERENCES sources(source_id),
    canonical_url      TEXT NOT NULL,
    title              TEXT NOT NULL,
    publisher          TEXT NOT NULL,
    jurisdiction_id    TEXT NOT NULL REFERENCES jurisdictions(jurisdiction_id),
    content_type       TEXT NOT NULL,
    language           TEXT NOT NULL DEFAULT 'en',
    is_time_sensitive  INTEGER NOT NULL DEFAULT 0  -- 0/1; gate change tracking
                       CHECK (is_time_sensitive IN (0, 1)),
    created_at         TEXT NOT NULL,
    updated_at         TEXT NOT NULL,
    UNIQUE (source_id, canonical_url)
    -- NOTE: current_version removed — derive from document_versions
);

CREATE INDEX IF NOT EXISTS idx_documents_jurisdiction
    ON documents (jurisdiction_id);
CREATE INDEX IF NOT EXISTS idx_documents_time_sensitive
    ON documents (is_time_sensitive);

-- ---------------------------------------------------------------------------
-- Versions (one table for all documents) + tags + change events
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS document_versions (
    doc_id             TEXT NOT NULL REFERENCES documents(doc_id),
    version            INTEGER NOT NULL CHECK (version >= 1),
    supersedes_version INTEGER,
    published_at       TEXT NOT NULL,             -- ISO-8601 UTC
    retrieved_at       TEXT NOT NULL,             -- TimelyRAG
    valid_from         TEXT,                      -- TimelyRAG ISO-8601
    valid_to           TEXT,                      -- NULL = still current
    content_hash       TEXT NOT NULL,             -- lowercase SHA-256 hex (app-checked)
    etag               TEXT,
    last_modified_http TEXT,
    raw_text           TEXT NOT NULL,
    status             TEXT NOT NULL DEFAULT 'active'
                       CHECK (status IN ('active', 'superseded', 'withdrawn', 'stub')),
    content_category_id TEXT REFERENCES content_categories(category_id),
    student_category   TEXT,                      -- team-refined free label
    classification_confidence REAL
                       CHECK (classification_confidence IS NULL
                              OR (classification_confidence >= 0
                                  AND classification_confidence <= 1)),
    notes              TEXT,
    created_at         TEXT NOT NULL,
    PRIMARY KEY (doc_id, version),
    FOREIGN KEY (doc_id, supersedes_version)
        REFERENCES document_versions(doc_id, version)
);

CREATE INDEX IF NOT EXISTS idx_doc_versions_hash
    ON document_versions (content_hash);
CREATE INDEX IF NOT EXISTS idx_doc_versions_published
    ON document_versions (published_at);
CREATE INDEX IF NOT EXISTS idx_doc_versions_retrieved
    ON document_versions (retrieved_at);
CREATE INDEX IF NOT EXISTS idx_doc_versions_category
    ON document_versions (content_category_id);
CREATE INDEX IF NOT EXISTS idx_doc_versions_status
    ON document_versions (status);
CREATE INDEX IF NOT EXISTS idx_doc_versions_valid_to
    ON document_versions (valid_to);

CREATE TABLE IF NOT EXISTS document_version_tags (
    doc_id             TEXT NOT NULL,
    version            INTEGER NOT NULL,
    tag_id             INTEGER NOT NULL REFERENCES tags(tag_id),
    PRIMARY KEY (doc_id, version, tag_id),
    FOREIGN KEY (doc_id, version)
        REFERENCES document_versions(doc_id, version) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS document_change_events (
    event_id           INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_id             TEXT NOT NULL REFERENCES documents(doc_id),
    from_version       INTEGER,
    to_version         INTEGER NOT NULL,
    detected_at        TEXT NOT NULL,
    change_kind        TEXT NOT NULL
                       CHECK (change_kind IN ('created', 'updated', 'withdrawn', 'restored')),
    content_hash_before TEXT,
    content_hash_after  TEXT NOT NULL,
    summary            TEXT
);

-- ---------------------------------------------------------------------------
-- Chunks (slim) + embeddings (Task 4 populate; Task 1 owns DDL)
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS chunks (
    chunk_id           TEXT PRIMARY KEY,
    doc_id             TEXT NOT NULL,
    doc_version        INTEGER NOT NULL,
    chunk_index        INTEGER NOT NULL CHECK (chunk_index >= 0),
    text               TEXT NOT NULL,
    token_estimate     INTEGER,
    content_hash       TEXT NOT NULL,
    FOREIGN KEY (doc_id, doc_version)
        REFERENCES document_versions(doc_id, version),
    UNIQUE (doc_id, doc_version, chunk_index)
);

CREATE INDEX IF NOT EXISTS idx_chunks_doc
    ON chunks (doc_id, doc_version);

CREATE TABLE IF NOT EXISTS embeddings (
    chunk_id           TEXT NOT NULL REFERENCES chunks(chunk_id) ON DELETE CASCADE,
    model              TEXT NOT NULL,             -- e.g. text-embedding-3-small
    embedding_id       TEXT NOT NULL,             -- Qdrant / vector-store point id
    dimensions         INTEGER NOT NULL,
    created_at         TEXT NOT NULL,
    PRIMARY KEY (chunk_id, model)
);

CREATE INDEX IF NOT EXISTS idx_embeddings_model
    ON embeddings (model);
CREATE INDEX IF NOT EXISTS idx_embeddings_point
    ON embeddings (embedding_id);

-- ---------------------------------------------------------------------------
-- Convenience view: active (current) version per document
-- ---------------------------------------------------------------------------

CREATE VIEW IF NOT EXISTS v_document_current AS
SELECT
    d.doc_id,
    d.source_id,
    d.canonical_url,
    d.title,
    d.publisher,
    d.jurisdiction_id,
    d.is_time_sensitive,
    v.version AS current_version,
    v.status,
    v.published_at,
    v.retrieved_at,
    v.valid_from,
    v.valid_to,
    v.content_hash,
    v.content_category_id,
    v.student_category
FROM documents d
JOIN document_versions v
  ON v.doc_id = d.doc_id
 AND v.status = 'active';
