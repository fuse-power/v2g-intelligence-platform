-- V2G Intelligence Platform — Schema v2 + TimelyRAG (Azure SQL / SQL Server Standard)
-- Mirrors artifacts/ddl-v2-timelyrag.sqlite.sql with T-SQL types.
-- Companion design: docs/frank-task-1-schema-v2-timelyrag.md
--
-- Type map (SQLite → SQL Server):
--   TEXT ids/labels → NVARCHAR(n); raw_text / chunks.text → NVARCHAR(MAX)
--   INTEGER 0/1     → BIT
--   INTEGER         → INT
--   AUTOINCREMENT   → INT IDENTITY(1,1)
--   REAL            → REAL
--   ISO-8601 TEXT   → DATETIME2(3)  (store UTC; app may still emit ISO strings)
--
-- Idempotent: IF OBJECT_ID / IF NOT EXISTS create patterns — safe to re-run.
-- Does NOT DROP existing tables. To wipe and recreate, DROP objects manually first.

SET NOCOUNT ON;
SET XACT_ABORT ON;
GO

-- ---------------------------------------------------------------------------
-- Lookups
-- ---------------------------------------------------------------------------

IF OBJECT_ID(N'dbo.jurisdictions', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.jurisdictions (
        jurisdiction_id    NVARCHAR(64)  NOT NULL,   -- stable slug, e.g. us-ca, bc
        name               NVARCHAR(256) NOT NULL,   -- display label
        created_at         DATETIME2(3)  NOT NULL,
        CONSTRAINT PK_jurisdictions PRIMARY KEY (jurisdiction_id),
        CONSTRAINT UQ_jurisdictions_name UNIQUE (name)
    );
END
GO

IF OBJECT_ID(N'dbo.content_categories', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.content_categories (
        category_id        NVARCHAR(64)  NOT NULL,   -- e.g. regulation
        name               NVARCHAR(128) NOT NULL,   -- Funding|Regulation|Pilot|…
        description        NVARCHAR(MAX) NULL,
        CONSTRAINT PK_content_categories PRIMARY KEY (category_id),
        CONSTRAINT UQ_content_categories_name UNIQUE (name)
    );
END
GO

IF OBJECT_ID(N'dbo.source_categories', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.source_categories (
        source_category_id NVARCHAR(64)  NOT NULL,
        name               NVARCHAR(256) NOT NULL,   -- sheet site-type label
        description        NVARCHAR(MAX) NULL,
        CONSTRAINT PK_source_categories PRIMARY KEY (source_category_id),
        CONSTRAINT UQ_source_categories_name UNIQUE (name)
    );
END
GO

IF OBJECT_ID(N'dbo.tags', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.tags (
        tag_id             INT           NOT NULL IDENTITY(1,1),
        tag                NVARCHAR(256) NOT NULL,
        created_at         DATETIME2(3)  NOT NULL,
        CONSTRAINT PK_tags PRIMARY KEY (tag_id),
        CONSTRAINT UQ_tags_tag UNIQUE (tag)
    );
END
GO

-- Seed content shelves (idempotent)
MERGE dbo.content_categories AS t
USING (VALUES
    (N'funding',    N'Funding',    N'Programs with open calls / incentives'),
    (N'regulation', N'Regulation', N'Policy, filings, regulator material'),
    (N'pilot',      N'Pilot',      N'Pilot / demonstration results'),
    (N'research',   N'Research',   N'Research tasks, market studies'),
    (N'news',       N'News',       N'Secondary news / digests'),
    (N'standards',  N'Standards',  N'Protocols and standards catalogues'),
    (N'other',      N'Other',      N'Catch-all (e.g. procurement portals)')
) AS s (category_id, name, description)
ON t.category_id = s.category_id
WHEN NOT MATCHED THEN
    INSERT (category_id, name, description)
    VALUES (s.category_id, s.name, s.description);
GO

-- ---------------------------------------------------------------------------
-- Sources & documents
-- ---------------------------------------------------------------------------

IF OBJECT_ID(N'dbo.sources', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.sources (
        source_id          NVARCHAR(64)   NOT NULL,  -- e.g. CA-04, NEWS-04
        organization       NVARCHAR(512)  NOT NULL,
        discovery_url      NVARCHAR(2048) NOT NULL,
        jurisdiction_id    NVARCHAR(64)   NOT NULL,
        rank               INT            NOT NULL,  -- 0 = first priority
        source_category_id NVARCHAR(64)   NULL,
        resource_area      NVARCHAR(MAX)  NULL,
        content_to_collect NVARCHAR(MAX)  NULL,
        selected_for_mvp   BIT            NOT NULL
                           CONSTRAINT DF_sources_selected_for_mvp DEFAULT (0),
        fetch_method       NVARCHAR(32)   NULL,      -- rss | html | pdf | api | manual
        tos_notes          NVARCHAR(MAX)  NULL,
        owner              NVARCHAR(256)  NULL,
        team_notes         NVARCHAR(MAX)  NULL,
        created_at         DATETIME2(3)   NOT NULL,
        CONSTRAINT PK_sources PRIMARY KEY (source_id),
        CONSTRAINT FK_sources_jurisdiction
            FOREIGN KEY (jurisdiction_id) REFERENCES dbo.jurisdictions (jurisdiction_id),
        CONSTRAINT FK_sources_source_category
            FOREIGN KEY (source_category_id) REFERENCES dbo.source_categories (source_category_id)
    );
END
GO

IF OBJECT_ID(N'dbo.source_suggested_tags', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.source_suggested_tags (
        source_id          NVARCHAR(64) NOT NULL,
        tag_id             INT          NOT NULL,
        CONSTRAINT PK_source_suggested_tags PRIMARY KEY (source_id, tag_id),
        CONSTRAINT FK_sst_source
            FOREIGN KEY (source_id) REFERENCES dbo.sources (source_id) ON DELETE CASCADE,
        CONSTRAINT FK_sst_tag
            FOREIGN KEY (tag_id) REFERENCES dbo.tags (tag_id)
    );
END
GO

IF OBJECT_ID(N'dbo.documents', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.documents (
        doc_id             NVARCHAR(128)  NOT NULL,  -- logical id across versions
        source_id          NVARCHAR(64)   NOT NULL,
        -- NVARCHAR(768) keeps (source_id, canonical_url) UNIQUE under Azure SQL
        -- 1700-byte nonclustered index key limit (NVARCHAR(64)+NVARCHAR(768)).
        canonical_url      NVARCHAR(768)  NOT NULL,
        title              NVARCHAR(1024) NOT NULL,
        publisher          NVARCHAR(512)  NOT NULL,
        jurisdiction_id    NVARCHAR(64)   NOT NULL,
        content_type       NVARCHAR(64)   NOT NULL,
        language           NVARCHAR(16)   NOT NULL
                           CONSTRAINT DF_documents_language DEFAULT (N'en'),
        is_time_sensitive  BIT            NOT NULL   -- gate change tracking
                           CONSTRAINT DF_documents_is_time_sensitive DEFAULT (0),
        created_at         DATETIME2(3)   NOT NULL,
        updated_at         DATETIME2(3)   NOT NULL,
        CONSTRAINT PK_documents PRIMARY KEY (doc_id),
        CONSTRAINT UQ_documents_source_canonical UNIQUE (source_id, canonical_url),
        CONSTRAINT FK_documents_source
            FOREIGN KEY (source_id) REFERENCES dbo.sources (source_id),
        CONSTRAINT FK_documents_jurisdiction
            FOREIGN KEY (jurisdiction_id) REFERENCES dbo.jurisdictions (jurisdiction_id)
        -- NOTE: current_version removed — derive from document_versions
    );
END
GO

IF NOT EXISTS (
    SELECT 1 FROM sys.indexes
    WHERE name = N'idx_documents_jurisdiction'
      AND object_id = OBJECT_ID(N'dbo.documents')
)
    CREATE INDEX idx_documents_jurisdiction
        ON dbo.documents (jurisdiction_id);
GO

IF NOT EXISTS (
    SELECT 1 FROM sys.indexes
    WHERE name = N'idx_documents_time_sensitive'
      AND object_id = OBJECT_ID(N'dbo.documents')
)
    CREATE INDEX idx_documents_time_sensitive
        ON dbo.documents (is_time_sensitive);
GO

-- ---------------------------------------------------------------------------
-- Versions (one table for all documents) + tags + change events
-- ---------------------------------------------------------------------------

IF OBJECT_ID(N'dbo.document_versions', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.document_versions (
        doc_id                    NVARCHAR(128)  NOT NULL,
        version                   INT            NOT NULL,
        supersedes_version        INT            NULL,
        published_at              DATETIME2(3)   NOT NULL,
        retrieved_at              DATETIME2(3)   NOT NULL,  -- TimelyRAG
        valid_from                DATETIME2(3)   NULL,      -- TimelyRAG
        valid_to                  DATETIME2(3)   NULL,      -- NULL = still current
        content_hash              NVARCHAR(64)   NOT NULL,  -- lowercase SHA-256 hex
        etag                      NVARCHAR(512)  NULL,
        last_modified_http        NVARCHAR(512)  NULL,
        raw_text                  NVARCHAR(MAX)  NOT NULL,
        status                    NVARCHAR(32)   NOT NULL
                                  CONSTRAINT DF_document_versions_status DEFAULT (N'active'),
        content_category_id       NVARCHAR(64)   NULL,
        student_category          NVARCHAR(256)  NULL,
        classification_confidence REAL           NULL,
        notes                     NVARCHAR(MAX)  NULL,
        created_at                DATETIME2(3)   NOT NULL,
        CONSTRAINT PK_document_versions PRIMARY KEY (doc_id, version),
        CONSTRAINT CK_document_versions_version CHECK (version >= 1),
        CONSTRAINT CK_document_versions_status
            CHECK (status IN (N'active', N'superseded', N'withdrawn', N'stub')),
        CONSTRAINT CK_document_versions_confidence
            CHECK (classification_confidence IS NULL
                   OR (classification_confidence >= 0
                       AND classification_confidence <= 1)),
        CONSTRAINT FK_document_versions_doc
            FOREIGN KEY (doc_id) REFERENCES dbo.documents (doc_id),
        CONSTRAINT FK_document_versions_category
            FOREIGN KEY (content_category_id) REFERENCES dbo.content_categories (category_id),
        CONSTRAINT FK_document_versions_supersedes
            FOREIGN KEY (doc_id, supersedes_version)
            REFERENCES dbo.document_versions (doc_id, version)
    );
END
GO

IF NOT EXISTS (
    SELECT 1 FROM sys.indexes
    WHERE name = N'idx_doc_versions_hash'
      AND object_id = OBJECT_ID(N'dbo.document_versions')
)
    CREATE INDEX idx_doc_versions_hash
        ON dbo.document_versions (content_hash);
GO

IF NOT EXISTS (
    SELECT 1 FROM sys.indexes
    WHERE name = N'idx_doc_versions_published'
      AND object_id = OBJECT_ID(N'dbo.document_versions')
)
    CREATE INDEX idx_doc_versions_published
        ON dbo.document_versions (published_at);
GO

IF NOT EXISTS (
    SELECT 1 FROM sys.indexes
    WHERE name = N'idx_doc_versions_retrieved'
      AND object_id = OBJECT_ID(N'dbo.document_versions')
)
    CREATE INDEX idx_doc_versions_retrieved
        ON dbo.document_versions (retrieved_at);
GO

IF NOT EXISTS (
    SELECT 1 FROM sys.indexes
    WHERE name = N'idx_doc_versions_category'
      AND object_id = OBJECT_ID(N'dbo.document_versions')
)
    CREATE INDEX idx_doc_versions_category
        ON dbo.document_versions (content_category_id);
GO

IF NOT EXISTS (
    SELECT 1 FROM sys.indexes
    WHERE name = N'idx_doc_versions_status'
      AND object_id = OBJECT_ID(N'dbo.document_versions')
)
    CREATE INDEX idx_doc_versions_status
        ON dbo.document_versions (status);
GO

IF NOT EXISTS (
    SELECT 1 FROM sys.indexes
    WHERE name = N'idx_doc_versions_valid_to'
      AND object_id = OBJECT_ID(N'dbo.document_versions')
)
    CREATE INDEX idx_doc_versions_valid_to
        ON dbo.document_versions (valid_to);
GO

IF OBJECT_ID(N'dbo.document_version_tags', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.document_version_tags (
        doc_id             NVARCHAR(128) NOT NULL,
        version            INT           NOT NULL,
        tag_id             INT           NOT NULL,
        CONSTRAINT PK_document_version_tags PRIMARY KEY (doc_id, version, tag_id),
        CONSTRAINT FK_dvt_tag
            FOREIGN KEY (tag_id) REFERENCES dbo.tags (tag_id),
        CONSTRAINT FK_dvt_version
            FOREIGN KEY (doc_id, version)
            REFERENCES dbo.document_versions (doc_id, version) ON DELETE CASCADE
    );
END
GO

IF OBJECT_ID(N'dbo.document_change_events', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.document_change_events (
        event_id           INT            NOT NULL IDENTITY(1,1),
        doc_id             NVARCHAR(128)  NOT NULL,
        from_version       INT            NULL,
        to_version         INT            NOT NULL,
        detected_at        DATETIME2(3)   NOT NULL,
        change_kind        NVARCHAR(32)   NOT NULL,
        content_hash_before NVARCHAR(64)  NULL,
        content_hash_after  NVARCHAR(64)  NOT NULL,
        summary            NVARCHAR(MAX)  NULL,
        CONSTRAINT PK_document_change_events PRIMARY KEY (event_id),
        CONSTRAINT CK_document_change_events_kind
            CHECK (change_kind IN (N'created', N'updated', N'withdrawn', N'restored')),
        CONSTRAINT FK_dce_doc
            FOREIGN KEY (doc_id) REFERENCES dbo.documents (doc_id)
    );
END
GO

-- ---------------------------------------------------------------------------
-- Chunks (slim) + embeddings (Task 4 populate; Task 1 owns DDL)
-- ---------------------------------------------------------------------------

IF OBJECT_ID(N'dbo.chunks', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.chunks (
        chunk_id           NVARCHAR(128) NOT NULL,
        doc_id             NVARCHAR(128) NOT NULL,
        doc_version        INT           NOT NULL,
        chunk_index        INT           NOT NULL,
        text               NVARCHAR(MAX) NOT NULL,
        token_estimate     INT           NULL,
        content_hash       NVARCHAR(64)  NOT NULL,
        CONSTRAINT PK_chunks PRIMARY KEY (chunk_id),
        CONSTRAINT CK_chunks_chunk_index CHECK (chunk_index >= 0),
        CONSTRAINT UQ_chunks_doc_version_index UNIQUE (doc_id, doc_version, chunk_index),
        CONSTRAINT FK_chunks_version
            FOREIGN KEY (doc_id, doc_version)
            REFERENCES dbo.document_versions (doc_id, version)
    );
END
GO

IF NOT EXISTS (
    SELECT 1 FROM sys.indexes
    WHERE name = N'idx_chunks_doc'
      AND object_id = OBJECT_ID(N'dbo.chunks')
)
    CREATE INDEX idx_chunks_doc
        ON dbo.chunks (doc_id, doc_version);
GO

IF OBJECT_ID(N'dbo.embeddings', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.embeddings (
        chunk_id           NVARCHAR(128) NOT NULL,
        model              NVARCHAR(128) NOT NULL,  -- e.g. text-embedding-3-small
        embedding_id       NVARCHAR(128) NOT NULL,  -- Qdrant / vector-store point id
        dimensions         INT           NOT NULL,
        created_at         DATETIME2(3)  NOT NULL,
        CONSTRAINT PK_embeddings PRIMARY KEY (chunk_id, model),
        CONSTRAINT FK_embeddings_chunk
            FOREIGN KEY (chunk_id) REFERENCES dbo.chunks (chunk_id) ON DELETE CASCADE
    );
END
GO

IF NOT EXISTS (
    SELECT 1 FROM sys.indexes
    WHERE name = N'idx_embeddings_model'
      AND object_id = OBJECT_ID(N'dbo.embeddings')
)
    CREATE INDEX idx_embeddings_model
        ON dbo.embeddings (model);
GO

IF NOT EXISTS (
    SELECT 1 FROM sys.indexes
    WHERE name = N'idx_embeddings_point'
      AND object_id = OBJECT_ID(N'dbo.embeddings')
)
    CREATE INDEX idx_embeddings_point
        ON dbo.embeddings (embedding_id);
GO

-- ---------------------------------------------------------------------------
-- Convenience view: active (current) version per document
-- ---------------------------------------------------------------------------

CREATE OR ALTER VIEW dbo.v_document_current
AS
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
FROM dbo.documents d
INNER JOIN dbo.document_versions v
    ON v.doc_id = d.doc_id
   AND v.status = N'active';
GO
