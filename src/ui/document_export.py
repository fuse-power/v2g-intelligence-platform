"""Build a ZIP of document files for Admin download-all on Documents.

Resolves ``blob_storage_path`` values to bytes from a local path when present,
or from Azure Blob Storage when configured. Missing or unreadable files are
skipped (soft-fail) so the page never surfaces connection secrets.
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
_DEFAULT_CONTAINER = "pdfs"
_MOCK_PREFIXES = ("mock://", "file://")
_UNSAFE_NAME = re.compile(r"[^\w.\-]+", re.UNICODE)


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


def _download_azure_blob(storage_path: str) -> Optional[bytes]:
    """Fetch blob bytes when AZURE_STORAGE_CONNECTION_STRING is set.

    Returns None on any failure (soft-fail). Never includes secret values.
    """
    connection_string = os.getenv("AZURE_STORAGE_CONNECTION_STRING", "").strip()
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


def resolve_document_bytes(
    storage_path: Optional[str],
    *,
    project_root: Optional[Path] = None,
) -> Optional[bytes]:
    """Load file bytes for a document storage path, or None when unavailable."""
    if storage_path is None:
        return None
    text = str(storage_path).strip()
    if not text or text.lower() in {"none", "null", "—", "-"}:
        return None

    root = project_root or _PROJECT_ROOT

    local = _read_local_file(text, root)
    if local is not None:
        return local

    if text.lower().startswith("mock://"):
        return None

    return _download_azure_blob(text)


def build_documents_zip(
    rows: Iterable[dict[str, Any]],
    *,
    project_root: Optional[Path] = None,
    file_name: Optional[str] = None,
) -> DocumentZipResult:
    """Pack available files for the given document rows into a ZIP.

    Rows without a readable Blob / local file are skipped. The ZIP may be empty
    when every path is missing — callers should surface a clear message.
    """
    root = project_root or _PROJECT_ROOT
    buffer = io.BytesIO()
    included = 0
    skipped = 0
    used_names: set[str] = set()

    with zipfile.ZipFile(buffer, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for row in rows:
            storage = row.get("blob_storage_path")
            data = resolve_document_bytes(
                None if storage is None else str(storage),
                project_root=root,
            )
            if data is None:
                skipped += 1
                continue
            arcname = _safe_arcname(
                row.get("document_id"),
                row.get("title") or row.get("doc_code"),
                str(storage or "document.bin"),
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
    """Supervisor-facing summary after a successful ZIP build."""
    if result.included <= 0:
        if result.skipped:
            return (
                f"No files were available to download. "
                f"{result.skipped} document(s) had a missing or unreadable file."
            )
        return "No documents in the current filter set."
    base = f"ZIP ready with {result.included} file(s)."
    if result.skipped:
        return f"{base} Skipped {result.skipped} document(s) with missing files."
    return base
