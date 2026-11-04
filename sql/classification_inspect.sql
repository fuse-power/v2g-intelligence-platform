-- Read-only demonstration in v2g-knowledge.
SELECT DB_NAME() AS DatabaseName;
SELECT LabelType,COUNT(*) AS LabelCount FROM dbo.Tags GROUP BY LabelType;
SELECT d.DocumentId,v.Version,d.Title,t.LabelType,t.Tag
FROM dbo.Documents d
JOIN dbo.DocumentVersions v ON v.DocumentId=d.DocumentId
LEFT JOIN dbo.DocumentVersionTags l ON l.DocumentId=v.DocumentId AND l.Version=v.Version
LEFT JOIN dbo.Tags t ON t.TagId=l.TagId
WHERE v.ClassificationJson IS NOT NULL
ORDER BY d.DocumentId,v.Version,t.LabelType,t.Tag;
SELECT DocumentId,Version,
 JSON_VALUE(ClassificationJson,'$.model') AS Model,
 JSON_VALUE(ClassificationJson,'$.prompt_version') AS PromptVersion,
 JSON_QUERY(ClassificationJson,'$.result') AS Classification
FROM dbo.DocumentVersions WHERE ClassificationJson IS NOT NULL;
