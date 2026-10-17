-- =============================================================================
-- V2G Intelligence Platform — Schema v3 + TimelyRAG + LIVE MOCK DATA
-- Azure SQL / SQL Server Standard
-- =============================================================================
-- Schema base: ddl-v3-timelyrag.sqlserver.sql
-- Source of truth: data/v2g.sqlite3 (Schema v3 mock)
--
-- HOW TO RUN IN SSMS
--   1. Connect to your Azure SQL / SQL Server instance.
--   2. Select (or CREATE) the target database. This script does not CREATE DATABASE.
--   3. Execute (F5) once.
--
-- RESEED: DELETE child→parent, then INSERT (IDENTITY_INSERT where needed).
-- EMPTY IN SOURCE: chunks, embeddings
--   jurisdictions: 4
--   source_categories: 15
--   tags: 100
--   sources: 20
--   source_endpoints: 29
--   source_suggested_tags: 97
--   documents: 18
--   document_versions: 19
--   document_version_tags: 108
--   document_change_events: 19
-- =============================================================================

-- V2G Intelligence Platform — Schema v3 + TimelyRAG (Azure SQL / SQL Server Standard)
-- Mirrors ddl-v3-timelyrag.sqlite.sql with T-SQL types.
-- ERD: docs/erd-v3.png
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

SET NOCOUNT ON;
SET XACT_ABORT ON;
GO

-- ---------------------------------------------------------------------------
-- Clear seed data (child → parent). Tables retained.
-- ---------------------------------------------------------------------------
DELETE FROM dbo.embeddings;
DELETE FROM dbo.chunks;
DELETE FROM dbo.document_version_tags;
DELETE FROM dbo.document_change_events;
DELETE FROM dbo.document_versions;
DELETE FROM dbo.documents;
DELETE FROM dbo.source_suggested_tags;
DELETE FROM dbo.source_endpoints;
DELETE FROM dbo.sources;
DELETE FROM dbo.tags;
DELETE FROM dbo.source_categories;
DELETE FROM dbo.jurisdictions;
GO

SET IDENTITY_INSERT dbo.jurisdictions ON;
GO
INSERT INTO dbo.jurisdictions (jurisdiction_id, jurisdiction_code, name, created_at) VALUES (1, N'bc', N'British Columbia', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.jurisdictions (jurisdiction_id, jurisdiction_code, name, created_at) VALUES (2, N'ca', N'Canada', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.jurisdictions (jurisdiction_id, jurisdiction_code, name, created_at) VALUES (3, N'intl', N'International', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.jurisdictions (jurisdiction_id, jurisdiction_code, name, created_at) VALUES (4, N'us-ca', N'United States / California', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
GO
SET IDENTITY_INSERT dbo.jurisdictions OFF;
GO

SET IDENTITY_INSERT dbo.source_categories ON;
GO
INSERT INTO dbo.source_categories (source_category_id, source_category_code, name, description) VALUES (1, N'consulting-research', N'Consulting research', N'Consulting / research firms publishing market studies, flexibility analyses, and advisory reports (absorbs former Research content shelf for these publishers).');
INSERT INTO dbo.source_categories (source_category_id, source_category_code, name, description) VALUES (2, N'funder-innovation-ecosystem', N'Funder / innovation ecosystem', N'Innovation funders and climate-tech ecosystems (calls, cohort news, commercialization).');
INSERT INTO dbo.source_categories (source_category_id, source_category_code, name, description) VALUES (3, N'funding-government', N'Funding / government', N'Government funding programs and open calls (absorbs former Funding shelf for gov portals).');
INSERT INTO dbo.source_categories (source_category_id, source_category_code, name, description) VALUES (4, N'funding-policy', N'Funding / policy', N'Government pages that mix incentive policy with program eligibility guidance.');
INSERT INTO dbo.source_categories (source_category_id, source_category_code, name, description) VALUES (5, N'industry-association', N'Industry association', N'Industry associations: policy briefs, filings libraries, member guidance (policy / research-style pages).');
INSERT INTO dbo.source_categories (source_category_id, source_category_code, name, description) VALUES (6, N'policy-government', N'Policy / government', N'Government energy / climate ministries publishing policy and program direction.');
INSERT INTO dbo.source_categories (source_category_id, source_category_code, name, description) VALUES (7, N'procurement-government', N'Procurement / government', N'Public procurement portals (RFPs, notices) — former Other/procurement shelf.');
INSERT INTO dbo.source_categories (source_category_id, source_category_code, name, description) VALUES (8, N'regulator', N'Regulator', N'Regulators and commission proceedings (absorbs former Regulation shelf for filings).');
INSERT INTO dbo.source_categories (source_category_id, source_category_code, name, description) VALUES (9, N'research-collaboration', N'Research collaboration', N'International research tasks and collaboration portals (research overviews).');
INSERT INTO dbo.source_categories (source_category_id, source_category_code, name, description) VALUES (10, N'secondary-news-specialist-publication', N'Secondary news / specialist publication', N'Specialist news and digests (absorbs former News content shelf).');
INSERT INTO dbo.source_categories (source_category_id, source_category_code, name, description) VALUES (11, N'standard', N'Standard', N'Formal standards catalogue entries (ISO and similar) — former Standards shelf.');
INSERT INTO dbo.source_categories (source_category_id, source_category_code, name, description) VALUES (12, N'standard-protocol', N'Standard / protocol', N'Protocol alliances publishing specs and overviews (OCPP, OpenADR, …).');
INSERT INTO dbo.source_categories (source_category_id, source_category_code, name, description) VALUES (13, N'standards-development-organization', N'Standards development organization', N'Standards development organizations (CSA and peers).');
INSERT INTO dbo.source_categories (source_category_id, source_category_code, name, description) VALUES (14, N'standards-ecosystem', N'Standards ecosystem', N'Standards ecosystem bodies (explainers, adoption guidance — e.g. CharIN).');
INSERT INTO dbo.source_categories (source_category_id, source_category_code, name, description) VALUES (15, N'utility-programs', N'Utility / programs', N'Utility program and rate pages (fleet / EV programs; pilot-style operational content).');
GO
SET IDENTITY_INSERT dbo.source_categories OFF;
GO

SET IDENTITY_INSERT dbo.tags ON;
GO
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (1, N'VGI', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (2, N'policy', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (3, N'industry', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (4, N'California', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (5, N'secondary', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (6, N'V2G', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (7, N'news', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (8, N'pilot', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (9, N'discovery', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (10, N'Canada', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (11, N'federal', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (12, N'funding', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (13, N'charging infrastructure', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (14, N'association', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (15, N'market', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (16, N'CSA', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (17, N'standard', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (18, N'EV', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (19, N'grid interconnection', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (20, N'consulting', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (21, N'research', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (22, N'electrification', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (23, N'flexibility', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (24, N'utilities', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (25, N'BC', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (26, N'utility', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (27, N'tariff', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (28, N'regulator', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (29, N'proceeding', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (30, N'provincial', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (31, N'ICE Fund', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (32, N'clean energy', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (33, N'demonstration', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (34, N'NorthX', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (35, N'climate tech', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (36, N'commercialization', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (37, N'procurement', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (38, N'tender', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (39, N'RFP', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (40, N'contract award', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (41, N'charging', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (42, N'energy', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (43, N'ministry', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (44, N'energy policy', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (45, N'climate', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (46, N'electricity', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (47, N'PG&E', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (48, N'fleet', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (49, N'International', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (50, N'bidirectional charging', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (51, N'interoperability', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (52, N'ISO 15118', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (53, N'communication', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (54, N'CharIN', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (55, N'Plug & Charge', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (56, N'OCPP', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (57, N'charger', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (58, N'backend', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (59, N'OpenADR', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (60, N'demand response', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (61, N'DER', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (62, N'EV charging', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (63, N'rates', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (64, N'BCUC', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (65, N'CleanBC', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (66, N'Go Electric', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (67, N'depot', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (68, N'filings', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (69, N'workshop', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (70, N'Rule 21', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (71, N'export compensation', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (72, N'cybersecurity', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (73, N'NRCan', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (74, N'ZEVIP', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (75, N'EMC', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (76, N'managed charging', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (77, N'IEA', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (78, N'bidirectional', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (79, N'bus', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (80, N'Europe', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (81, N'British Columbia', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (82, N'metadata-only', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (83, N'smart charging', CAST(N'2026-10-05T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (84, N'utility-programs', CAST(N'2026-10-16T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (85, N'regulator-proceedings', CAST(N'2026-10-16T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (86, N'provincial-incentive', CAST(N'2026-10-16T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (87, N'provincial-funding', CAST(N'2026-10-16T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (88, N'procurement-rfp', CAST(N'2026-10-16T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (89, N'resource-library', CAST(N'2026-10-16T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (90, N'policy-brief', CAST(N'2026-10-16T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (91, N'federal-funding', CAST(N'2026-10-16T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (92, N'association-policy', CAST(N'2026-10-16T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (93, N'market-study', CAST(N'2026-10-16T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (94, N'research-task', CAST(N'2026-10-16T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (95, N'pilot-results', CAST(N'2026-10-16T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (96, N'funding-discovery', CAST(N'2026-10-16T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (97, N'news-digest', CAST(N'2026-10-16T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (98, N'standards-metadata', CAST(N'2026-10-16T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (99, N'standards-explainer', CAST(N'2026-10-16T00:00:00' AS DATETIME2(3)));
INSERT INTO dbo.tags (tag_id, tag, created_at) VALUES (100, N'protocol-overview', CAST(N'2026-10-16T00:00:00' AS DATETIME2(3)));
GO
SET IDENTITY_INSERT dbo.tags OFF;
GO

SET IDENTITY_INSERT dbo.sources ON;
GO
INSERT INTO dbo.sources (source_id, source_code, organization, discovery_url, jurisdiction_id, rank, source_category_id, resource_area, content_to_collect, selected_for_mvp, tos_notes, owner, team_notes, created_at) VALUES (1, N'CA-04', N'Vehicle-Grid Integration Council', N'https://www.vgicouncil.org/', 4, 0, 5, N'VGI policy and market resources', N'Policy briefs, filings, news and public resources', 1, N'Inspect robots.txt and terms before scheduled crawl.', NULL, N'Rank 0 priority — VGI council (sponsor "VGI" site).', CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.sources (source_id, source_code, organization, discovery_url, jurisdiction_id, rank, source_category_id, resource_area, content_to_collect, selected_for_mvp, tos_notes, owner, team_notes, created_at) VALUES (2, N'NEWS-04', N'V2G News', N'https://v2gnews.com/', 3, 0, 10, N'Vehicle-to-grid news, analysis and curated developments', N'V2G pilot updates, policy developments, expert interviews, newsletters and curated external announcements
', 1, N'Secondary discovery source — confirm funding/tariff status on official pages.
', NULL, N'Rank 0 priority — specialist V2G news (sponsor "V2G" site).', CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.sources (source_id, source_code, organization, discovery_url, jurisdiction_id, rank, source_category_id, resource_area, content_to_collect, selected_for_mvp, tos_notes, owner, team_notes, created_at) VALUES (3, N'BC-01', N'BC Hydro', N'https://www.bchydro.com/powersmart/electric-vehicles.html', 1, 1, 15, N'Electric vehicle resources, rates and programs', N'Utility program pages, rates, pilots and guidance', 1, NULL, NULL, N'Core BC utility for fleet/V2G program questions.', CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.sources (source_id, source_code, organization, discovery_url, jurisdiction_id, rank, source_category_id, resource_area, content_to_collect, selected_for_mvp, tos_notes, owner, team_notes, created_at) VALUES (4, N'BC-02', N'BC Utilities Commission', N'https://www.bcuc.com/OurWork/Proceedings.aspx', 1, 1, 8, N'Proceedings and decisions', N'Proceeding records, orders, decisions and evidence', 1, NULL, NULL, NULL, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.sources (source_id, source_code, organization, discovery_url, jurisdiction_id, rank, source_category_id, resource_area, content_to_collect, selected_for_mvp, tos_notes, owner, team_notes, created_at) VALUES (5, N'BC-03', N'CleanBC / Government of British Columbia', N'https://www2.gov.bc.ca/gov/content/industry/electricity-alternative-energy/transportation-energies/clean-transportation-policies-programs/clean-energy-vehicle-program', 1, 1, 4, N'Go Electric programs', N'Program pages and linked guides', 0, NULL, NULL, NULL, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.sources (source_id, source_code, organization, discovery_url, jurisdiction_id, rank, source_category_id, resource_area, content_to_collect, selected_for_mvp, tos_notes, owner, team_notes, created_at) VALUES (6, N'BC-04', N'Innovative Clean Energy (ICE) Fund — Government of British Columbia', N'https://www2.gov.bc.ca/gov/content/industry/electricity-alternative-energy/innovative-clean-energy-solutions/innovative-clean-energy-ice-fund', 1, 1, 3, N'Pre-commercial clean-energy technology funding and demonstration', N'Funding calls, applicant guides, eligibility rules, funded-project lists, performance reports and program updates
', 1, NULL, NULL, N'Strong candidate for "open funding in BC" questions.', CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.sources (source_id, source_code, organization, discovery_url, jurisdiction_id, rank, source_category_id, resource_area, content_to_collect, selected_for_mvp, tos_notes, owner, team_notes, created_at) VALUES (7, N'BC-05', N'NorthX Climate Tech', N'https://northx.ca/', 1, 1, 2, N'Climate hard-tech funding, commercialization and market intelligence', N'Calls for innovation, applicant guides, portfolio projects, investment announcements, reports and market intelligence
', 0, NULL, NULL, NULL, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.sources (source_id, source_code, organization, discovery_url, jurisdiction_id, rank, source_category_id, resource_area, content_to_collect, selected_for_mvp, tos_notes, owner, team_notes, created_at) VALUES (8, N'BC-07', N'BC Bid — Government of British Columbia', N'https://www.bcbid.gov.bc.ca/', 1, 1, 7, N'Public-sector procurement opportunities and contract awards', N'Open and closed opportunities, amendments, solicitation documents, award notices and buyer information relevant to energy, EVs, charging and grid services
', 1, N'Procurement portal — check ToS/automation rules carefully.', NULL, N'Different fetch treatment than news sites.', CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.sources (source_id, source_code, organization, discovery_url, jurisdiction_id, rank, source_category_id, resource_area, content_to_collect, selected_for_mvp, tos_notes, owner, team_notes, created_at) VALUES (9, N'BC-08', N'Ministry of Energy and Climate Solutions — Government of British Columbia', N'https://www2.gov.bc.ca/gov/content/governments/organizational-structure/ministries-organizations/ministries/energy', 1, 1, 6, N'Electricity, alternative energy, climate-aligned policy and programs', N'Policy and program pages, strategies, consultations, reports, funding announcements and ministry news
', 0, NULL, NULL, NULL, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.sources (source_id, source_code, organization, discovery_url, jurisdiction_id, rank, source_category_id, resource_area, content_to_collect, selected_for_mvp, tos_notes, owner, team_notes, created_at) VALUES (10, N'CA-05', N'Pacific Gas and Electric Company (PG&E)', N'https://www.pge.com/en/clean-energy/electric-vehicles.html', 4, 1, 15, N'Commercial EV rates, fleet charging and transportation programs', N'Program pages, commercial rates, fleet guidance and tariff documents', 1, NULL, NULL, N'US utility contrast for BC vs California questions.', CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.sources (source_id, source_code, organization, discovery_url, jurisdiction_id, rank, source_category_id, resource_area, content_to_collect, selected_for_mvp, tos_notes, owner, team_notes, created_at) VALUES (11, N'CAN-01', N'Natural Resources Canada', N'https://natural-resources.canada.ca/', 2, 1, 3, N'Energy efficiency, transportation and alternative fuels', N'Program pages, applicant guides, calls and updates', 1, N'Government site; prefer official program URLs for status.', NULL, N'NRCan → funding programs, not research reports.', CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.sources (source_id, source_code, organization, discovery_url, jurisdiction_id, rank, source_category_id, resource_area, content_to_collect, selected_for_mvp, tos_notes, owner, team_notes, created_at) VALUES (12, N'CAN-04', N'Electric Mobility Canada', N'https://emc-mec.ca/', 2, 1, 5, N'Policy and industry resources', N'News, reports, policy submissions and events', 0, NULL, NULL, NULL, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.sources (source_id, source_code, organization, discovery_url, jurisdiction_id, rank, source_category_id, resource_area, content_to_collect, selected_for_mvp, tos_notes, owner, team_notes, created_at) VALUES (13, N'CAN-05', N'CSA Group', N'https://www.csagroup.org/', 2, 1, 13, N'EV charging, grid-interactive equipment and Canadian standards', N'Public standards metadata, research reports, codes, technical updates and relevant public guidance
', 0, N'Public metadata only for paywalled standards text.', NULL, NULL, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.sources (source_id, source_code, organization, discovery_url, jurisdiction_id, rank, source_category_id, resource_area, content_to_collect, selected_for_mvp, tos_notes, owner, team_notes, created_at) VALUES (14, N'CAN-06', N'Dunsky Energy + Climate Advisors', N'https://www.dunsky.com/', 2, 1, 1, N'Transportation electrification, demand flexibility and market studies', N'Public reports, market studies, modelling insights and policy analysis relevant to EVs and grid flexibility
', 0, NULL, NULL, NULL, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.sources (source_id, source_code, organization, discovery_url, jurisdiction_id, rank, source_category_id, resource_area, content_to_collect, selected_for_mvp, tos_notes, owner, team_notes, created_at) VALUES (15, N'CAN-07', N'Electricity Canada', N'https://electricity.ca/', 2, 1, 5, N'Electric-utility policy, innovation and transportation electrification', N'Public reports, policy submissions, utility-sector announcements and transportation-electrification resources
', 0, NULL, NULL, NULL, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.sources (source_id, source_code, organization, discovery_url, jurisdiction_id, rank, source_category_id, resource_area, content_to_collect, selected_for_mvp, tos_notes, owner, team_notes, created_at) VALUES (16, N'INT-01', N'International Energy Agency, HEV TCP', N'https://ieahev.org/tasks/53/', 3, 1, 9, N'Task 53: Interoperability of Bidirectional Charging', N'Task information, reports and updates', 0, NULL, NULL, NULL, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.sources (source_id, source_code, organization, discovery_url, jurisdiction_id, rank, source_category_id, resource_area, content_to_collect, selected_for_mvp, tos_notes, owner, team_notes, created_at) VALUES (17, N'STD-01', N'International Organization for Standardization', N'https://www.iso.org/standard/77845.html', 3, 1, 11, N'ISO 15118 series catalogue entries', N'Public standard metadata, scope, edition and status only', 1, N'Do NOT ingest paid normative text without licence.', NULL, N'Metadata-only for standards.', CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.sources (source_id, source_code, organization, discovery_url, jurisdiction_id, rank, source_category_id, resource_area, content_to_collect, selected_for_mvp, tos_notes, owner, team_notes, created_at) VALUES (18, N'STD-02', N'CharIN', N'https://www.charin.global/technology/iso15118/', 3, 1, 14, N'ISO 15118 and bidirectional-charging resources', N'Technical explainers, implementation guidance and news', 0, NULL, NULL, NULL, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.sources (source_id, source_code, organization, discovery_url, jurisdiction_id, rank, source_category_id, resource_area, content_to_collect, selected_for_mvp, tos_notes, owner, team_notes, created_at) VALUES (19, N'STD-03', N'Open Charge Alliance', N'https://openchargealliance.org/protocols/open-charge-point-protocol/', 3, 1, 12, N'OCPP specifications', N'Protocol summaries, permitted specifications and certification information', 0, N'Public summaries only unless licence permits more.', NULL, NULL, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.sources (source_id, source_code, organization, discovery_url, jurisdiction_id, rank, source_category_id, resource_area, content_to_collect, selected_for_mvp, tos_notes, owner, team_notes, created_at) VALUES (20, N'STD-05', N'OpenADR Alliance', N'https://www.openadr.org/', 3, 1, 12, N'Open automated demand-response standards and distributed-energy integration', N'Public protocol specifications, profiles, implementation guidance, certification updates and relevant case studies
', 0, NULL, NULL, NULL, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
GO
SET IDENTITY_INSERT dbo.sources OFF;
GO

SET IDENTITY_INSERT dbo.source_endpoints ON;
GO
INSERT INTO dbo.source_endpoints (endpoint_id, source_id, endpoint_name, url, ingestion_method, content_type, is_active) VALUES (1, 3, N'BC Hydro — discovery', N'https://www.bchydro.com/powersmart/electric-vehicles.html', N'crawl', N'html', 1);
INSERT INTO dbo.source_endpoints (endpoint_id, source_id, endpoint_name, url, ingestion_method, content_type, is_active) VALUES (2, 4, N'BC Utilities Commission — discovery', N'https://www.bcuc.com/OurWork/Proceedings.aspx', N'crawl', N'html', 1);
INSERT INTO dbo.source_endpoints (endpoint_id, source_id, endpoint_name, url, ingestion_method, content_type, is_active) VALUES (3, 5, N'CleanBC / Government of British Columbia — discovery', N'https://www2.gov.bc.ca/gov/content/industry/electricity-alternative-energy/transportation-energies/clean-transportation-policies-programs/clean-energy-vehicle-program', N'crawl', N'html', 1);
INSERT INTO dbo.source_endpoints (endpoint_id, source_id, endpoint_name, url, ingestion_method, content_type, is_active) VALUES (4, 6, N'Innovative Clean Energy (ICE) Fund — Government of British Columbia — discovery', N'https://www2.gov.bc.ca/gov/content/industry/electricity-alternative-energy/innovative-clean-energy-solutions/innovative-clean-energy-ice-fund', N'crawl', N'html', 1);
INSERT INTO dbo.source_endpoints (endpoint_id, source_id, endpoint_name, url, ingestion_method, content_type, is_active) VALUES (5, 7, N'NorthX Climate Tech — discovery', N'https://northx.ca/', N'crawl', N'html', 1);
INSERT INTO dbo.source_endpoints (endpoint_id, source_id, endpoint_name, url, ingestion_method, content_type, is_active) VALUES (6, 8, N'BC Bid — Government of British Columbia — discovery', N'https://www.bcbid.gov.bc.ca/', N'crawl', N'html', 1);
INSERT INTO dbo.source_endpoints (endpoint_id, source_id, endpoint_name, url, ingestion_method, content_type, is_active) VALUES (7, 9, N'Ministry of Energy and Climate Solutions — Government of British Columbia — discovery', N'https://www2.gov.bc.ca/gov/content/governments/organizational-structure/ministries-organizations/ministries/energy', N'crawl', N'html', 1);
INSERT INTO dbo.source_endpoints (endpoint_id, source_id, endpoint_name, url, ingestion_method, content_type, is_active) VALUES (8, 1, N'Vehicle-Grid Integration Council — discovery', N'https://www.vgicouncil.org/', N'crawl', N'html', 1);
INSERT INTO dbo.source_endpoints (endpoint_id, source_id, endpoint_name, url, ingestion_method, content_type, is_active) VALUES (9, 10, N'Pacific Gas and Electric Company (PG&E) — discovery', N'https://www.pge.com/en/clean-energy/electric-vehicles.html', N'crawl', N'html', 1);
INSERT INTO dbo.source_endpoints (endpoint_id, source_id, endpoint_name, url, ingestion_method, content_type, is_active) VALUES (10, 11, N'Natural Resources Canada — discovery', N'https://natural-resources.canada.ca/', N'crawl', N'html', 1);
INSERT INTO dbo.source_endpoints (endpoint_id, source_id, endpoint_name, url, ingestion_method, content_type, is_active) VALUES (11, 12, N'Electric Mobility Canada — discovery', N'https://emc-mec.ca/', N'crawl', N'html', 1);
INSERT INTO dbo.source_endpoints (endpoint_id, source_id, endpoint_name, url, ingestion_method, content_type, is_active) VALUES (12, 13, N'CSA Group — discovery', N'https://www.csagroup.org/', N'crawl', N'html', 1);
INSERT INTO dbo.source_endpoints (endpoint_id, source_id, endpoint_name, url, ingestion_method, content_type, is_active) VALUES (13, 14, N'Dunsky Energy + Climate Advisors — discovery', N'https://www.dunsky.com/', N'crawl', N'html', 1);
INSERT INTO dbo.source_endpoints (endpoint_id, source_id, endpoint_name, url, ingestion_method, content_type, is_active) VALUES (14, 15, N'Electricity Canada — discovery', N'https://electricity.ca/', N'crawl', N'html', 1);
INSERT INTO dbo.source_endpoints (endpoint_id, source_id, endpoint_name, url, ingestion_method, content_type, is_active) VALUES (15, 16, N'International Energy Agency, HEV TCP — discovery', N'https://ieahev.org/tasks/53/', N'crawl', N'html', 1);
INSERT INTO dbo.source_endpoints (endpoint_id, source_id, endpoint_name, url, ingestion_method, content_type, is_active) VALUES (16, 2, N'V2G News — discovery', N'https://v2gnews.com/', N'feed', N'html', 1);
INSERT INTO dbo.source_endpoints (endpoint_id, source_id, endpoint_name, url, ingestion_method, content_type, is_active) VALUES (17, 17, N'International Organization for Standardization — discovery', N'https://www.iso.org/standard/77845.html', N'crawl', N'html', 1);
INSERT INTO dbo.source_endpoints (endpoint_id, source_id, endpoint_name, url, ingestion_method, content_type, is_active) VALUES (18, 18, N'CharIN — discovery', N'https://www.charin.global/technology/iso15118/', N'crawl', N'html', 1);
INSERT INTO dbo.source_endpoints (endpoint_id, source_id, endpoint_name, url, ingestion_method, content_type, is_active) VALUES (19, 19, N'Open Charge Alliance — discovery', N'https://openchargealliance.org/protocols/open-charge-point-protocol/', N'crawl', N'html', 1);
INSERT INTO dbo.source_endpoints (endpoint_id, source_id, endpoint_name, url, ingestion_method, content_type, is_active) VALUES (20, 20, N'OpenADR Alliance — discovery', N'https://www.openadr.org/', N'crawl', N'html', 1);
INSERT INTO dbo.source_endpoints (endpoint_id, source_id, endpoint_name, url, ingestion_method, content_type, is_active) VALUES (21, 8, N'RFP: Fleet depot charging and energy management system (mock notice) — page', N'https://www.bcbid.gov.bc.ca/page.aspx/en/bpm/process_manage_extranet/21111', N'crawl', N'html', 1);
INSERT INTO dbo.source_endpoints (endpoint_id, source_id, endpoint_name, url, ingestion_method, content_type, is_active) VALUES (22, 1, N'Public filings and workshop materials on VGI markets — page', N'https://www.vgicouncil.org/resources/filings-library', N'crawl', N'html', 1);
INSERT INTO dbo.source_endpoints (endpoint_id, source_id, endpoint_name, url, ingestion_method, content_type, is_active) VALUES (23, 1, N'Advancing Vehicle-Grid Integration in California (September 2026 edition) — page', N'https://www.vgicouncil.org/resources/vgi-policy-brief-2026', N'crawl', N'html', 1);
INSERT INTO dbo.source_endpoints (endpoint_id, source_id, endpoint_name, url, ingestion_method, content_type, is_active) VALUES (24, 11, N'Zero Emission Vehicle Infrastructure Program (ZEVIP) overview — page', N'https://natural-resources.canada.ca/energy-efficiency/transportation-alternative-fuels/zero-emission-vehicle-infrastructure-program', N'crawl', N'html', 1);
INSERT INTO dbo.source_endpoints (endpoint_id, source_id, endpoint_name, url, ingestion_method, content_type, is_active) VALUES (25, 12, N'Policy note: grid integration and charging — page', N'https://emc-mec.ca/resources/grid-integration-policy-note-2026', N'crawl', N'html', 1);
INSERT INTO dbo.source_endpoints (endpoint_id, source_id, endpoint_name, url, ingestion_method, content_type, is_active) VALUES (26, 14, N'Demand flexibility and transportation electrification in Canada (mock excerpt) — manual PDF', N'https://www.dunsky.com/insights/flexibility-transportation-electrification-2026', N'manual_upload', N'pdf', 1);
INSERT INTO dbo.source_endpoints (endpoint_id, source_id, endpoint_name, url, ingestion_method, content_type, is_active) VALUES (27, 2, N'European depot operator publishes interim V2G results — article', N'https://v2gnews.com/2026/08/28/european-depot-v2g-results', N'feed', N'html', 1);
INSERT INTO dbo.source_endpoints (endpoint_id, source_id, endpoint_name, url, ingestion_method, content_type, is_active) VALUES (28, 2, N'Discovery brief: BC innovation funding surfaces for bidirectional demos — article', N'https://v2gnews.com/2026/09/08/bc-innovation-funding-bidirectional', N'feed', N'html', 1);
INSERT INTO dbo.source_endpoints (endpoint_id, source_id, endpoint_name, url, ingestion_method, content_type, is_active) VALUES (29, 2, N'Weekly Roundup: Bidirectional pilots expand in California and BC — article', N'https://v2gnews.com/2026/09/15/weekly-roundup-bidirectional-pilots', N'feed', N'html', 1);
GO
SET IDENTITY_INSERT dbo.source_endpoints OFF;
GO

-- source_suggested_tags
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (1, 1);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (1, 2);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (1, 3);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (1, 4);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (2, 2);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (2, 5);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (2, 6);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (2, 7);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (2, 8);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (2, 9);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (3, 8);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (3, 18);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (3, 25);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (3, 26);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (3, 27);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (4, 25);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (4, 27);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (4, 28);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (4, 29);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (5, 2);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (5, 12);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (5, 25);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (5, 30);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (6, 12);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (6, 25);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (6, 30);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (6, 31);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (6, 32);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (6, 33);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (7, 10);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (7, 12);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (7, 25);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (7, 34);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (7, 35);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (7, 36);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (8, 25);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (8, 37);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (8, 38);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (8, 39);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (8, 40);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (8, 41);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (8, 42);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (9, 25);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (9, 30);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (9, 43);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (9, 44);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (9, 45);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (9, 46);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (10, 4);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (10, 26);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (10, 27);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (10, 47);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (10, 48);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (11, 10);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (11, 11);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (11, 12);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (11, 13);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (12, 2);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (12, 10);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (12, 14);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (12, 15);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (13, 10);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (13, 16);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (13, 17);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (13, 18);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (13, 19);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (14, 10);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (14, 20);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (14, 21);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (14, 22);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (14, 23);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (15, 2);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (15, 10);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (15, 14);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (15, 22);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (15, 24);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (16, 21);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (16, 49);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (16, 50);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (16, 51);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (17, 17);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (17, 51);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (17, 52);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (17, 53);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (18, 17);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (18, 52);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (18, 54);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (18, 55);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (19, 17);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (19, 56);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (19, 57);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (19, 58);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (20, 17);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (20, 59);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (20, 60);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (20, 61);
INSERT INTO dbo.source_suggested_tags (source_id, tag_id) VALUES (20, 62);
GO

SET IDENTITY_INSERT dbo.documents ON;
GO
INSERT INTO dbo.documents (document_id, doc_code, source_id, endpoint_id, canonical_url, title, publisher, jurisdiction_id, document_type, blob_storage_path, language, is_time_sensitive, created_at, updated_at) VALUES (1, N'BC-01:ev-programs-overview', 3, 1, N'https://www.bchydro.com/powersmart/electric-vehicles.html', N'Electric vehicles: programs, rates and fleet guidance', N'BC Hydro', 1, N'article', NULL, N'en', 0, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)), CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.documents (document_id, doc_code, source_id, endpoint_id, canonical_url, title, publisher, jurisdiction_id, document_type, blob_storage_path, language, is_time_sensitive, created_at, updated_at) VALUES (2, N'BC-02:te-proceedings-snapshot', 4, 2, N'https://www.bcuc.com/OurWork/Proceedings.aspx', N'Proceedings snapshot: transportation electrification and EV-related tariffs', N'BC Utilities Commission', 1, N'policy', NULL, N'en', 1, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)), CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.documents (document_id, doc_code, source_id, endpoint_id, canonical_url, title, publisher, jurisdiction_id, document_type, blob_storage_path, language, is_time_sensitive, created_at, updated_at) VALUES (3, N'BC-03:go-electric-overview', 5, 3, N'https://www2.gov.bc.ca/gov/content/industry/electricity-alternative-energy/transportation-energies/clean-transportation-policies-programs/clean-energy-vehicle-program', N'CleanBC Go Electric programs overview', N'Government of British Columbia', 1, N'article', NULL, N'en', 0, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)), CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.documents (document_id, doc_code, source_id, endpoint_id, canonical_url, title, publisher, jurisdiction_id, document_type, blob_storage_path, language, is_time_sensitive, created_at, updated_at) VALUES (4, N'BC-04:ice-fund-open-call', 6, 4, N'https://www2.gov.bc.ca/gov/content/industry/electricity-alternative-energy/innovative-clean-energy-solutions/innovative-clean-energy-ice-fund', N'ICE Fund Open Call for Innovation and Partnerships (status snapshot)', N'Government of British Columbia', 1, N'article', NULL, N'en', 0, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)), CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.documents (document_id, doc_code, source_id, endpoint_id, canonical_url, title, publisher, jurisdiction_id, document_type, blob_storage_path, language, is_time_sensitive, created_at, updated_at) VALUES (5, N'BC-07:mock-depot-charging-rfp', 8, 21, N'https://www.bcbid.gov.bc.ca/page.aspx/en/bpm/process_manage_extranet/21111', N'RFP: Fleet depot charging and energy management system (mock notice)', N'BC Bid — Government of British Columbia', 1, N'article', NULL, N'en', 0, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)), CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.documents (document_id, doc_code, source_id, endpoint_id, canonical_url, title, publisher, jurisdiction_id, document_type, blob_storage_path, language, is_time_sensitive, created_at, updated_at) VALUES (6, N'CA-04:2026-07-public-filings-library', 1, 22, N'https://www.vgicouncil.org/resources/filings-library', N'Public filings and workshop materials on VGI markets', N'Vehicle-Grid Integration Council', 4, N'article', NULL, N'en', 0, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)), CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.documents (document_id, doc_code, source_id, endpoint_id, canonical_url, title, publisher, jurisdiction_id, document_type, blob_storage_path, language, is_time_sensitive, created_at, updated_at) VALUES (7, N'CA-04:vgic-vgi-policy-brief', 1, 23, N'https://www.vgicouncil.org/resources/vgi-policy-brief-2026', N'Advancing Vehicle-Grid Integration in California (September 2026 edition)', N'Vehicle-Grid Integration Council', 4, N'policy', NULL, N'en', 1, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)), CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.documents (document_id, doc_code, source_id, endpoint_id, canonical_url, title, publisher, jurisdiction_id, document_type, blob_storage_path, language, is_time_sensitive, created_at, updated_at) VALUES (8, N'CA-05:commercial-ev-fleet-overview', 10, 9, N'https://www.pge.com/en/clean-energy/electric-vehicles.html', N'Commercial EV charging and fleet programs overview', N'Pacific Gas and Electric Company', 4, N'article', NULL, N'en', 0, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)), CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.documents (document_id, doc_code, source_id, endpoint_id, canonical_url, title, publisher, jurisdiction_id, document_type, blob_storage_path, language, is_time_sensitive, created_at, updated_at) VALUES (9, N'CAN-01:zevip-overview', 11, 24, N'https://natural-resources.canada.ca/energy-efficiency/transportation-alternative-fuels/zero-emission-vehicle-infrastructure-program', N'Zero Emission Vehicle Infrastructure Program (ZEVIP) overview', N'Natural Resources Canada', 2, N'article', NULL, N'en', 0, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)), CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.documents (document_id, doc_code, source_id, endpoint_id, canonical_url, title, publisher, jurisdiction_id, document_type, blob_storage_path, language, is_time_sensitive, created_at, updated_at) VALUES (10, N'CAN-04:grid-integration-policy-note', 12, 25, N'https://emc-mec.ca/resources/grid-integration-policy-note-2026', N'Policy note: grid integration and charging', N'Electric Mobility Canada', 2, N'news', NULL, N'en', 0, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)), CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.documents (document_id, doc_code, source_id, endpoint_id, canonical_url, title, publisher, jurisdiction_id, document_type, blob_storage_path, language, is_time_sensitive, created_at, updated_at) VALUES (11, N'CAN-06:flexibility-electrification-excerpt', 14, 26, N'https://www.dunsky.com/insights/flexibility-transportation-electrification-2026', N'Demand flexibility and transportation electrification in Canada (mock excerpt)', N'Dunsky Energy + Climate Advisors', 2, N'article', N'mock://v2g-blobs/CAN-06-flexibility-electrification-excerpt.pdf', N'en', 0, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)), CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.documents (document_id, doc_code, source_id, endpoint_id, canonical_url, title, publisher, jurisdiction_id, document_type, blob_storage_path, language, is_time_sensitive, created_at, updated_at) VALUES (12, N'INT-01:task53-overview', 16, 15, N'https://ieahev.org/tasks/53/', N'Task 53: Interoperability of Bidirectional Charging — overview', N'IEA HEV TCP', 3, N'article', NULL, N'en', 0, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)), CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.documents (document_id, doc_code, source_id, endpoint_id, canonical_url, title, publisher, jurisdiction_id, document_type, blob_storage_path, language, is_time_sensitive, created_at, updated_at) VALUES (13, N'NEWS-04:2026-08-28-european-depot-results', 2, 27, N'https://v2gnews.com/2026/08/28/european-depot-v2g-results', N'European depot operator publishes interim V2G results', N'V2G News', 3, N'article', NULL, N'en', 0, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)), CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.documents (document_id, doc_code, source_id, endpoint_id, canonical_url, title, publisher, jurisdiction_id, document_type, blob_storage_path, language, is_time_sensitive, created_at, updated_at) VALUES (14, N'NEWS-04:2026-09-08-bc-funding-discovery', 2, 28, N'https://v2gnews.com/2026/09/08/bc-innovation-funding-bidirectional', N'Discovery brief: BC innovation funding surfaces for bidirectional demos', N'V2G News', 3, N'news', NULL, N'en', 0, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)), CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.documents (document_id, doc_code, source_id, endpoint_id, canonical_url, title, publisher, jurisdiction_id, document_type, blob_storage_path, language, is_time_sensitive, created_at, updated_at) VALUES (15, N'NEWS-04:2026-09-15-weekly-roundup', 2, 29, N'https://v2gnews.com/2026/09/15/weekly-roundup-bidirectional-pilots', N'Weekly Roundup: Bidirectional pilots expand in California and BC', N'V2G News', 3, N'news', NULL, N'en', 0, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)), CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.documents (document_id, doc_code, source_id, endpoint_id, canonical_url, title, publisher, jurisdiction_id, document_type, blob_storage_path, language, is_time_sensitive, created_at, updated_at) VALUES (16, N'STD-01:iso-15118-20-catalogue', 17, 17, N'https://www.iso.org/standard/77845.html', N'ISO 15118-20 catalogue metadata (public fields)', N'International Organization for Standardization', 3, N'policy', NULL, N'en', 1, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)), CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.documents (document_id, doc_code, source_id, endpoint_id, canonical_url, title, publisher, jurisdiction_id, document_type, blob_storage_path, language, is_time_sensitive, created_at, updated_at) VALUES (17, N'STD-02:iso15118-bidirectional-explainer', 18, 18, N'https://www.charin.global/technology/iso15118/', N'ISO 15118 and bidirectional charging explainer', N'CharIN', 3, N'policy', NULL, N'en', 1, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)), CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.documents (document_id, doc_code, source_id, endpoint_id, canonical_url, title, publisher, jurisdiction_id, document_type, blob_storage_path, language, is_time_sensitive, created_at, updated_at) VALUES (18, N'STD-03:ocpp-overview', 19, 19, N'https://openchargealliance.org/protocols/open-charge-point-protocol/', N'OCPP overview for smart and bidirectional charging backends', N'Open Charge Alliance', 3, N'policy', NULL, N'en', 1, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)), CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
GO
SET IDENTITY_INSERT dbo.documents OFF;
GO

-- document_versions
INSERT INTO dbo.document_versions (document_id, version, supersedes_version, published_at, retrieved_at, valid_from, valid_to, content_hash, etag, last_modified_http, raw_text, status, classification_confidence, notes, created_at) VALUES (1, 1, NULL, CAST(N'2026-06-01T12:00:00' AS DATETIME2(3)), CAST(N'2026-09-24T18:20:00' AS DATETIME2(3)), CAST(N'2026-06-01T12:00:00' AS DATETIME2(3)), NULL, N'9103e1c761c0a7fbd5230a0079255869858a4a79cede0faf01a959e7d5c72809', NULL, NULL, N'BC Hydro — Electric vehicles: programs, rates and fleet guidance (public summary)

BC Hydro publishes customer-facing guidance on EV charging, workplace and fleet programs, and selected rates relevant to electrified transportation. As of the September 2026 mock snapshot, public pages describe residential and commercial charging support, point customers to CleanBC / Go Electric incentives where applicable, and note that bidirectional (V2G) offerings remain limited to research and pilot contexts rather than a broadly available retail export tariff.

For fleet operators evaluating V2G, BC Hydro materials distinguish general EV charging programs from verified vehicle-to-grid activity. Always verify current rate schedules and pilot eligibility on the official BC Hydro site; this mock text is illustrative for Capstone schema and UI work only.', N'active', NULL, N'Mock aligned with EVAL-001 style questions.
Migrated student_category=utility-programs → tag + document_type.', CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.document_versions (document_id, version, supersedes_version, published_at, retrieved_at, valid_from, valid_to, content_hash, etag, last_modified_http, raw_text, status, classification_confidence, notes, created_at) VALUES (2, 1, NULL, CAST(N'2026-05-20T16:00:00' AS DATETIME2(3)), CAST(N'2026-09-24T18:25:00' AS DATETIME2(3)), CAST(N'2026-05-20T16:00:00' AS DATETIME2(3)), NULL, N'6b99d23fc72b318f0960ada130bff4a903e6cb0d29faef837776692fa40cc4b6', NULL, NULL, N'BCUC proceedings snapshot — transportation electrification and EV-related tariffs

The British Columbia Utilities Commission (BCUC) publishes proceeding records, orders, and decisions. This mock snapshot summarizes themes from recent EV and demand-side proceedings: cost recovery for charging infrastructure, treatment of flexible loads, and information requests related to future bidirectional services.

No single order in this mock corpus creates a province-wide V2G retail export tariff. Analysts comparing BC and California should cite specific BCUC orders alongside utility applications rather than inferring program equivalence across jurisdictions.', N'active', NULL, N'Mock.
Migrated student_category=regulator-proceedings → tag + document_type.', CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.document_versions (document_id, version, supersedes_version, published_at, retrieved_at, valid_from, valid_to, content_hash, etag, last_modified_http, raw_text, status, classification_confidence, notes, created_at) VALUES (3, 1, NULL, CAST(N'2026-04-22T08:00:00' AS DATETIME2(3)), CAST(N'2026-09-24T19:15:00' AS DATETIME2(3)), CAST(N'2026-04-22T08:00:00' AS DATETIME2(3)), NULL, N'49bfea3453e09c9dab6eb5e2254ab6bf90e9c1bbf1dd0544354fb046d92f4336', NULL, NULL, N'CleanBC Go Electric — clean transportation programs overview (mock)

British Columbia’s CleanBC / Go Electric materials describe provincial clean-transportation incentives and related programs. Public pages typically cover light-duty rebates (when open), specialty-use and commercial streams, and links to charging incentives administered with partners.

V2G is not generally presented as a consumer rebate category in this mock snapshot; bidirectional projects are more likely to appear under innovation funds (e.g. ICE Fund) or utility pilots. Confirm live program openness on official gov.bc.ca pages.', N'active', NULL, N'Mock.
Migrated student_category=provincial-incentive → tag + document_type.', CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.document_versions (document_id, version, supersedes_version, published_at, retrieved_at, valid_from, valid_to, content_hash, etag, last_modified_http, raw_text, status, classification_confidence, notes, created_at) VALUES (4, 1, NULL, CAST(N'2026-09-01T09:00:00' AS DATETIME2(3)), CAST(N'2026-09-24T18:35:00' AS DATETIME2(3)), CAST(N'2026-09-01T09:00:00' AS DATETIME2(3)), NULL, N'7336ec1efc4a3c7204bdfcf0764ae74174c46fca9ada48de19c5c6e08ef3eb84', NULL, NULL, N'Innovative Clean Energy (ICE) Fund — Open Call for Innovation and Partnerships (mock status page)

The Province of British Columbia’s ICE Fund supports pre-commercial clean-energy technology demonstration, including projects that may involve energy storage, grid flexibility, and advanced charging. This mock status page states that a general Open Call for Innovation and Partnerships accepts concept papers on a rolling basis through 31 March 2027, subject to available funding.

Eligibility themes (illustrative): BC-based companies or partnerships; technology readiness suitable for demonstration; clear pathway to commercialization. V2G / bidirectional charging projects may fit when framed as clean-energy demonstration with measurable grid or emissions outcomes. Always verify live status on the official gov.bc.ca ICE Fund page — this text is Capstone mock data only.', N'active', NULL, N'Mock open-call status for temporal ''currently open'' questions.
Migrated student_category=provincial-funding → tag + document_type.', CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.document_versions (document_id, version, supersedes_version, published_at, retrieved_at, valid_from, valid_to, content_hash, etag, last_modified_http, raw_text, status, classification_confidence, notes, created_at) VALUES (5, 1, NULL, CAST(N'2026-09-10T17:00:00' AS DATETIME2(3)), CAST(N'2026-09-24T18:40:00' AS DATETIME2(3)), CAST(N'2026-09-10T17:00:00' AS DATETIME2(3)), NULL, N'185c0773a5afaaed045063801e694b690add7484ce0af5d645065315d731ea7f', NULL, NULL, N'BC Bid opportunity notice (mock): Fleet depot charging and energy management system

Opportunity ID: MOCK-BCBID-2026-4412
Buyer: Sample public-sector fleet authority (British Columbia)
Closing date: 2026-10-30 14:00 Pacific

Summary: Request for Proposals for design-build of depot Level 2 / DCFC infrastructure with optional vehicle-to-grid readiness (ISO 15118 hardware capable, software activation optional). Proponents must address load management, OCPP connectivity, and cybersecurity.

This mock notice illustrates procurement-category documents. Award status is not yet posted. Confirm any live opportunity on https://www.bcbid.gov.bc.ca/ before treating deadlines as authoritative.', N'active', NULL, N'Mock RFP — URL is fictional path under BC Bid domain for schema testing.
Migrated student_category=procurement-rfp → tag + document_type.', CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.document_versions (document_id, version, supersedes_version, published_at, retrieved_at, valid_from, valid_to, content_hash, etag, last_modified_http, raw_text, status, classification_confidence, notes, created_at) VALUES (6, 1, NULL, CAST(N'2026-07-18T15:00:00' AS DATETIME2(3)), CAST(N'2026-09-24T18:15:00' AS DATETIME2(3)), CAST(N'2026-07-18T15:00:00' AS DATETIME2(3)), NULL, N'cd373f9337b7bd22859d7a126eadccd35cdd28b2752d7c6d0be14fbdcb3d2ced', NULL, NULL, N'VGIC resource note: Public filings and workshop materials on VGI markets

VGIC maintains a public library of policy filings, workshop decks, and market primers related to vehicle-grid integration. Recent additions (summer 2026) cover fleet V2G use cases, residential V2H vs V2G distinctions, and interconnection checklist templates for aggregators.

Readers should use these materials for context and discovery. Binding program rules remain in utility tariffs and regulator decisions. When citing VGIC content in funding applications, pair association summaries with the primary official source.', N'active', NULL, N'Mock.
Migrated student_category=resource-library → tag + document_type.', CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.document_versions (document_id, version, supersedes_version, published_at, retrieved_at, valid_from, valid_to, content_hash, etag, last_modified_http, raw_text, status, classification_confidence, notes, created_at) VALUES (7, 1, NULL, CAST(N'2026-04-10T17:00:00' AS DATETIME2(3)), CAST(N'2026-09-24T18:10:00' AS DATETIME2(3)), CAST(N'2026-04-10T17:00:00' AS DATETIME2(3)), CAST(N'2026-09-02T18:00:00' AS DATETIME2(3)), N'fb6e61dffac9ada57a67bc05364dd0f5f02c3e8377a96d46fe364279912ff7f0', N'W/"vgic-brief-apr2026"', N'Fri, 10 Apr 2026 17:00:00 GMT', N'VGIC Policy Brief: Advancing Vehicle-Grid Integration in California (April 2026 edition)

The Vehicle-Grid Integration Council (VGIC) summarizes near-term priorities for California VGI markets. As of April 2026, VGIC recommends: (1) clear export compensation pathways for bidirectional light-duty and fleet vehicles; (2) streamlined interconnection for depot V2G under existing Rule 21 processes where appropriate; and (3) data-sharing practices that let aggregators verify performance without exposing customer PII.

This April edition notes that several IOU pilots remain in measurement and verification phases. VGIC emphasizes that industry association materials are complementary to CPUC decisions and utility tariffs — those official documents control program eligibility and rates.', N'superseded', NULL, N'Mock v1 — superseded by September 2026 edition (temporal RAG example).
Migrated student_category=policy-brief → tag + document_type.', CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.document_versions (document_id, version, supersedes_version, published_at, retrieved_at, valid_from, valid_to, content_hash, etag, last_modified_http, raw_text, status, classification_confidence, notes, created_at) VALUES (7, 2, 1, CAST(N'2026-09-02T18:00:00' AS DATETIME2(3)), CAST(N'2026-09-24T18:12:00' AS DATETIME2(3)), CAST(N'2026-09-02T18:00:00' AS DATETIME2(3)), NULL, N'96980beafe1be74c501bc716c7fdac1c4a28e672015f1d6b7863b349021efb5c', N'W/"vgic-brief-sep2026"', N'Tue, 02 Sep 2026 18:00:00 GMT', N'VGIC Policy Brief: Advancing Vehicle-Grid Integration in California (September 2026 edition)

Updated September 2026. VGIC revises its April guidance to reflect new pilot completions and stakeholder workshops. Priority recommendations now include: (1) time-varying export credits aligned with local capacity needs; (2) depot interconnection playbooks for fleets above 500 kW aggregate export; and (3) OEM warranty clarification for bidirectional duty cycles.

Compared with the April 2026 edition, this update adds stronger language on telematics and cybersecurity baselines for aggregated V2G resources. VGIC continues to stress that CPUC decisions and published utility tariffs — not association briefs — determine enforceable rates and eligibility.', N'active', NULL, N'Mock v2 of same URL — demonstrates temporal versioning (keep prior snapshot).
Migrated student_category=policy-brief → tag + document_type.', CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.document_versions (document_id, version, supersedes_version, published_at, retrieved_at, valid_from, valid_to, content_hash, etag, last_modified_http, raw_text, status, classification_confidence, notes, created_at) VALUES (8, 1, NULL, CAST(N'2026-05-01T18:00:00' AS DATETIME2(3)), CAST(N'2026-09-24T18:45:00' AS DATETIME2(3)), CAST(N'2026-05-01T18:00:00' AS DATETIME2(3)), NULL, N'7f019199991599362785fd92d9f9b0af4de11ce431946ed564f8c2625cdf6df7', NULL, NULL, N'PG&E — Commercial EV charging and fleet programs (public overview mock)

Pacific Gas and Electric Company publishes commercial EV rate and fleet charging program information for California customers. Public materials describe commercial EV rates, make-ready support concepts, and fleet advisory resources. Bidirectional vehicle-grid services, where referenced, are typically framed through pilots, CPUC proceedings, or emerging tariff discussions rather than a single turnkey retail V2G product.

For Capstone comparison questions (BC vs California), PG&E pages provide a utility-side California contrast to BC Hydro program pages. Cite specific tariff names and effective dates from official documents when answering rate questions.', N'active', NULL, N'Mock.
Migrated student_category=utility-programs → tag + document_type.', CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.document_versions (document_id, version, supersedes_version, published_at, retrieved_at, valid_from, valid_to, content_hash, etag, last_modified_http, raw_text, status, classification_confidence, notes, created_at) VALUES (9, 1, NULL, CAST(N'2026-03-15T14:00:00' AS DATETIME2(3)), CAST(N'2026-09-24T18:30:00' AS DATETIME2(3)), CAST(N'2026-03-15T14:00:00' AS DATETIME2(3)), NULL, N'3f99f66e3961fbed021d56c0b225a5754b141eaf9fd523b96b3243b55abea277', NULL, NULL, N'Natural Resources Canada — Zero Emission Vehicle Infrastructure Program (ZEVIP) public overview

NRCan’s Zero Emission Vehicle Infrastructure Program supports deployment of EV charging and hydrogen refuelling infrastructure across Canada. Public program pages describe eligible applicants (e.g. provinces, municipalities, businesses, not-for-profits depending on stream), cost-share expectations, and application windows.

For V2G-specific work, ZEVIP is primarily an infrastructure funding vehicle; bidirectional capability may appear in project designs but program rules emphasize publicly accessible or workplace/fleet charging outcomes. Confirm open/closed status and deadlines on the official NRCan program URL before answering “currently open” questions. This Capstone mock uses a retrieved-at timestamp of 2026-09-24.', N'active', NULL, N'Mock — funding category example.
Migrated student_category=federal-funding → tag + document_type.', CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.document_versions (document_id, version, supersedes_version, published_at, retrieved_at, valid_from, valid_to, content_hash, etag, last_modified_http, raw_text, status, classification_confidence, notes, created_at) VALUES (10, 1, NULL, CAST(N'2026-06-12T15:00:00' AS DATETIME2(3)), CAST(N'2026-09-24T19:10:00' AS DATETIME2(3)), CAST(N'2026-06-12T15:00:00' AS DATETIME2(3)), NULL, N'6202cbaa66d36bc4f2be5acae4457760b82bb1d73ecc9a576bd340febc421831', NULL, NULL, N'Electric Mobility Canada — policy note on grid integration and charging (mock)

Electric Mobility Canada (EMC) publishes industry positions and event summaries related to Canada’s EV market. This mock policy note argues that scaling public and fleet charging must be paired with grid-flexibility options, including managed charging and, over time, bidirectional pilots where utility rules allow.

EMC materials are useful for Canadian market context. They do not replace NRCan program pages or provincial regulator decisions when answering funding or tariff status questions.', N'active', NULL, N'Mock — URL path fictional under emc-mec.ca for schema testing.
Migrated student_category=association-policy → tag + document_type.', CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.document_versions (document_id, version, supersedes_version, published_at, retrieved_at, valid_from, valid_to, content_hash, etag, last_modified_http, raw_text, status, classification_confidence, notes, created_at) VALUES (11, 1, NULL, CAST(N'2026-07-05T14:00:00' AS DATETIME2(3)), CAST(N'2026-09-24T19:20:00' AS DATETIME2(3)), CAST(N'2026-07-05T14:00:00' AS DATETIME2(3)), NULL, N'5d5ecdece91186d09e8562404c870ad0f934f8d11da92d26835eb5f9ad0c152e', NULL, NULL, N'Dunsky — excerpt-style mock: Demand flexibility and transportation electrification in Canada

Public consulting research from Dunsky-style market studies often quantifies unmanaged EV load growth versus managed charging and flexibility value. This mock excerpt states that evening peaking from unmanaged Level 2 home charging can create local distribution stress, while managed charging and vehicle-to-building strategies defer some upgrades.

The excerpt does not claim Canada-wide V2G wholesale market readiness. Use as research context for “what has changed” and flexibility narratives; pair with utility and regulator sources for jurisdiction-specific rules.', N'active', NULL, N'Mock PDF-extracted text; URL path fictional under dunsky.com.
Migrated student_category=market-study → tag + document_type.', CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.document_versions (document_id, version, supersedes_version, published_at, retrieved_at, valid_from, valid_to, content_hash, etag, last_modified_http, raw_text, status, classification_confidence, notes, created_at) VALUES (12, 1, NULL, CAST(N'2026-01-20T12:00:00' AS DATETIME2(3)), CAST(N'2026-09-24T19:05:00' AS DATETIME2(3)), CAST(N'2026-01-20T12:00:00' AS DATETIME2(3)), NULL, N'f2fe5595eb48cd6074c61fa31ca360df2849372b0d806a82c725b94fa7d6f1a4', NULL, NULL, N'IEA HEV TCP Task 53 — Interoperability of Bidirectional Charging (task page mock)

Task 53 under the IEA Hybrid and Electric Vehicle Technology Collaboration Programme focuses on interoperability issues for bidirectional charging across vehicles, chargers, and grid interfaces. Public task pages describe objectives, participating countries, and published reports when available.

Research takeaway for Capstone users: interoperability gaps (communications, metering, market rules) remain a primary barrier to scaled V2G even when hardware is bidirectional-capable. Cite Task 53 outputs as research context, not as jurisdiction-specific tariff authority.', N'active', NULL, N'Mock.
Migrated student_category=research-task → tag + document_type.', CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.document_versions (document_id, version, supersedes_version, published_at, retrieved_at, valid_from, valid_to, content_hash, etag, last_modified_http, raw_text, status, classification_confidence, notes, created_at) VALUES (13, 1, NULL, CAST(N'2026-08-28T12:30:00' AS DATETIME2(3)), CAST(N'2026-09-24T18:05:00' AS DATETIME2(3)), CAST(N'2026-08-28T12:30:00' AS DATETIME2(3)), NULL, N'9a7ac128176c68c38e1d4d1026beced871eeee757b9b58a7b10d43da9a8d018d', NULL, NULL, N'European depot operator publishes interim V2G results

A logistics operator in northern Europe released interim results from a 25-bus bidirectional charging depot. Over six months, buses provided approximately 1.2 GWh of grid-export energy during evening peaks while meeting next-day pull-out schedules. The operator credits OCPP 2.0.1 schedule messages and site energy management for avoiding range shortfalls.

The write-up highlights remaining barriers: wholesale market participation rules for mobile storage, warranty language from OEMs, and metering that separates site load from vehicle export. V2G News notes that similar depot designs are under discussion in Canadian fleet RFPs, but contractual details remain unpublished.', N'active', NULL, N'Mock.
Migrated student_category=pilot-results → tag + document_type.', CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.document_versions (document_id, version, supersedes_version, published_at, retrieved_at, valid_from, valid_to, content_hash, etag, last_modified_http, raw_text, status, classification_confidence, notes, created_at) VALUES (14, 1, NULL, CAST(N'2026-09-08T11:00:00' AS DATETIME2(3)), CAST(N'2026-09-24T19:25:00' AS DATETIME2(3)), CAST(N'2026-09-08T11:00:00' AS DATETIME2(3)), NULL, N'e8a53a9c87b7da5deea6027236defff25ed382698b61b49da4640d1076c4cdc8', NULL, NULL, N'V2G News — Discovery brief: BC innovation funding surfaces for bidirectional demos

Specialist coverage notes renewed attention on British Columbia clean-energy demonstration funding that could support bidirectional charging pilots. The article points readers to provincial ICE Fund pages and cautions that eligibility, cost-share, and closing dates must be confirmed on the official government site.

Secondary reporting is useful for weekly discovery digests. Capstone answers about whether funding is “currently open” must cite the official BC-04 (or related) page with a retrieved-at / as-of date.', N'active', NULL, N'Mock secondary discovery pointing at BC-04.
Migrated student_category=funding-discovery → tag + document_type.', CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.document_versions (document_id, version, supersedes_version, published_at, retrieved_at, valid_from, valid_to, content_hash, etag, last_modified_http, raw_text, status, classification_confidence, notes, created_at) VALUES (15, 1, NULL, CAST(N'2026-09-15T16:00:00' AS DATETIME2(3)), CAST(N'2026-09-24T18:00:00' AS DATETIME2(3)), CAST(N'2026-09-15T16:00:00' AS DATETIME2(3)), NULL, N'9047fab9d1bbc22ce581742b7603792033af928483561bed52b8bf6fe3fbb685', NULL, NULL, N'V2G News — Weekly Roundup: Bidirectional pilots expand in California and BC

Published 15 September 2026.

Several utilities and fleet operators announced progress on vehicle-to-grid (V2G) demonstrations this week. In California, a municipal fleet completed a 90-day bidirectional charging trial covering 40 light-duty EVs, reporting average evening discharge of 8–12 kWh per vehicle on peak days. Separately, a British Columbia research partnership disclosed plans to instrument depot chargers for V2X telemetry in early 2027.

Policy watch: industry associations continue to press for clearer interconnection and export-compensation rules. Specialist press coverage should be treated as discovery — confirm program status, tariffs, and funding deadlines on official utility or government pages before relying on any claim.

Key themes this week: depot V2G, ISO 15118 readiness, and provincial clean-energy demonstration funding.', N'active', NULL, N'Mock article inspired by Rank 0 NEWS-04. Secondary source — confirm on official pages.
Migrated student_category=news-digest → tag + document_type.', CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.document_versions (document_id, version, supersedes_version, published_at, retrieved_at, valid_from, valid_to, content_hash, etag, last_modified_http, raw_text, status, classification_confidence, notes, created_at) VALUES (16, 1, NULL, CAST(N'2022-04-01T00:00:00' AS DATETIME2(3)), CAST(N'2026-09-24T18:50:00' AS DATETIME2(3)), CAST(N'2022-04-01T00:00:00' AS DATETIME2(3)), NULL, N'67dee78aa118ba13e04bcd9253bf8895343741d16d0e62ebf3f5466745b06877', NULL, NULL, N'ISO catalogue metadata — ISO 15118-20 (mock public fields only)

Title: Road vehicles — Vehicle to grid communication interface — Part 20: Network and application protocol requirements
Status: Published (public catalogue status field)
Scope (public summary): Specifies requirements for network and application protocols supporting bidirectional power transfer and related use cases between EVs and charging infrastructure.

Governance note for Capstone ingest: store public catalogue metadata (title, scope blurb, edition, status, URL). Do not copy paid normative clauses from ISO standards into the corpus unless a licence explicitly permits the intended use.', N'active', NULL, N'Mock metadata-only document per governance rules.
Migrated student_category=standards-metadata → tag + document_type.', CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.document_versions (document_id, version, supersedes_version, published_at, retrieved_at, valid_from, valid_to, content_hash, etag, last_modified_http, raw_text, status, classification_confidence, notes, created_at) VALUES (17, 1, NULL, CAST(N'2026-02-10T10:00:00' AS DATETIME2(3)), CAST(N'2026-09-24T18:55:00' AS DATETIME2(3)), CAST(N'2026-02-10T10:00:00' AS DATETIME2(3)), NULL, N'ff2b2a2741c8ddbf488c46f69cfb1c6780827a9b0a66488a83850348cc2e38d3', NULL, NULL, N'CharIN — ISO 15118 and bidirectional charging explainer (public guidance mock)

CharIN publishes implementation-oriented explainers on ISO 15118, Plug & Charge, and bidirectional charging. Public guidance distinguishes use cases (V2G, V2H, V2L), discusses certificate ecosystems at a high level, and points implementers to conformance testing resources.

This mock page does not reproduce proprietary test specs. It is suitable for answering “what is ISO 15118 used for in V2G?” style questions when paired with ISO catalogue metadata (STD-01).', N'active', NULL, N'Mock.
Migrated student_category=standards-explainer → tag + document_type.', CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
INSERT INTO dbo.document_versions (document_id, version, supersedes_version, published_at, retrieved_at, valid_from, valid_to, content_hash, etag, last_modified_http, raw_text, status, classification_confidence, notes, created_at) VALUES (18, 1, NULL, CAST(N'2025-11-01T00:00:00' AS DATETIME2(3)), CAST(N'2026-09-24T19:00:00' AS DATETIME2(3)), CAST(N'2025-11-01T00:00:00' AS DATETIME2(3)), NULL, N'07d503e27b3575f638ae3bf6e546e0ddf318f6228fe2565b81fc1e3a12810f2c', NULL, NULL, N'Open Charge Alliance — OCPP overview for smart and bidirectional charging backends

The Open Charge Point Protocol (OCPP) defines messages between charging stations and a central system. Public OCA materials summarize OCPP 1.6 and 2.0.1 capabilities relevant to smart charging schedules, device management, and security profiles. Bidirectional and advanced energy-management features increasingly depend on coordinated use of OCPP with ISO 15118 on the vehicle interface.

Capstone ingest should prefer OCA’s publicly permitted summaries and certification information. Do not assume all specification PDFs are freely redistributable.', N'active', NULL, N'Mock.
Migrated student_category=protocol-overview → tag + document_type.', CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)));
GO

-- document_version_tags
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (1, 1, 18);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (1, 1, 25);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (1, 1, 26);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (1, 1, 48);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (1, 1, 63);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (1, 1, 84);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (2, 1, 18);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (2, 1, 25);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (2, 1, 27);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (2, 1, 29);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (2, 1, 64);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (2, 1, 85);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (3, 1, 2);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (3, 1, 12);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (3, 1, 25);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (3, 1, 65);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (3, 1, 66);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (3, 1, 86);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (4, 1, 6);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (4, 1, 12);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (4, 1, 25);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (4, 1, 31);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (4, 1, 33);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (4, 1, 87);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (5, 1, 25);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (5, 1, 37);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (5, 1, 39);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (5, 1, 52);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (5, 1, 67);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (5, 1, 88);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (6, 1, 1);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (6, 1, 4);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (6, 1, 68);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (6, 1, 69);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (6, 1, 89);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (7, 1, 1);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (7, 1, 2);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (7, 1, 4);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (7, 1, 70);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (7, 1, 71);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (7, 1, 90);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (7, 2, 1);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (7, 2, 2);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (7, 2, 4);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (7, 2, 67);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (7, 2, 72);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (7, 2, 90);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (8, 1, 4);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (8, 1, 18);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (8, 1, 27);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (8, 1, 47);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (8, 1, 48);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (8, 1, 84);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (9, 1, 10);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (9, 1, 12);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (9, 1, 41);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (9, 1, 73);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (9, 1, 74);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (9, 1, 91);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (10, 1, 2);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (10, 1, 10);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (10, 1, 23);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (10, 1, 41);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (10, 1, 75);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (10, 1, 92);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (11, 1, 10);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (11, 1, 21);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (11, 1, 23);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (11, 1, 76);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (11, 1, 93);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (12, 1, 21);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (12, 1, 51);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (12, 1, 77);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (12, 1, 78);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (12, 1, 94);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (13, 1, 6);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (13, 1, 56);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (13, 1, 67);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (13, 1, 79);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (13, 1, 80);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (13, 1, 95);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (14, 1, 6);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (14, 1, 9);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (14, 1, 12);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (14, 1, 25);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (14, 1, 31);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (14, 1, 96);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (15, 1, 4);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (15, 1, 6);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (15, 1, 8);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (15, 1, 9);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (15, 1, 81);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (15, 1, 97);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (16, 1, 17);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (16, 1, 52);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (16, 1, 78);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (16, 1, 82);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (16, 1, 98);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (17, 1, 6);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (17, 1, 52);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (17, 1, 54);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (17, 1, 55);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (17, 1, 99);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (18, 1, 17);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (18, 1, 56);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (18, 1, 58);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (18, 1, 83);
INSERT INTO dbo.document_version_tags (document_id, version, tag_id) VALUES (18, 1, 100);
GO

SET IDENTITY_INSERT dbo.document_change_events ON;
GO
INSERT INTO dbo.document_change_events (event_id, document_id, from_version, to_version, detected_at, change_kind, content_hash_before, content_hash_after, summary) VALUES (1, 1, NULL, 1, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)), N'created', NULL, N'9103e1c761c0a7fbd5230a0079255869858a4a79cede0faf01a959e7d5c72809', N'BC-01:ev-programs-overview v1 (created)');
INSERT INTO dbo.document_change_events (event_id, document_id, from_version, to_version, detected_at, change_kind, content_hash_before, content_hash_after, summary) VALUES (2, 2, NULL, 1, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)), N'created', NULL, N'6b99d23fc72b318f0960ada130bff4a903e6cb0d29faef837776692fa40cc4b6', N'BC-02:te-proceedings-snapshot v1 (created)');
INSERT INTO dbo.document_change_events (event_id, document_id, from_version, to_version, detected_at, change_kind, content_hash_before, content_hash_after, summary) VALUES (3, 3, NULL, 1, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)), N'created', NULL, N'49bfea3453e09c9dab6eb5e2254ab6bf90e9c1bbf1dd0544354fb046d92f4336', N'BC-03:go-electric-overview v1 (created)');
INSERT INTO dbo.document_change_events (event_id, document_id, from_version, to_version, detected_at, change_kind, content_hash_before, content_hash_after, summary) VALUES (4, 4, NULL, 1, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)), N'created', NULL, N'7336ec1efc4a3c7204bdfcf0764ae74174c46fca9ada48de19c5c6e08ef3eb84', N'BC-04:ice-fund-open-call v1 (created)');
INSERT INTO dbo.document_change_events (event_id, document_id, from_version, to_version, detected_at, change_kind, content_hash_before, content_hash_after, summary) VALUES (5, 5, NULL, 1, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)), N'created', NULL, N'185c0773a5afaaed045063801e694b690add7484ce0af5d645065315d731ea7f', N'BC-07:mock-depot-charging-rfp v1 (created)');
INSERT INTO dbo.document_change_events (event_id, document_id, from_version, to_version, detected_at, change_kind, content_hash_before, content_hash_after, summary) VALUES (6, 6, NULL, 1, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)), N'created', NULL, N'cd373f9337b7bd22859d7a126eadccd35cdd28b2752d7c6d0be14fbdcb3d2ced', N'CA-04:2026-07-public-filings-library v1 (created)');
INSERT INTO dbo.document_change_events (event_id, document_id, from_version, to_version, detected_at, change_kind, content_hash_before, content_hash_after, summary) VALUES (7, 7, NULL, 1, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)), N'created', NULL, N'fb6e61dffac9ada57a67bc05364dd0f5f02c3e8377a96d46fe364279912ff7f0', N'CA-04:vgic-vgi-policy-brief v1 (created)');
INSERT INTO dbo.document_change_events (event_id, document_id, from_version, to_version, detected_at, change_kind, content_hash_before, content_hash_after, summary) VALUES (8, 7, 1, 2, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)), N'updated', N'fb6e61dffac9ada57a67bc05364dd0f5f02c3e8377a96d46fe364279912ff7f0', N'96980beafe1be74c501bc716c7fdac1c4a28e672015f1d6b7863b349021efb5c', N'CA-04:vgic-vgi-policy-brief v2 (updated)');
INSERT INTO dbo.document_change_events (event_id, document_id, from_version, to_version, detected_at, change_kind, content_hash_before, content_hash_after, summary) VALUES (9, 8, NULL, 1, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)), N'created', NULL, N'7f019199991599362785fd92d9f9b0af4de11ce431946ed564f8c2625cdf6df7', N'CA-05:commercial-ev-fleet-overview v1 (created)');
INSERT INTO dbo.document_change_events (event_id, document_id, from_version, to_version, detected_at, change_kind, content_hash_before, content_hash_after, summary) VALUES (10, 9, NULL, 1, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)), N'created', NULL, N'3f99f66e3961fbed021d56c0b225a5754b141eaf9fd523b96b3243b55abea277', N'CAN-01:zevip-overview v1 (created)');
INSERT INTO dbo.document_change_events (event_id, document_id, from_version, to_version, detected_at, change_kind, content_hash_before, content_hash_after, summary) VALUES (11, 10, NULL, 1, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)), N'created', NULL, N'6202cbaa66d36bc4f2be5acae4457760b82bb1d73ecc9a576bd340febc421831', N'CAN-04:grid-integration-policy-note v1 (created)');
INSERT INTO dbo.document_change_events (event_id, document_id, from_version, to_version, detected_at, change_kind, content_hash_before, content_hash_after, summary) VALUES (12, 11, NULL, 1, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)), N'created', NULL, N'5d5ecdece91186d09e8562404c870ad0f934f8d11da92d26835eb5f9ad0c152e', N'CAN-06:flexibility-electrification-excerpt v1 (created)');
INSERT INTO dbo.document_change_events (event_id, document_id, from_version, to_version, detected_at, change_kind, content_hash_before, content_hash_after, summary) VALUES (13, 12, NULL, 1, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)), N'created', NULL, N'f2fe5595eb48cd6074c61fa31ca360df2849372b0d806a82c725b94fa7d6f1a4', N'INT-01:task53-overview v1 (created)');
INSERT INTO dbo.document_change_events (event_id, document_id, from_version, to_version, detected_at, change_kind, content_hash_before, content_hash_after, summary) VALUES (14, 13, NULL, 1, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)), N'created', NULL, N'9a7ac128176c68c38e1d4d1026beced871eeee757b9b58a7b10d43da9a8d018d', N'NEWS-04:2026-08-28-european-depot-results v1 (created)');
INSERT INTO dbo.document_change_events (event_id, document_id, from_version, to_version, detected_at, change_kind, content_hash_before, content_hash_after, summary) VALUES (15, 14, NULL, 1, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)), N'created', NULL, N'e8a53a9c87b7da5deea6027236defff25ed382698b61b49da4640d1076c4cdc8', N'NEWS-04:2026-09-08-bc-funding-discovery v1 (created)');
INSERT INTO dbo.document_change_events (event_id, document_id, from_version, to_version, detected_at, change_kind, content_hash_before, content_hash_after, summary) VALUES (16, 15, NULL, 1, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)), N'created', NULL, N'9047fab9d1bbc22ce581742b7603792033af928483561bed52b8bf6fe3fbb685', N'NEWS-04:2026-09-15-weekly-roundup v1 (created)');
INSERT INTO dbo.document_change_events (event_id, document_id, from_version, to_version, detected_at, change_kind, content_hash_before, content_hash_after, summary) VALUES (17, 16, NULL, 1, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)), N'created', NULL, N'67dee78aa118ba13e04bcd9253bf8895343741d16d0e62ebf3f5466745b06877', N'STD-01:iso-15118-20-catalogue v1 (created)');
INSERT INTO dbo.document_change_events (event_id, document_id, from_version, to_version, detected_at, change_kind, content_hash_before, content_hash_after, summary) VALUES (18, 17, NULL, 1, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)), N'created', NULL, N'ff2b2a2741c8ddbf488c46f69cfb1c6780827a9b0a66488a83850348cc2e38d3', N'STD-02:iso15118-bidirectional-explainer v1 (created)');
INSERT INTO dbo.document_change_events (event_id, document_id, from_version, to_version, detected_at, change_kind, content_hash_before, content_hash_after, summary) VALUES (19, 18, NULL, 1, CAST(N'2026-09-24T23:05:37' AS DATETIME2(3)), N'created', NULL, N'07d503e27b3575f638ae3bf6e546e0ddf318f6228fe2565b81fc1e3a12810f2c', N'STD-03:ocpp-overview v1 (created)');
GO
SET IDENTITY_INSERT dbo.document_change_events OFF;
GO

-- Reseed identity counters to MAX(id)
DECLARE @max_jurisdiction_id INT = (SELECT ISNULL(MAX(jurisdiction_id), 0) FROM dbo.jurisdictions);
DBCC CHECKIDENT (N'dbo.jurisdictions', RESEED, @max_jurisdiction_id);
DECLARE @max_source_category_id INT = (SELECT ISNULL(MAX(source_category_id), 0) FROM dbo.source_categories);
DBCC CHECKIDENT (N'dbo.source_categories', RESEED, @max_source_category_id);
DECLARE @max_tag_id INT = (SELECT ISNULL(MAX(tag_id), 0) FROM dbo.tags);
DBCC CHECKIDENT (N'dbo.tags', RESEED, @max_tag_id);
DECLARE @max_source_id INT = (SELECT ISNULL(MAX(source_id), 0) FROM dbo.sources);
DBCC CHECKIDENT (N'dbo.sources', RESEED, @max_source_id);
DECLARE @max_endpoint_id INT = (SELECT ISNULL(MAX(endpoint_id), 0) FROM dbo.source_endpoints);
DBCC CHECKIDENT (N'dbo.source_endpoints', RESEED, @max_endpoint_id);
DECLARE @max_document_id INT = (SELECT ISNULL(MAX(document_id), 0) FROM dbo.documents);
DBCC CHECKIDENT (N'dbo.documents', RESEED, @max_document_id);
DECLARE @max_event_id INT = (SELECT ISNULL(MAX(event_id), 0) FROM dbo.document_change_events);
DBCC CHECKIDENT (N'dbo.document_change_events', RESEED, @max_event_id);
DECLARE @max_chunk_id INT = (SELECT ISNULL(MAX(chunk_id), 0) FROM dbo.chunks);
DBCC CHECKIDENT (N'dbo.chunks', RESEED, @max_chunk_id);
GO

PRINT N'Schema v3 + mock data load complete.';
GO
