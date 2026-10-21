-- V2G Intelligence Platform - Schema + TimelyRAG (SQLite DDL)
-- Implements supervisor redesign: INT PKs/FKs, source_endpoints, no content_categories.
-- ERD: docs/erd-schema.png
-- Naming: snake_case tables/columns (SQL Server mirrors). Frank PascalCase map in docs.
--
-- Changes vs prior schema:
--   * All primary/foreign keys are INTEGER (human codes kept as UNIQUE alternate keys)
--   * DROP content_categories; shelf intent → source_categories descriptions + documents.document_type
--   * + source_endpoints (one source → many ingest URLs / methods)
--   * documents: document_id INT, endpoint_id NOT NULL, document_type, blob_storage_path
--   * document_versions: drop content_category_id / student_category; TimelyRAG fields kept
-- Dates: ISO-8601 UTC TEXT.

PRAGMA foreign_keys = ON;

-- ---------------------------------------------------------------------------
-- Lookups
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS jurisdictions (
    jurisdiction_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    jurisdiction_code  TEXT NOT NULL UNIQUE,       -- stable slug, e.g. us-ca, bc
    name               TEXT NOT NULL UNIQUE,
    created_at         TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS source_categories (
    source_category_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    source_category_code TEXT NOT NULL UNIQUE,     -- sheet site-type slug
    name                 TEXT NOT NULL UNIQUE,
    description          TEXT                      -- expanded: absorbs former content-shelf intent
);

CREATE TABLE IF NOT EXISTS tags (
    tag_id             INTEGER PRIMARY KEY AUTOINCREMENT,
    tag                TEXT NOT NULL UNIQUE,
    created_at         TEXT NOT NULL
);

-- ---------------------------------------------------------------------------
-- Sources & endpoints
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS sources (
    source_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    source_code        TEXT NOT NULL UNIQUE,       -- e.g. CA-04, BC-05 (citation / UI)
    organization       TEXT NOT NULL,
    discovery_url      TEXT NOT NULL,
    jurisdiction_id    INTEGER NOT NULL REFERENCES jurisdictions(jurisdiction_id),
    rank               INTEGER NOT NULL,           -- 0 = first priority
    source_category_id INTEGER REFERENCES source_categories(source_category_id),
    resource_area      TEXT,
    content_to_collect TEXT,
    selected_for_mvp   INTEGER NOT NULL DEFAULT 0
                       CHECK (selected_for_mvp IN (0, 1)),
    tos_notes          TEXT,
    owner              TEXT,
    team_notes         TEXT,
    created_at         TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS source_endpoints (
    endpoint_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id          INTEGER NOT NULL REFERENCES sources(source_id) ON DELETE CASCADE,
    endpoint_name      TEXT NOT NULL,
    url                TEXT NOT NULL,
    ingestion_method   TEXT NOT NULL
                       CHECK (ingestion_method IN ('feed', 'crawl', 'manual_upload')),
    content_type       TEXT NOT NULL
                       CHECK (content_type IN ('html', 'pdf', 'xml')),
    is_active          INTEGER NOT NULL DEFAULT 1
                       CHECK (is_active IN (0, 1)),
    UNIQUE (source_id, url)
);

CREATE INDEX IF NOT EXISTS idx_source_endpoints_source
    ON source_endpoints (source_id);
CREATE INDEX IF NOT EXISTS idx_source_endpoints_active
    ON source_endpoints (is_active);

CREATE TABLE IF NOT EXISTS source_suggested_tags (
    source_id          INTEGER NOT NULL REFERENCES sources(source_id) ON DELETE CASCADE,
    tag_id             INTEGER NOT NULL REFERENCES tags(tag_id),
    PRIMARY KEY (source_id, tag_id)
);

-- ---------------------------------------------------------------------------
-- Documents
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS documents (
    document_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_code           TEXT NOT NULL UNIQUE,       -- former TEXT doc_id (citation / UI)
    source_id          INTEGER NOT NULL REFERENCES sources(source_id),
    endpoint_id        INTEGER NOT NULL REFERENCES source_endpoints(endpoint_id),
    canonical_url      TEXT NOT NULL,
    title              TEXT NOT NULL,
    publisher          TEXT NOT NULL,
    jurisdiction_id    INTEGER NOT NULL REFERENCES jurisdictions(jurisdiction_id),
    document_type      TEXT NOT NULL               -- article | news | event | policy
                       CHECK (document_type IN ('article', 'news', 'event', 'policy')),
    blob_storage_path  TEXT,                       -- Azure Blob path; NULL in local mock
    language           TEXT NOT NULL DEFAULT 'en',
    is_time_sensitive  INTEGER NOT NULL DEFAULT 0
                       CHECK (is_time_sensitive IN (0, 1)),
    created_at         TEXT NOT NULL,
    updated_at         TEXT NOT NULL,
    UNIQUE (source_id, canonical_url)
);

CREATE INDEX IF NOT EXISTS idx_documents_jurisdiction
    ON documents (jurisdiction_id);
CREATE INDEX IF NOT EXISTS idx_documents_time_sensitive
    ON documents (is_time_sensitive);
CREATE INDEX IF NOT EXISTS idx_documents_endpoint
    ON documents (endpoint_id);
CREATE INDEX IF NOT EXISTS idx_documents_type
    ON documents (document_type);

-- ---------------------------------------------------------------------------
-- Versions + tags + change events
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS document_versions (
    document_id        INTEGER NOT NULL REFERENCES documents(document_id),
    version            INTEGER NOT NULL CHECK (version >= 1),
    supersedes_version INTEGER,
    published_at       TEXT NOT NULL,
    retrieved_at       TEXT NOT NULL,              -- TimelyRAG
    valid_from         TEXT,                       -- TimelyRAG
    valid_to           TEXT,                       -- NULL = still current
    content_hash       TEXT NOT NULL,
    etag               TEXT,
    last_modified_http TEXT,
    raw_text           TEXT NOT NULL,
    status             TEXT NOT NULL DEFAULT 'active'
                       CHECK (status IN ('active', 'superseded', 'withdrawn', 'stub')),
    classification_confidence REAL
                       CHECK (classification_confidence IS NULL
                              OR (classification_confidence >= 0
                                  AND classification_confidence <= 1)),
    notes              TEXT,
    created_at         TEXT NOT NULL,
    PRIMARY KEY (document_id, version),
    FOREIGN KEY (document_id, supersedes_version)
        REFERENCES document_versions(document_id, version)
);

CREATE INDEX IF NOT EXISTS idx_doc_versions_hash
    ON document_versions (content_hash);
CREATE INDEX IF NOT EXISTS idx_doc_versions_published
    ON document_versions (published_at);
CREATE INDEX IF NOT EXISTS idx_doc_versions_retrieved
    ON document_versions (retrieved_at);
CREATE INDEX IF NOT EXISTS idx_doc_versions_status
    ON document_versions (status);
CREATE INDEX IF NOT EXISTS idx_doc_versions_valid_to
    ON document_versions (valid_to);

CREATE TABLE IF NOT EXISTS document_version_tags (
    document_id        INTEGER NOT NULL,
    version            INTEGER NOT NULL,
    tag_id             INTEGER NOT NULL REFERENCES tags(tag_id),
    PRIMARY KEY (document_id, version, tag_id),
    FOREIGN KEY (document_id, version)
        REFERENCES document_versions(document_id, version) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS document_change_events (
    event_id           INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id        INTEGER NOT NULL REFERENCES documents(document_id),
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
-- Chunks (slim) + embeddings
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS chunks (
    chunk_id           INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id        INTEGER NOT NULL,
    doc_version        INTEGER NOT NULL,
    chunk_index        INTEGER NOT NULL CHECK (chunk_index >= 0),
    text               TEXT NOT NULL,
    token_estimate     INTEGER,
    content_hash       TEXT NOT NULL,
    FOREIGN KEY (document_id, doc_version)
        REFERENCES document_versions(document_id, version),
    UNIQUE (document_id, doc_version, chunk_index)
);

CREATE INDEX IF NOT EXISTS idx_chunks_doc
    ON chunks (document_id, doc_version);

CREATE TABLE IF NOT EXISTS embeddings (
    chunk_id           INTEGER NOT NULL REFERENCES chunks(chunk_id) ON DELETE CASCADE,
    model              TEXT NOT NULL,
    embedding_id       TEXT NOT NULL,
    dimensions         INTEGER NOT NULL,
    created_at         TEXT NOT NULL,
    PRIMARY KEY (chunk_id, model)
);

CREATE INDEX IF NOT EXISTS idx_embeddings_model
    ON embeddings (model);
CREATE INDEX IF NOT EXISTS idx_embeddings_point
    ON embeddings (embedding_id);

-- ---------------------------------------------------------------------------
-- Convenience view: active version per document
-- ---------------------------------------------------------------------------

CREATE VIEW IF NOT EXISTS v_document_current AS
SELECT
    d.document_id,
    d.doc_code,
    d.source_id,
    s.source_code,
    d.endpoint_id,
    d.canonical_url,
    d.title,
    d.publisher,
    d.jurisdiction_id,
    d.document_type,
    d.blob_storage_path,
    d.is_time_sensitive,
    v.version AS current_version,
    v.status,
    v.published_at,
    v.retrieved_at,
    v.valid_from,
    v.valid_to,
    v.content_hash
FROM documents d
JOIN sources s ON s.source_id = d.source_id
JOIN document_versions v
  ON v.document_id = d.document_id
 AND v.status = 'active';
