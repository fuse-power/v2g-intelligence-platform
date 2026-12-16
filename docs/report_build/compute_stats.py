"""Read-only Azure SQL stats for the partner final report (Steps 1–3).

Writes CSVs under docs/report_build/stats/ and PDF figures under report/figures/.
Never prints or writes secrets. Does not INSERT/UPDATE/DELETE.

Usage (from repo root, with .venv and .env DATABASE_CONNECTION_STRING):

    .\\.venv\\Scripts\\python.exe docs/report_build/compute_stats.py
"""

from __future__ import annotations

import csv
import json
import os
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import pyodbc
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
STATS_DIR = Path(__file__).resolve().parent / "stats"
FIGURES_DIR = ROOT / "report" / "figures"
STARTER_XLSX_CANDIDATES = [
    ROOT / "V2G_Starter_Resource_List.xlsx",
    Path(
        r"C:\Users\User\AppData\Local\Cursor\AgentStores\cursor_agent_stores"
        r"\bc-3a4704b6-6834-4d68-b832-27f1da5676d3\files\artifacts\V2G_Starter_Resource_List.xlsx"
    ),
]


def connect() -> pyodbc.Connection:
    """Open Azure SQL using .env; rebuild the ODBC string for Driver 17/18 reliability."""
    load_dotenv(ROOT / ".env")
    cs = os.getenv("DATABASE_CONNECTION_STRING") or ""
    if not cs:
        raise RuntimeError(
            "DATABASE_CONNECTION_STRING is not set. Add it to .env (never commit secrets)."
        )
    parts: dict[str, str] = {}
    for piece in cs.split(";"):
        piece = piece.strip()
        if not piece or "=" not in piece:
            continue
        key, value = piece.split("=", 1)
        parts[key.strip().lower().replace(" ", "")] = value
    driver = parts.get("driver", "{ODBC Driver 18 for SQL Server}").strip("{}")
    uid = parts.get("uid") or parts.get("userid")
    pwd = parts.get("pwd") or parts.get("password")
    if not parts.get("server") or not parts.get("database") or not uid or not pwd:
        raise RuntimeError("DATABASE_CONNECTION_STRING is missing required attributes.")
    rebuilt = (
        f"DRIVER={{{driver}}};SERVER={parts['server']};DATABASE={parts['database']};"
        f"UID={uid};PWD={pwd};Encrypt=yes;TrustServerCertificate=no;"
        "Connection Timeout=60;"
    )
    return pyodbc.connect(rebuilt)


def write_csv(path: Path, headers: list[str], rows: list[list[object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(headers)
        for row in rows:
            writer.writerow(["" if v is None else v for v in row])


def fetch_table_counts(cur: pyodbc.Cursor) -> list[list[object]]:
    tables = [
        "Jurisdictions",
        "SourceCategories",
        "Tags",
        "Sources",
        "SourceEndpoints",
        "SourceSuggestedTags",
        "Documents",
        "DocumentVersions",
        "DocumentVersionTags",
        "DocumentChangeEvents",
        "Chunks",
        "Embeddings",
        "AskInteraction",
        "QuestionLog",
    ]
    rows: list[list[object]] = []
    for name in tables:
        cur.execute(f"SELECT COUNT(*) FROM dbo.[{name}]")
        rows.append([name, cur.fetchone()[0]])
    cur.execute("SELECT COUNT(*) FROM dbo.VDocumentCurrent")
    rows.append(["VDocumentCurrent", cur.fetchone()[0]])
    return rows


def fetch_sources(cur: pyodbc.Cursor) -> tuple[list[str], list[list[object]]]:
    cur.execute(
        """
        SELECT
            s.SourceId,
            s.SourceCode,
            s.Organization,
            s.DiscoveryUrl,
            s.Rank,
            s.SelectedForMvp,
            sc.Name AS CategoryName,
            j.JurisdictionCode,
            j.Name AS JurisdictionName,
            (SELECT COUNT(*) FROM dbo.SourceEndpoints e WHERE e.SourceId = s.SourceId) AS EndpointCount,
            (SELECT COUNT(*) FROM dbo.Documents d
               JOIN dbo.SourceEndpoints e ON e.EndpointId = d.EndpointId
              WHERE e.SourceId = s.SourceId) AS DocumentCount,
            (SELECT COUNT(*) FROM dbo.Chunks c
               JOIN dbo.Documents d ON d.DocumentId = c.DocumentId
               JOIN dbo.SourceEndpoints e ON e.EndpointId = d.EndpointId
              WHERE e.SourceId = s.SourceId) AS ChunkCount,
            (SELECT COUNT(*) FROM dbo.Embeddings emb
               JOIN dbo.Chunks c ON c.ChunkId = emb.ChunkId
               JOIN dbo.Documents d ON d.DocumentId = c.DocumentId
               JOIN dbo.SourceEndpoints e ON e.EndpointId = d.EndpointId
              WHERE e.SourceId = s.SourceId) AS EmbeddingCount
        FROM dbo.Sources s
        LEFT JOIN dbo.SourceCategories sc ON sc.SourceCategoryId = s.SourceCategoryId
        LEFT JOIN dbo.Jurisdictions j ON j.JurisdictionId = s.JurisdictionId
        ORDER BY s.SourceCode
        """
    )
    headers = [col[0] for col in cur.description]
    rows = [list(row) for row in cur.fetchall()]
    return headers, rows


def fetch_endpoints(cur: pyodbc.Cursor) -> tuple[list[str], list[list[object]]]:
    cur.execute(
        """
        SELECT
            s.SourceCode,
            s.Organization,
            e.EndpointId,
            e.EndpointName,
            e.Url,
            e.IngestionMethod,
            e.ContentType,
            e.IsActive,
            e.LastFetchedAt,
            e.LastFetchIsSuccessful,
            LEFT(CAST(e.LastFetchError AS NVARCHAR(400)), 200) AS LastFetchError
        FROM dbo.SourceEndpoints e
        JOIN dbo.Sources s ON s.SourceId = e.SourceId
        ORDER BY s.SourceCode, e.EndpointId
        """
    )
    headers = [col[0] for col in cur.description]
    rows = [list(row) for row in cur.fetchall()]
    return headers, rows


def fetch_endpoint_method_summary(cur: pyodbc.Cursor) -> list[list[object]]:
    cur.execute(
        """
        SELECT
            e.IngestionMethod,
            e.ContentType,
            SUM(CASE WHEN e.IsActive = 1 THEN 1 ELSE 0 END) AS ActiveCount,
            SUM(CASE WHEN e.IsActive = 0 THEN 1 ELSE 0 END) AS InactiveCount,
            COUNT(*) AS Total
        FROM dbo.SourceEndpoints e
        GROUP BY e.IngestionMethod, e.ContentType
        ORDER BY e.IngestionMethod, e.ContentType
        """
    )
    return [list(row) for row in cur.fetchall()]


def fetch_docs_by_jurisdiction(cur: pyodbc.Cursor) -> list[list[object]]:
    cur.execute(
        """
        SELECT
            COALESCE(j.JurisdictionCode, 'unknown') AS JurisdictionCode,
            COALESCE(j.Name, 'unknown') AS JurisdictionName,
            COUNT(DISTINCT d.DocumentId) AS DocumentCount,
            COUNT(DISTINCT c.ChunkId) AS ChunkCount
        FROM dbo.Documents d
        JOIN dbo.SourceEndpoints e ON e.EndpointId = d.EndpointId
        JOIN dbo.Sources s ON s.SourceId = e.SourceId
        LEFT JOIN dbo.Jurisdictions j ON j.JurisdictionId = s.JurisdictionId
        LEFT JOIN dbo.Chunks c ON c.DocumentId = d.DocumentId
        GROUP BY j.JurisdictionCode, j.Name
        ORDER BY DocumentCount DESC
        """
    )
    return [list(row) for row in cur.fetchall()]


def fetch_classification_summary(cur: pyodbc.Cursor) -> list[list[object]]:
    cur.execute(
        """
        SELECT
            COALESCE(t.LabelType, 'unset') AS LabelType,
            COUNT(*) AS TagCount
        FROM dbo.Tags t
        GROUP BY t.LabelType
        ORDER BY t.LabelType
        """
    )
    rows = [list(row) for row in cur.fetchall()]
    cur.execute(
        """
        SELECT
            SUM(CASE WHEN ClassificationJson IS NOT NULL THEN 1 ELSE 0 END) AS WithJson,
            SUM(CASE WHEN ClassificationJson IS NULL THEN 1 ELSE 0 END) AS WithoutJson,
            COUNT(*) AS TotalVersions
        FROM dbo.DocumentVersions
        """
    )
    with_json, without_json, total = cur.fetchone()
    rows.append(["DocumentVersions.ClassificationJson non-null", with_json])
    rows.append(["DocumentVersions.ClassificationJson null", without_json])
    rows.append(["DocumentVersions total", total])
    return rows


def fetch_docs_by_ingestion_method(cur: pyodbc.Cursor) -> list[list[object]]:
    cur.execute(
        """
        SELECT
            e.IngestionMethod,
            e.ContentType,
            COUNT(DISTINCT d.DocumentId) AS DocumentCount,
            COUNT(DISTINCT c.ChunkId) AS ChunkCount
        FROM dbo.Documents d
        JOIN dbo.SourceEndpoints e ON e.EndpointId = d.EndpointId
        LEFT JOIN dbo.Chunks c ON c.DocumentId = d.DocumentId
        GROUP BY e.IngestionMethod, e.ContentType
        ORDER BY e.IngestionMethod, e.ContentType
        """
    )
    return [list(row) for row in cur.fetchall()]


def fetch_docs_by_source_method(cur: pyodbc.Cursor) -> dict[str, dict[str, int]]:
    """SourceCode -> {method: doc_count} for hybrid status wording."""
    cur.execute(
        """
        SELECT
            s.SourceCode,
            e.IngestionMethod,
            COUNT(DISTINCT d.DocumentId) AS DocumentCount
        FROM dbo.Documents d
        JOIN dbo.SourceEndpoints e ON e.EndpointId = d.EndpointId
        JOIN dbo.Sources s ON s.SourceId = e.SourceId
        GROUP BY s.SourceCode, e.IngestionMethod
        """
    )
    out: dict[str, dict[str, int]] = {}
    for code, method, count in cur.fetchall():
        out.setdefault(str(code), {})[str(method)] = int(count)
    return out


def load_starter_sources() -> list[dict[str, object]]:
    try:
        import openpyxl
    except ImportError as exc:
        raise RuntimeError("openpyxl is required to read the starter spreadsheet") from exc

    path = next((p for p in STARTER_XLSX_CANDIDATES if p.exists()), None)
    if path is None:
        raise FileNotFoundError(
            "V2G_Starter_Resource_List.xlsx not found in repo root or Project store artifacts/"
        )
    workbook = openpyxl.load_workbook(path, data_only=True)
    sheet = workbook["Source List"]
    rows = list(sheet.iter_rows(values_only=True))
    header = rows[3]
    out: list[dict[str, object]] = []
    for raw in rows[4:]:
        if raw[1] is None and raw[2] is None:
            continue
        item = {str(header[i]): raw[i] for i in range(len(header))}
        out.append(item)
    return out


def classify_source_status(
    source_code: str | None,
    in_db: bool,
    doc_count: int,
    endpoint_methods: set[str],
    docs_by_method: dict[str, int] | None = None,
) -> tuple[str, str, str]:
    """Return (Status, Ingestion method, Reason) for reconciled_sources.csv."""
    methods = ", ".join(sorted(endpoint_methods)) if endpoint_methods else ""
    docs_by_method = docs_by_method or {}
    auto_docs = sum(
        count for method, count in docs_by_method.items() if method in {"feed", "crawl"}
    )
    manual_docs = sum(
        count
        for method, count in docs_by_method.items()
        if method in {"manual_upload", "manual-pdf"}
    )
    orphans = {"BC-01", "BC-02", "BC-07", "STD-01"}
    if not in_db:
        return (
            "Reviewed – not used",
            "n/a",
            "Present on Week-1 starter list; no dbo.Sources row in live v2g-knowledge",
        )
    if source_code in orphans and doc_count == 0:
        reasons = {
            "BC-01": "Endpoint deactivated / never crawled (live orphan probe 2026-12-03; reconfirmed 0 docs)",
            "BC-02": "Crawl endpoints inactive; manual_upload URLs returned HTTP 403",
            "BC-07": "Procurement portal; automation blocked (login/browser_check); policy manual-only",
            "STD-01": "Standards metadata-only / licence policy; catalogue crawl 403",
        }
        return (
            "Excluded",
            methods or "n/a",
            reasons.get(source_code or "", "Registered source with 0 documents"),
        )
    if doc_count == 0:
        return (
            "Reviewed – not used",
            methods or "n/a",
            "Source registered in DB but 0 documents",
        )
    if auto_docs > 0 and manual_docs > 0:
        return (
            "Used – automated ingestion",
            methods,
            (
                f"Hybrid: {auto_docs} docs via feed/crawl and {manual_docs} via "
                "manual_upload/manual-pdf endpoints"
            ),
        )
    if manual_docs > 0 and auto_docs == 0:
        return (
            "Used – manual download",
            methods,
            "Documents attached only to manual_upload / manual-pdf endpoints",
        )
    if ("feed" in docs_by_method) or ("feed" in endpoint_methods and auto_docs > 0):
        return (
            "Used – automated ingestion",
            methods,
            "Documents via feed and/or crawl endpoints in Azure SQL",
        )
    if ("crawl" in docs_by_method) or ("crawl" in endpoint_methods and auto_docs > 0):
        return (
            "Used – automated ingestion",
            methods,
            "Documents via crawl endpoint(s) in Azure SQL",
        )
    return (
        "Used – automated ingestion",
        methods or "unknown",
        "Documents present; see SourceEndpoints / docs_by_ingestion_method.csv",
    )


def build_reconciled_sources(
    starter: list[dict[str, object]],
    db_sources: list[list[object]],
    db_headers: list[str],
    endpoints: list[list[object]],
    ep_headers: list[str],
    docs_by_source_method: dict[str, dict[str, int]] | None = None,
) -> list[list[object]]:
    idx = {name: i for i, name in enumerate(db_headers)}
    ep_idx = {name: i for i, name in enumerate(ep_headers)}
    by_code: dict[str, list[object]] = {
        str(row[idx["SourceCode"]]): row for row in db_sources
    }
    methods_by_code: dict[str, set[str]] = {}
    for row in endpoints:
        code = str(row[ep_idx["SourceCode"]])
        method = row[ep_idx["IngestionMethod"]]
        methods_by_code.setdefault(code, set())
        if method:
            methods_by_code[code].add(str(method))
    docs_by_source_method = docs_by_source_method or {}

    reconciled: list[list[object]] = []
    seen_codes: set[str] = set()
    for item in starter:
        code = item.get("Source ID")
        code_s = "" if code is None else str(code)
        seen_codes.add(code_s)
        db_row = by_code.get(code_s)
        docs = int(db_row[idx["DocumentCount"]]) if db_row else 0
        chunks = int(db_row[idx["ChunkCount"]]) if db_row else 0
        status, method, reason = classify_source_status(
            code_s or None,
            db_row is not None,
            docs,
            methods_by_code.get(code_s, set()),
            docs_by_source_method.get(code_s, {}),
        )
        category = item.get("Category") or (db_row[idx["CategoryName"]] if db_row else "")
        reconciled.append(
            [
                item.get("Organization") or "",
                item.get("Section / discovery URL") or "",
                category or "",
                status,
                method,
                reason,
                docs,
                chunks,
                code_s,
                item.get("Rank"),
            ]
        )

    # DB-only sources not on starter list (should be rare)
    for code, row in by_code.items():
        if code in seen_codes:
            continue
        docs = int(row[idx["DocumentCount"]])
        chunks = int(row[idx["ChunkCount"]])
        status, method, reason = classify_source_status(
            code,
            True,
            docs,
            methods_by_code.get(code, set()),
            docs_by_source_method.get(code, {}),
        )
        reconciled.append(
            [
                row[idx["Organization"]],
                row[idx["DiscoveryUrl"]],
                row[idx["CategoryName"]],
                status,
                method,
                reason + " (DB source not on Week-1 starter sheet)",
                docs,
                chunks,
                code,
                row[idx["Rank"]],
            ]
        )
    return reconciled


def maybe_plot(
    table_counts: list[list[object]],
    sources: list[list[object]],
    source_headers: list[str],
    juris: list[list[object]],
    methods: list[list[object]],
    docs_by_method: list[list[object]] | None = None,
) -> list[str]:
    """Create PDF figures if matplotlib is available; return written paths."""
    written: list[str] = []
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib not installed; skipping figures")
        return written

    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    idx = {name: i for i, name in enumerate(source_headers)}

    # Figure 1: core table counts
    labels = [
        "Sources",
        "SourceEndpoints",
        "Documents",
        "DocumentVersions",
        "Chunks",
        "Embeddings",
    ]
    count_map = {row[0]: int(row[1]) for row in table_counts}
    values = [count_map[label] for label in labels]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    bars = ax.bar(labels, values, color="#1F4E79")
    ax.set_title("Live Azure SQL core table counts (v2g-knowledge)")
    ax.set_ylabel("Rows")
    ax.tick_params(axis="x", rotation=20)
    for bar, value in zip(bars, values):
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height(), str(value), ha="center", va="bottom", fontsize=8)
    fig.tight_layout()
    path = FIGURES_DIR / "table_counts.pdf"
    fig.savefig(path)
    plt.close(fig)
    written.append(str(path))

    # Figure 2: documents per source
    codes = [str(row[idx["SourceCode"]]) for row in sources]
    docs = [int(row[idx["DocumentCount"]]) for row in sources]
    order = sorted(range(len(codes)), key=lambda i: docs[i], reverse=True)
    codes = [codes[i] for i in order]
    docs = [docs[i] for i in order]
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.barh(codes[::-1], docs[::-1], color="#2E75B6")
    ax.set_xlabel("Documents")
    ax.set_title("Documents per SourceCode (live Azure)")
    fig.tight_layout()
    path = FIGURES_DIR / "docs_per_source.pdf"
    fig.savefig(path)
    plt.close(fig)
    written.append(str(path))

    # Figure 3: chunks per source (top contributors)
    chunks = [int(row[idx["ChunkCount"]]) for row in sources]
    pairs = sorted(zip([str(row[idx["SourceCode"]]) for row in sources], chunks), key=lambda p: p[1], reverse=True)
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.barh([p[0] for p in pairs][::-1], [p[1] for p in pairs][::-1], color="#5B9BD5")
    ax.set_xlabel("Chunks")
    ax.set_title("Chunks per SourceCode (live Azure)")
    fig.tight_layout()
    path = FIGURES_DIR / "chunks_per_source.pdf"
    fig.savefig(path)
    plt.close(fig)
    written.append(str(path))

    # Figure 4: documents by jurisdiction
    fig, ax = plt.subplots(figsize=(7, 4.5))
    j_labels = [str(row[0]) for row in juris]
    j_docs = [int(row[2]) for row in juris]
    ax.bar(j_labels, j_docs, color="#70AD47")
    ax.set_title("Documents by jurisdiction code")
    ax.set_ylabel("Documents")
    fig.tight_layout()
    path = FIGURES_DIR / "docs_by_jurisdiction.pdf"
    fig.savefig(path)
    plt.close(fig)
    written.append(str(path))

    # Figure 5: endpoint methods
    fig, ax = plt.subplots(figsize=(8, 4.5))
    method_labels = [f"{row[0]}/{row[1]}" for row in methods]
    totals = [int(row[4]) for row in methods]
    ax.bar(method_labels, totals, color="#ED7D31")
    ax.set_title("SourceEndpoints by IngestionMethod / ContentType")
    ax.tick_params(axis="x", rotation=25)
    ax.set_ylabel("Endpoints")
    fig.tight_layout()
    path = FIGURES_DIR / "endpoint_methods.pdf"
    fig.savefig(path)
    plt.close(fig)
    written.append(str(path))

    # Figure 6: documents by ingestion method (endpoint that owns the doc)
    if docs_by_method:
        fig, ax = plt.subplots(figsize=(8, 4.5))
        labels6 = [f"{row[0]}/{row[1]}" for row in docs_by_method]
        docs6 = [int(row[2]) for row in docs_by_method]
        ax.bar(labels6, docs6, color="#7030A0")
        ax.set_title("Documents by owning endpoint IngestionMethod")
        ax.tick_params(axis="x", rotation=20)
        ax.set_ylabel("Documents")
        fig.tight_layout()
        path = FIGURES_DIR / "docs_by_ingestion_method.pdf"
        fig.savefig(path)
        plt.close(fig)
        written.append(str(path))

    return written


def write_run_metadata(path: Path, payload: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")


def main() -> int:
    STATS_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    generated_at = datetime.now(timezone.utc).isoformat()

    conn = connect()
    cur = conn.cursor()
    cur.execute("SELECT DB_NAME(), @@SERVERNAME")
    db_name, server_name = cur.fetchone()

    table_counts = fetch_table_counts(cur)
    write_csv(STATS_DIR / "table_counts.csv", ["Table", "RowCount"], table_counts)

    source_headers, sources = fetch_sources(cur)
    write_csv(STATS_DIR / "sources.csv", source_headers, sources)

    ep_headers, endpoints = fetch_endpoints(cur)
    write_csv(STATS_DIR / "endpoints.csv", ep_headers, endpoints)

    methods = fetch_endpoint_method_summary(cur)
    write_csv(
        STATS_DIR / "endpoint_methods.csv",
        ["IngestionMethod", "ContentType", "ActiveCount", "InactiveCount", "Total"],
        methods,
    )

    juris = fetch_docs_by_jurisdiction(cur)
    write_csv(
        STATS_DIR / "docs_by_jurisdiction.csv",
        ["JurisdictionCode", "JurisdictionName", "DocumentCount", "ChunkCount"],
        juris,
    )

    classification = fetch_classification_summary(cur)
    write_csv(STATS_DIR / "classification_summary.csv", ["Metric", "Value"], classification)

    docs_by_method = fetch_docs_by_ingestion_method(cur)
    write_csv(
        STATS_DIR / "docs_by_ingestion_method.csv",
        ["IngestionMethod", "ContentType", "DocumentCount", "ChunkCount"],
        docs_by_method,
    )
    docs_by_source_method = fetch_docs_by_source_method(cur)

    starter = load_starter_sources()
    reconciled = build_reconciled_sources(
        starter,
        sources,
        source_headers,
        endpoints,
        ep_headers,
        docs_by_source_method,
    )
    reconciled_headers = [
        "Source name",
        "URL",
        "Category/type",
        "Status",
        "Ingestion method",
        "Reason",
        "Documents in DB",
        "Chunks in DB",
        "Source ID",
        "Rank",
    ]
    write_csv(STATS_DIR / "reconciled_sources.csv", reconciled_headers, reconciled)

    # Markdown summary of reconciliation
    status_counts = Counter(str(row[3]) for row in reconciled)
    summary_lines = [
        "# Reconciled sources summary",
        "",
        f"Generated (UTC): `{generated_at}`",
        f"Database: `{db_name}` on `{server_name}`",
        f"Starter list rows: **{len(starter)}** · Reconciled rows: **{len(reconciled)}**",
        "",
        "## Status counts",
        "",
        "| Status | Count |",
        "| --- | ---: |",
    ]
    for status, count in sorted(status_counts.items()):
        summary_lines.append(f"| {status} | {count} |")
    summary_lines.extend(
        [
            "",
            "## Live core counts",
            "",
            "| Table | Rows |",
            "| --- | ---: |",
        ]
    )
    for name, count in table_counts:
        summary_lines.append(f"| {name} | {count} |")
    summary_lines.append("")
    (STATS_DIR / "reconciled_sources_summary.md").write_text(
        "\n".join(summary_lines) + "\n", encoding="utf-8"
    )

    figures = maybe_plot(
        table_counts, sources, source_headers, juris, methods, docs_by_method
    )
    figure_rels = []
    for path_str in figures:
        path = Path(path_str)
        try:
            figure_rels.append(str(path.relative_to(ROOT)).replace("\\", "/"))
        except ValueError:
            figure_rels.append(path.name)
    write_run_metadata(
        STATS_DIR / "run_metadata.json",
        {
            "generated_at_utc": generated_at,
            "database": db_name,
            "server": server_name,
            "figures": figure_rels,
            "csv_dir": "docs/report_build/stats",
            "note": "Read-only queries only; secrets not recorded.",
        },
    )

    conn.close()
    print(f"Wrote CSVs under {STATS_DIR}")
    print(f"Wrote {len(figures)} figures under {FIGURES_DIR}")
    print("Status counts:", dict(status_counts))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
