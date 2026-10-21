-- V2G Intelligence Platform - Schema + TimelyRAG (Azure SQL / SQL Server Standard)
-- Mirrors ddl-v3-timelyrag.sqlite.sql with T-SQL types.
-- ERD: docs/erd-schema.png
--
-- Type map (SQLite → SQL Server):
--   INTEGER PK AUTOINCREMENT → INT IDENTITY(1,1)
--   TEXT ids/labels          → NVARCHAR(n); raw_text → NVARCHAR(MAX)
--   INTEGER 0/1              → BIT
--   ISO-8601 TEXT            → DATETIME2(3)
--
-- Naming: snake_case (matches SQLite). Frank PascalCase → see schema-v3-tables-and-columns.md.
-- Idempotent CREATE IF NOT EXISTS. Does NOT DROP existing tables.
-- No content_categories. New: source_endpoints. Documents require endpoint_id.

SET NOCOUNT ON;
SET XACT_ABORT ON;
GO

-- ---------------------------------------------------------------------------
-- Lookups
-- ---------------------------------------------------------------------------

IF OBJECT_ID(N'dbo.jurisdictions', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.jurisdictions (
        jurisdiction_id    INT           NOT NULL IDENTITY(1,1),
        jurisdiction_code  NVARCHAR(64)  NOT NULL,
        name               NVARCHAR(256) NOT NULL,
        created_at         DATETIME2(3)  NOT NULL,
        CONSTRAINT PK_jurisdictions PRIMARY KEY (jurisdiction_id),
        CONSTRAINT UQ_jurisdictions_code UNIQUE (jurisdiction_code),
        CONSTRAINT UQ_jurisdictions_name UNIQUE (name)
    );
END
GO

IF OBJECT_ID(N'dbo.source_categories', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.source_categories (
        source_category_id   INT           NOT NULL IDENTITY(1,1),
        source_category_code NVARCHAR(64)  NOT NULL,
        name                 NVARCHAR(256) NOT NULL,
        description          NVARCHAR(MAX) NULL,
        CONSTRAINT PK_source_categories PRIMARY KEY (source_category_id),
        CONSTRAINT UQ_source_categories_code UNIQUE (source_category_code),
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

-- ---------------------------------------------------------------------------
-- Sources & endpoints
-- ---------------------------------------------------------------------------

IF OBJECT_ID(N'dbo.sources', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.sources (
        source_id          INT            NOT NULL IDENTITY(1,1),
        source_code        NVARCHAR(64)   NOT NULL,
        organization       NVARCHAR(512)  NOT NULL,
        discovery_url      NVARCHAR(2048) NOT NULL,
        jurisdiction_id    INT            NOT NULL,
        rank               INT            NOT NULL,
        source_category_id INT            NULL,
        resource_area      NVARCHAR(MAX)  NULL,
        content_to_collect NVARCHAR(MAX)  NULL,
        selected_for_mvp   BIT            NOT NULL
                           CONSTRAINT DF_sources_selected_for_mvp DEFAULT (0),
        tos_notes          NVARCHAR(MAX)  NULL,
        owner              NVARCHAR(256)  NULL,
        team_notes         NVARCHAR(MAX)  NULL,
        created_at         DATETIME2(3)   NOT NULL,
        CONSTRAINT PK_sources PRIMARY KEY (source_id),
        CONSTRAINT UQ_sources_code UNIQUE (source_code),
        CONSTRAINT FK_sources_jurisdiction
            FOREIGN KEY (jurisdiction_id) REFERENCES dbo.jurisdictions (jurisdiction_id),
        CONSTRAINT FK_sources_source_category
            FOREIGN KEY (source_category_id) REFERENCES dbo.source_categories (source_category_id)
    );
END
GO

IF OBJECT_ID(N'dbo.source_endpoints', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.source_endpoints (
        endpoint_id        INT            NOT NULL IDENTITY(1,1),
        source_id          INT            NOT NULL,
        endpoint_name      NVARCHAR(512)  NOT NULL,
        url                NVARCHAR(2048) NOT NULL,
        ingestion_method   NVARCHAR(32)   NOT NULL,
        content_type       NVARCHAR(16)   NOT NULL,
        is_active          BIT            NOT NULL
                           CONSTRAINT DF_source_endpoints_is_active DEFAULT (1),
        CONSTRAINT PK_source_endpoints PRIMARY KEY (endpoint_id),
        CONSTRAINT CK_source_endpoints_method
            CHECK (ingestion_method IN (N'feed', N'crawl', N'manual_upload')),
        CONSTRAINT CK_source_endpoints_ctype
            CHECK (content_type IN (N'html', N'pdf', N'xml')),
        CONSTRAINT FK_source_endpoints_source
            FOREIGN KEY (source_id) REFERENCES dbo.sources (source_id) ON DELETE CASCADE
    );
END
GO

IF NOT EXISTS (
    SELECT 1 FROM sys.indexes
    WHERE name = N'UQ_source_endpoints_source_url'
      AND object_id = OBJECT_ID(N'dbo.source_endpoints')
)
    CREATE UNIQUE INDEX UQ_source_endpoints_source_url
        ON dbo.source_endpoints (source_id, url);
GO

IF NOT EXISTS (
    SELECT 1 FROM sys.indexes
    WHERE name = N'idx_source_endpoints_source'
      AND object_id = OBJECT_ID(N'dbo.source_endpoints')
)
    CREATE INDEX idx_source_endpoints_source
        ON dbo.source_endpoints (source_id);
GO

IF OBJECT_ID(N'dbo.source_suggested_tags', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.source_suggested_tags (
        source_id          INT NOT NULL,
        tag_id             INT NOT NULL,
        CONSTRAINT PK_source_suggested_tags PRIMARY KEY (source_id, tag_id),
        CONSTRAINT FK_sst_source
            FOREIGN KEY (source_id) REFERENCES dbo.sources (source_id) ON DELETE CASCADE,
        CONSTRAINT FK_sst_tag
            FOREIGN KEY (tag_id) REFERENCES dbo.tags (tag_id)
    );
END
GO

-- ---------------------------------------------------------------------------
-- Documents
-- ---------------------------------------------------------------------------

IF OBJECT_ID(N'dbo.documents', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.documents (
        document_id        INT            NOT NULL IDENTITY(1,1),
        doc_code           NVARCHAR(128)  NOT NULL,
        source_id          INT            NOT NULL,
        endpoint_id        INT            NOT NULL,
        -- NVARCHAR(768) keeps (source_id, canonical_url) under Azure SQL index key limit
        canonical_url      NVARCHAR(768)  NOT NULL,
        title              NVARCHAR(1024) NOT NULL,
        publisher          NVARCHAR(512)  NOT NULL,
        jurisdiction_id    INT            NOT NULL,
        document_type      NVARCHAR(32)   NOT NULL,
        blob_storage_path  NVARCHAR(2048) NULL,
        language           NVARCHAR(16)   NOT NULL
                           CONSTRAINT DF_documents_language DEFAULT (N'en'),
        is_time_sensitive  BIT            NOT NULL
                           CONSTRAINT DF_documents_is_time_sensitive DEFAULT (0),
        created_at         DATETIME2(3)   NOT NULL,
        updated_at         DATETIME2(3)   NOT NULL,
        CONSTRAINT PK_documents PRIMARY KEY (document_id),
        CONSTRAINT UQ_documents_doc_code UNIQUE (doc_code),
        CONSTRAINT UQ_documents_source_canonical UNIQUE (source_id, canonical_url),
        CONSTRAINT CK_documents_type
            CHECK (document_type IN (N'article', N'news', N'event', N'policy')),
        CONSTRAINT FK_documents_source
            FOREIGN KEY (source_id) REFERENCES dbo.sources (source_id),
        CONSTRAINT FK_documents_endpoint
            FOREIGN KEY (endpoint_id) REFERENCES dbo.source_endpoints (endpoint_id),
        CONSTRAINT FK_documents_jurisdiction
            FOREIGN KEY (jurisdiction_id) REFERENCES dbo.jurisdictions (jurisdiction_id)
    );
END
GO

IF NOT EXISTS (
    SELECT 1 FROM sys.indexes
    WHERE name = N'idx_documents_jurisdiction'
      AND object_id = OBJECT_ID(N'dbo.documents')
)
    CREATE INDEX idx_documents_jurisdiction ON dbo.documents (jurisdiction_id);
GO

IF NOT EXISTS (
    SELECT 1 FROM sys.indexes
    WHERE name = N'idx_documents_time_sensitive'
      AND object_id = OBJECT_ID(N'dbo.documents')
)
    CREATE INDEX idx_documents_time_sensitive ON dbo.documents (is_time_sensitive);
GO

IF NOT EXISTS (
    SELECT 1 FROM sys.indexes
    WHERE name = N'idx_documents_endpoint'
      AND object_id = OBJECT_ID(N'dbo.documents')
)
    CREATE INDEX idx_documents_endpoint ON dbo.documents (endpoint_id);
GO

IF NOT EXISTS (
    SELECT 1 FROM sys.indexes
    WHERE name = N'idx_documents_type'
      AND object_id = OBJECT_ID(N'dbo.documents')
)
    CREATE INDEX idx_documents_type ON dbo.documents (document_type);
GO

-- ---------------------------------------------------------------------------
-- Versions + tags + change events
-- ---------------------------------------------------------------------------

IF OBJECT_ID(N'dbo.document_versions', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.document_versions (
        document_id               INT            NOT NULL,
        version                   INT            NOT NULL,
        supersedes_version        INT            NULL,
        published_at              DATETIME2(3)   NOT NULL,
        retrieved_at              DATETIME2(3)   NOT NULL,
        valid_from                DATETIME2(3)   NULL,
        valid_to                  DATETIME2(3)   NULL,
        content_hash              NVARCHAR(64)   NOT NULL,
        etag                      NVARCHAR(512)  NULL,
        last_modified_http        NVARCHAR(512)  NULL,
        raw_text                  NVARCHAR(MAX)  NOT NULL,
        status                    NVARCHAR(32)   NOT NULL
                                  CONSTRAINT DF_document_versions_status DEFAULT (N'active'),
        classification_confidence REAL           NULL,
        notes                     NVARCHAR(MAX)  NULL,
        created_at                DATETIME2(3)   NOT NULL,
        CONSTRAINT PK_document_versions PRIMARY KEY (document_id, version),
        CONSTRAINT CK_document_versions_version CHECK (version >= 1),
        CONSTRAINT CK_document_versions_status
            CHECK (status IN (N'active', N'superseded', N'withdrawn', N'stub')),
        CONSTRAINT CK_document_versions_confidence
            CHECK (classification_confidence IS NULL
                   OR (classification_confidence >= 0
                       AND classification_confidence <= 1)),
        CONSTRAINT FK_document_versions_doc
            FOREIGN KEY (document_id) REFERENCES dbo.documents (document_id),
        CONSTRAINT FK_document_versions_supersedes
            FOREIGN KEY (document_id, supersedes_version)
            REFERENCES dbo.document_versions (document_id, version)
    );
END
GO

IF NOT EXISTS (
    SELECT 1 FROM sys.indexes
    WHERE name = N'idx_doc_versions_hash'
      AND object_id = OBJECT_ID(N'dbo.document_versions')
)
    CREATE INDEX idx_doc_versions_hash ON dbo.document_versions (content_hash);
GO

IF NOT EXISTS (
    SELECT 1 FROM sys.indexes
    WHERE name = N'idx_doc_versions_published'
      AND object_id = OBJECT_ID(N'dbo.document_versions')
)
    CREATE INDEX idx_doc_versions_published ON dbo.document_versions (published_at);
GO

IF NOT EXISTS (
    SELECT 1 FROM sys.indexes
    WHERE name = N'idx_doc_versions_retrieved'
      AND object_id = OBJECT_ID(N'dbo.document_versions')
)
    CREATE INDEX idx_doc_versions_retrieved ON dbo.document_versions (retrieved_at);
GO

IF NOT EXISTS (
    SELECT 1 FROM sys.indexes
    WHERE name = N'idx_doc_versions_status'
      AND object_id = OBJECT_ID(N'dbo.document_versions')
)
    CREATE INDEX idx_doc_versions_status ON dbo.document_versions (status);
GO

IF NOT EXISTS (
    SELECT 1 FROM sys.indexes
    WHERE name = N'idx_doc_versions_valid_to'
      AND object_id = OBJECT_ID(N'dbo.document_versions')
)
    CREATE INDEX idx_doc_versions_valid_to ON dbo.document_versions (valid_to);
GO

IF OBJECT_ID(N'dbo.document_version_tags', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.document_version_tags (
        document_id        INT NOT NULL,
        version            INT NOT NULL,
        tag_id             INT NOT NULL,
        CONSTRAINT PK_document_version_tags PRIMARY KEY (document_id, version, tag_id),
        CONSTRAINT FK_dvt_version
            FOREIGN KEY (document_id, version)
            REFERENCES dbo.document_versions (document_id, version) ON DELETE CASCADE,
        CONSTRAINT FK_dvt_tag
            FOREIGN KEY (tag_id) REFERENCES dbo.tags (tag_id)
    );
END
GO

IF OBJECT_ID(N'dbo.document_change_events', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.document_change_events (
        event_id            INT            NOT NULL IDENTITY(1,1),
        document_id         INT            NOT NULL,
        from_version        INT            NULL,
        to_version          INT            NOT NULL,
        detected_at         DATETIME2(3)   NOT NULL,
        change_kind         NVARCHAR(32)   NOT NULL,
        content_hash_before NVARCHAR(64)   NULL,
        content_hash_after  NVARCHAR(64)   NOT NULL,
        summary             NVARCHAR(MAX)  NULL,
        CONSTRAINT PK_document_change_events PRIMARY KEY (event_id),
        CONSTRAINT CK_dce_kind
            CHECK (change_kind IN (N'created', N'updated', N'withdrawn', N'restored')),
        CONSTRAINT FK_dce_doc
            FOREIGN KEY (document_id) REFERENCES dbo.documents (document_id)
    );
END
GO

-- ---------------------------------------------------------------------------
-- Chunks + embeddings
-- ---------------------------------------------------------------------------

IF OBJECT_ID(N'dbo.chunks', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.chunks (
        chunk_id           INT            NOT NULL IDENTITY(1,1),
        document_id        INT            NOT NULL,
        doc_version        INT            NOT NULL,
        chunk_index        INT            NOT NULL,
        text               NVARCHAR(MAX)  NOT NULL,
        token_estimate     INT            NULL,
        content_hash       NVARCHAR(64)   NOT NULL,
        CONSTRAINT PK_chunks PRIMARY KEY (chunk_id),
        CONSTRAINT CK_chunks_index CHECK (chunk_index >= 0),
        CONSTRAINT UQ_chunks_doc_version_index UNIQUE (document_id, doc_version, chunk_index),
        CONSTRAINT FK_chunks_version
            FOREIGN KEY (document_id, doc_version)
            REFERENCES dbo.document_versions (document_id, version)
    );
END
GO

IF NOT EXISTS (
    SELECT 1 FROM sys.indexes
    WHERE name = N'idx_chunks_doc'
      AND object_id = OBJECT_ID(N'dbo.chunks')
)
    CREATE INDEX idx_chunks_doc ON dbo.chunks (document_id, doc_version);
GO

IF OBJECT_ID(N'dbo.embeddings', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.embeddings (
        chunk_id           INT            NOT NULL,
        model              NVARCHAR(128)  NOT NULL,
        embedding_id       NVARCHAR(128)  NOT NULL,
        dimensions         INT            NOT NULL,
        created_at         DATETIME2(3)   NOT NULL,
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
    CREATE INDEX idx_embeddings_model ON dbo.embeddings (model);
GO

IF NOT EXISTS (
    SELECT 1 FROM sys.indexes
    WHERE name = N'idx_embeddings_point'
      AND object_id = OBJECT_ID(N'dbo.embeddings')
)
    CREATE INDEX idx_embeddings_point ON dbo.embeddings (embedding_id);
GO

-- ---------------------------------------------------------------------------
-- View: active version per document
-- ---------------------------------------------------------------------------

IF OBJECT_ID(N'dbo.v_document_current', N'V') IS NOT NULL
    DROP VIEW dbo.v_document_current;
GO

CREATE VIEW dbo.v_document_current AS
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
FROM dbo.documents d
JOIN dbo.sources s ON s.source_id = d.source_id
JOIN dbo.document_versions v
  ON v.document_id = d.document_id
 AND v.status = N'active';
GO
