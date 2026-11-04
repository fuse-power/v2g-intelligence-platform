-- ADMIN-REVIEWED ROLLBACK ONLY. Export classifications before removing them.
-- This intentionally refuses rollback while any saved classification or category link remains.
SET XACT_ABORT ON;
BEGIN TRANSACTION;
IF EXISTS (SELECT 1 FROM dbo.DocumentVersions WHERE ClassificationJson IS NOT NULL)
 THROW 51000,'Export and explicitly remove saved classifications before schema rollback.',1;
IF EXISTS (SELECT 1 FROM dbo.SourceEndpoints WHERE DefaultCategoryCodes IS NOT NULL)
 THROW 51000,'Export and clear approved endpoint defaults before schema rollback.',1;
IF EXISTS (SELECT 1 FROM dbo.DocumentVersionTags l JOIN dbo.Tags t ON t.TagId=l.TagId WHERE t.LabelType='category')
 OR EXISTS (SELECT 1 FROM dbo.SourceSuggestedTags l JOIN dbo.Tags t ON t.TagId=l.TagId WHERE t.LabelType='category')
 THROW 51000,'Category labels are still referenced. Rollback refused.',1;
DELETE FROM dbo.Tags WHERE LabelType='category' AND Tag LIKE 'category:%';
ALTER TABLE dbo.DocumentVersions DROP CONSTRAINT CK_DocumentVersions_ClassificationJson;
ALTER TABLE dbo.DocumentVersions DROP COLUMN ClassificationJson;
ALTER TABLE dbo.SourceEndpoints DROP CONSTRAINT CK_Endpoint_DefaultCategoryCodes;
ALTER TABLE dbo.SourceEndpoints DROP COLUMN DefaultCategoryCodes;
ALTER TABLE dbo.Tags DROP CONSTRAINT CK_Tags_LabelType;
ALTER TABLE dbo.Tags DROP CONSTRAINT DF_Tags_LabelType;
ALTER TABLE dbo.Tags DROP COLUMN LabelType;
COMMIT;
-- New canonical topic labels remain ordinary topic labels. No document content is removed.
