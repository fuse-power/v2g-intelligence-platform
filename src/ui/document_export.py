"""Build a ZIP of document files for Admin download-all on Documents.

Resolves ``blob_storage_path`` values to bytes from a local path when present,
or from Azure Blob Storage when configured. When blob bytes are unavailable,
falls back to a safe ``canonical_url`` file download (direct PDFs / file URLs).
Missing or unreadable files are skipped (soft-fail) so the page never surfaces
connection secrets.
"""

from __future__ import annotations

import io
import os
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Optional
from urllib.parse import unquote, urlparse

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
# Live Azure SQL paths use container ``manual-documents/<folder>/<file>``.
_DEFAULT_CONTAINER = "manual-documents"
_MOCK_PREFIXES = ("mock://", "file://")
_UNSAFE_NAME = re.compile(r"[^\w.\-]+", re.UNICODE)
_SAFE_FILE_EXTENSIONS = {
    ".pdf",
    ".doc",
    ".docx",
    ".ppt",
    ".pptx",
    ".xls",
    ".xlsx",
    ".txt",
    ".csv",
    ".zip",
}
_SAFE_CONTENT_TYPES = {
    "application/pdf",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.ms-powerpoint",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "application/vnd.ms-excel",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/zip",
    "application/octet-stream",
    "text/plain",
    "text/csv",
}
_MAX_URL_BYTES = 50 * 1024 * 1024  # 50 MiB soft cap per file
_URL_TIMEOUT_SEC = 30


@dataclass(frozen=True)
class DocumentZipResult:
    """Outcome of packing the current filtered document set."""

    zip_bytes: bytes
    included: int
    skipped: int
    file_name: str

    @property
    def ready(self) -> bool:
        return self.included > 0 and bool(self.zip_bytes)


def _safe_arcname(document_id: Any, title: Any, storage_path: str) -> str:
    """Stable ZIP member name: id + short title + original extension when known."""
    basename = Path(unquote(str(storage_path).split("?")[0])).name
    _, ext = os.path.splitext(basename)
    if not ext or len(ext) > 8:
        ext = ".bin"
    raw_title = str(title or "document").strip() or "document"
    slug = _UNSAFE_NAME.sub("_", raw_title).strip("._")[:60] or "document"
    try:
        doc_id = int(document_id)
    except (TypeError, ValueError):
        doc_id = 0
    return f"{doc_id}_{slug}{ext.lower()}"


def _candidate_local_paths(storage_path: str, project_root: Path) -> list[Path]:
    text = storage_path.strip()
    for prefix in _MOCK_PREFIXES:
        if text.lower().startswith(prefix):
            text = text[len(prefix) :]
            break
    text = text.lstrip("/")
    raw = Path(text)
    out: list[Path] = []
    seen: set[str] = set()

    def _add(p: Path) -> None:
        try:
            key = str(p)
        except Exception:
            return
        if key in seen:
            return
        seen.add(key)
        out.append(p.expanduser())

    if raw.is_absolute():
        _add(raw)
    else:
        _add(Path.cwd() / raw)
        _add(project_root / raw)
        _add(project_root / "data" / "pdfs" / raw.name)
        _add(project_root / "data" / "pdfs" / raw)
        if raw.name:
            _add(project_root / "data" / "pdfs" / raw.name)
    return out


def _read_local_file(storage_path: str, project_root: Path) -> Optional[bytes]:
    for candidate in _candidate_local_paths(storage_path, project_root):
        try:
            if candidate.is_file():
                return candidate.read_bytes()
        except OSError:
            continue
    return None


def _parse_blob_ref(storage_path: str) -> tuple[str, str]:
    """Return (container, blob_name) for Azure-style paths or URLs."""
    text = storage_path.strip()
    default_container = (
        os.getenv("AZURE_BLOB_CONTAINER_NAME", _DEFAULT_CONTAINER).strip()
        or _DEFAULT_CONTAINER
    )

    if text.startswith(("http://", "https://")):
        parsed = urlparse(text)
        parts = [p for p in parsed.path.split("/") if p]
        if len(parts) >= 2:
            return parts[0], "/".join(parts[1:])
        if parts:
            return default_container, parts[-1]
        return default_container, Path(parsed.path).name or "document.bin"

    normalized = text.replace("\\", "/").lstrip("/")
    if "/" in normalized:
        container, blob = normalized.split("/", 1)
        if container and blob:
            return container, blob
    return default_container, normalized


def _azure_connection_string() -> str:
    """Resolve Azure Blob connection string from known env names."""
    for key in (
        "AZURE_STORAGE_CONNECTION_STRING",
        "AZURE_STORAGE_CONN_STRING",
        "AZURE_BLOB_CONNECTION_STRING",
    ):
        value = os.getenv(key, "").strip()
        if value:
            return value
    return ""


def _download_azure_blob(storage_path: str) -> Optional[bytes]:
    """Fetch blob bytes when an Azure storage connection string is set.

    Returns None on any failure (soft-fail). Never includes secret values.
    """
    connection_string = _azure_connection_string()
    if not connection_string:
        return None
    try:
        from azure.storage.blob import BlobServiceClient
    except ImportError:
        return None

    container_name, blob_name = _parse_blob_ref(storage_path)
    if not blob_name:
        return None

    client: Any = None
    try:
        client = BlobServiceClient.from_connection_string(connection_string)
        blob = client.get_blob_client(container=container_name, blob=blob_name)
        return blob.download_blob().readall()
    except Exception:
        return None
    finally:
        if client is not None:
            try:
                client.close()
            except Exception:
                pass


def _url_has_safe_extension(url: str) -> bool:
    path = unquote(urlparse(url).path).lower()
    _, ext = os.path.splitext(path)
    return ext in _SAFE_FILE_EXTENSIONS


def _content_type_base(header: str) -> str:
    return (header or "").split(";", 1)[0].strip().lower()


def _is_safe_file_payload(url: str, content_type: str) -> bool:
    """Allow direct file URLs / file content-types; reject HTML pages."""
    ctype = _content_type_base(content_type)
    if ctype.startswith("text/html") or ctype in {
        "application/xhtml+xml",
        "text/xml",
        "application/xml",
    }:
        return False
    if _url_has_safe_extension(url):
        # File-like URL: accept empty/unknown type or known binary types.
        return (
            not ctype
            or ctype in _SAFE_CONTENT_TYPES
            or ctype.startswith("application/")
        )
    # No file extension: only accept explicit document MIME types.
    return ctype in (_SAFE_CONTENT_TYPES - {"application/octet-stream"})


def _download_canonical_url(url: Optional[str]) -> Optional[bytes]:
    """Fetch bytes from a public CanonicalUrl when it looks like a real file.

    Soft-fails on HTML pages, oversized bodies, timeouts, and network errors.
    """
    if url is None:
        return None
    text = str(url).strip()
    if not text or text.lower() in {"none", "null", "—", "-"}:
        return None
    if not text.startswith(("http://", "https://")):
        return None

    try:
        import requests
    except ImportError:
        return None

    try:
        response = requests.get(
            text,
            timeout=_URL_TIMEOUT_SEC,
            stream=True,
            allow_redirects=True,
            headers={"User-Agent": "V2G-Intelligence-Platform/document-export"},
        )
        if response.status_code >= 400:
            response.close()
            return None

        content_type = response.headers.get("Content-Type", "")
        final_url = str(getattr(response, "url", text) or text)
        if not (
            _is_safe_file_payload(text, content_type)
            or _is_safe_file_payload(final_url, content_type)
        ):
            response.close()
            return None

        chunks: list[bytes] = []
        total = 0
        for chunk in response.iter_content(chunk_size=64 * 1024):
            if not chunk:
                continue
            total += len(chunk)
            if total > _MAX_URL_BYTES:
                response.close()
                return None
            chunks.append(chunk)
        response.close()
        data = b"".join(chunks)
        if not data:
            return None
        # Reject HTML mistaken as a binary payload.
        head = data[:200].lstrip().lower()
        if head.startswith((b"<!doctype html", b"<html", b"<head")):
            return None
        return data
    except Exception:
        return None


def resolve_document_bytes(
    storage_path: Optional[str],
    *,
    project_root: Optional[Path] = None,
    canonical_url: Optional[str] = None,
) -> Optional[bytes]:
    """Load file bytes for a document storage path / safe URL, or None."""
    root = project_root or _PROJECT_ROOT

    if storage_path is not None:
        text = str(storage_path).strip()
        if text and text.lower() not in {"none", "null", "—", "-"}:
            local = _read_local_file(text, root)
            if local is not None:
                return local

            if not text.lower().startswith("mock://"):
                azure = _download_azure_blob(text)
                if azure is not None:
                    return azure

            # Blob path itself may be an https URL to the file.
            if text.startswith(("http://", "https://")):
                via_path = _download_canonical_url(text)
                if via_path is not None:
                    return via_path

    return _download_canonical_url(canonical_url)


def build_documents_zip(
    rows: Iterable[dict[str, Any]],
    *,
    project_root: Optional[Path] = None,
    file_name: Optional[str] = None,
) -> DocumentZipResult:
    """Pack available files for the given document rows into a ZIP.

    Rows without a readable Blob / local file / safe CanonicalUrl are skipped.
    The ZIP may be empty when every path is missing — callers should surface a
    clear soft-empty message.
    """
    root = project_root or _PROJECT_ROOT
    buffer = io.BytesIO()
    included = 0
    skipped = 0
    used_names: set[str] = set()

    with zipfile.ZipFile(buffer, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for row in rows:
            storage = row.get("blob_storage_path")
            canonical = row.get("canonical_url")
            data = resolve_document_bytes(
                None if storage is None else str(storage),
                project_root=root,
                canonical_url=None if canonical is None else str(canonical),
            )
            if data is None:
                skipped += 1
                continue
            name_source = str(
                storage or canonical or "document.bin"
            )
            arcname = _safe_arcname(
                row.get("document_id"),
                row.get("title") or row.get("doc_code"),
                name_source,
            )
            if arcname in used_names:
                stem, ext = os.path.splitext(arcname)
                n = 2
                while f"{stem}_{n}{ext}" in used_names:
                    n += 1
                arcname = f"{stem}_{n}{ext}"
            used_names.add(arcname)
            zf.writestr(arcname, data)
            included += 1

    zip_bytes = buffer.getvalue() if included else b""
    return DocumentZipResult(
        zip_bytes=zip_bytes,
        included=included,
        skipped=skipped,
        file_name=file_name or "v2g-documents.zip",
    )


def success_message(result: DocumentZipResult) -> str:
    """Supervisor-facing summary after a ZIP build (soft empty state; no failure dump)."""
    if result.included <= 0:
        if result.skipped:
            return (
                "No stored files are ready to download for this filter set yet."
            )
        return "No documents in the current filter set."
    base = f"ZIP ready with {result.included} file(s)."
    if result.skipped:
        return f"{base} Some matching documents do not have stored files yet."
    return base
