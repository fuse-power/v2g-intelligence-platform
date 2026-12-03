-- Execute in a transaction. Existing tags remain topic labels.
SET XACT_ABORT ON;
IF COL_LENGTH('dbo.Tags','LabelType') IS NULL
 ALTER TABLE dbo.Tags ADD LabelType nvarchar(16) NOT NULL CONSTRAINT DF_Tags_LabelType DEFAULT N'topic' WITH VALUES;
IF COL_LENGTH('dbo.SourceEndpoints','DefaultCategoryCodes') IS NULL
 ALTER TABLE dbo.SourceEndpoints ADD DefaultCategoryCodes nvarchar(max) NULL;
IF COL_LENGTH('dbo.DocumentVersions','ClassificationJson') IS NULL
 ALTER TABLE dbo.DocumentVersions ADD ClassificationJson nvarchar(max) NULL;
GO
IF NOT EXISTS (SELECT 1 FROM sys.check_constraints WHERE name='CK_Tags_LabelType')
 ALTER TABLE dbo.Tags ADD CONSTRAINT CK_Tags_LabelType CHECK (LabelType IN (N'topic',N'category'));
IF NOT EXISTS (SELECT 1 FROM sys.check_constraints WHERE name='CK_Endpoint_DefaultCategoryCodes')
 ALTER TABLE dbo.SourceEndpoints ADD CONSTRAINT CK_Endpoint_DefaultCategoryCodes CHECK (DefaultCategoryCodes IS NULL OR ISJSON(DefaultCategoryCodes, ARRAY)=1);
IF NOT EXISTS (SELECT 1 FROM sys.check_constraints WHERE name='CK_DocumentVersions_ClassificationJson')
 ALTER TABLE dbo.DocumentVersions ADD CONSTRAINT CK_DocumentVersions_ClassificationJson CHECK (ClassificationJson IS NULL OR ISJSON(ClassificationJson)=1);
