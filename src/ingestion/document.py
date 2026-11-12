from dataclasses import dataclass


@dataclass
class Document:
    title: str
    url: str
    content: str
    publisher: str
    published_date: str | None = None
    effective_date: str | None = None
    document_type: str = "news"


@dataclass
class DocumentVersion:
    document_id: int
    version: int
    supersedes_version: int | None
    published_at: str
    retrieved_at: str
    valid_from: str
    content_hash: str
    raw_text: str
    created_at: str
    etag: str | None = None
    last_modified_http: str | None = None
    status: str = "active"
    classification_confidence: float | None = None
    notes: str | None = None