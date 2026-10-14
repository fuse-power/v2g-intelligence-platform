from dataclasses import dataclass


@dataclass
class Document:
    title: str
    url: str
    content: str
    source: str
    published_date: str | None = None
    jurisdiction: str | None = None


@dataclass
class DocumentVersion:
    doc_id: str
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