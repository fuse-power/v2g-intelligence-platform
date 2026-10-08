from dataclasses import dataclass


@dataclass
class Document:
    title: str
    url: str
    content: str
    source: str
    published_date: str | None = None
    jurisdiction: str | None = None