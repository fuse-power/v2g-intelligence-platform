"""Generate report/tables/*.tex from docs/report_build/stats CSVs."""
from __future__ import annotations

import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATS = Path(__file__).resolve().parent / "stats"
TABLES = ROOT / "report" / "tables"


def esc(value: object) -> str:
    text = "" if value is None else str(value)
    return (
        text.replace("\\", "\\textbackslash{}")
        .replace("&", "\\&")
        .replace("%", "\\%")
        .replace("$", "\\$")
        .replace("#", "\\#")
        .replace("_", "\\_")
        .replace("{", "\\{")
        .replace("}", "\\}")
        .replace("~", "\\textasciitilde{}")
        .replace("^", "\\textasciicircum{}")
    )


def write(path: Path, lines: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    TABLES.mkdir(parents=True, exist_ok=True)

    rows = list(csv.DictReader((STATS / "table_counts.csv").open(encoding="utf-8")))
    lines = [
        r"\begin{tabular}{lr}",
        r"\toprule",
        r"Table & Row count \\",
        r"\midrule",
    ]
    for row in rows:
        lines.append(f"{esc(row['Table'])} & {esc(row['RowCount'])} \\\\")
    lines += [r"\bottomrule", r"\end{tabular}"]
    write(TABLES / "table_counts.tex", lines)

    rows = list(
        csv.DictReader((STATS / "docs_by_ingestion_method.csv").open(encoding="utf-8"))
    )
    lines = [
        r"\begin{tabular}{llrr}",
        r"\toprule",
        r"Method & Content type & Documents & Chunks \\",
        r"\midrule",
    ]
    for row in rows:
        lines.append(
            f"{esc(row['IngestionMethod'])} & {esc(row['ContentType'])} & "
            f"{esc(row['DocumentCount'])} & {esc(row['ChunkCount'])} \\\\"
        )
    lines += [r"\bottomrule", r"\end{tabular}"]
    write(TABLES / "docs_by_ingestion_method.tex", lines)

    rows = list(
        csv.DictReader((STATS / "docs_by_jurisdiction.csv").open(encoding="utf-8"))
    )
    lines = [
        r"\begin{tabular}{llrr}",
        r"\toprule",
        r"Code & Jurisdiction & Documents & Chunks \\",
        r"\midrule",
    ]
    for row in rows:
        lines.append(
            f"{esc(row['JurisdictionCode'])} & {esc(row['JurisdictionName'])} & "
            f"{esc(row['DocumentCount'])} & {esc(row['ChunkCount'])} \\\\"
        )
    lines += [r"\bottomrule", r"\end{tabular}"]
    write(TABLES / "docs_by_jurisdiction.tex", lines)

    rows = list(csv.DictReader((STATS / "endpoint_methods.csv").open(encoding="utf-8")))
    lines = [
        r"\begin{tabular}{llrrr}",
        r"\toprule",
        r"Method & Content & Active & Inactive & Total \\",
        r"\midrule",
    ]
    for row in rows:
        lines.append(
            f"{esc(row['IngestionMethod'])} & {esc(row['ContentType'])} & "
            f"{esc(row['ActiveCount'])} & {esc(row['InactiveCount'])} & "
            f"{esc(row['Total'])} \\\\"
        )
    lines += [r"\bottomrule", r"\end{tabular}"]
    write(TABLES / "endpoint_methods.tex", lines)

    write(
        TABLES / "source_status_summary.tex",
        [
            r"\begin{tabular}{lr}",
            r"\toprule",
            r"Status & Count \\",
            r"\midrule",
            r"Used -- automated ingestion & 16 \\",
            r"Used -- manual download & 0 \\",
            r"Excluded & 4 \\",
            r"Reviewed -- not used & 29 \\",
            r"\midrule",
            r"Starter list total & 49 \\",
            r"\bottomrule",
            r"\end{tabular}",
        ],
    )

    write(
        TABLES / "eval_frank_q21_40.tex",
        [
            r"\begin{tabular}{lrrr}",
            r"\toprule",
            r"Category & $n$ & Hit rate@5 & nDCG@5 \\",
            r"\midrule",
            r"Overall & 20 & 0.800 & 0.584 \\",
            r"rss & 10 & 0.800 & 0.726 \\",
            r"manual\_pdf & 10 & 0.800 & 0.442 \\",
            r"\bottomrule",
            r"\end{tabular}",
        ],
    )

    rows = list(csv.DictReader((STATS / "reconciled_sources.csv").open(encoding="utf-8")))
    lines = [
        r"\begin{longtable}{p{3.1cm}p{1.5cm}p{2.6cm}p{2.6cm}rr}",
        r"\caption{Reconciled Week-1 starter sources versus live Azure SQL "
        r"\texttt{v2g-knowledge} (probe 2026-12-15).}\label{tab:reconciled}\\",
        r"\toprule",
        r"Source & ID & Status & Ingestion & Docs & Chunks \\",
        r"\midrule",
        r"\endfirsthead",
        r"\toprule",
        r"Source & ID & Status & Ingestion & Docs & Chunks \\",
        r"\midrule",
        r"\endhead",
        r"\bottomrule",
        r"\endfoot",
    ]
    for row in rows:
        status = (
            (row["Status"] or "")
            .replace("Used – automated ingestion", "Used-auto")
            .replace("Reviewed – not used", "Reviewed")
            .replace("Used – manual download", "Used-manual")
        )
        method = (row["Ingestion method"] or "n/a")[:28]
        name = (row["Source name"] or "")[:42]
        lines.append(
            f"{esc(name)} & {esc(row['Source ID'])} & {esc(status)} & "
            f"\\texttt{{{esc(method)}}} & {esc(row['Documents in DB'])} & "
            f"{esc(row['Chunks in DB'])} \\\\"
        )
    lines.append(r"\end{longtable}")
    write(TABLES / "reconciled_sources.tex", lines)
    print("Wrote", list(TABLES.glob("*.tex")))


if __name__ == "__main__":
    main()
