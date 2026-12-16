"""Regenerate B&W matplotlib PDFs for the Capstone report corpus figures."""
from __future__ import annotations

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
STATS = ROOT / "docs" / "report_build" / "stats"
FIGDIR = ROOT / "report" / "figures"
FIGDIR.mkdir(parents=True, exist_ok=True)

plt.rcParams.update(
    {
        "font.family": "serif",
        "font.size": 9,
        "axes.edgecolor": "black",
        "axes.labelcolor": "black",
        "xtick.color": "black",
        "ytick.color": "black",
        "text.color": "black",
        "axes.facecolor": "white",
        "figure.facecolor": "white",
        "axes.grid": False,
    }
)


def save(fig: plt.Figure, name: str) -> None:
    path = FIGDIR / name
    fig.savefig(path, format="pdf", bbox_inches="tight", facecolor="white", edgecolor="black")
    plt.close(fig)
    print(f"wrote {path} ({path.stat().st_size} bytes)")


def main() -> None:
    # Core table counts
    rows = list(csv.DictReader((STATS / "table_counts.csv").open(encoding="utf-8")))
    labels = [r["Table"] for r in rows]
    vals = [int(r["RowCount"]) for r in rows]
    fig, ax = plt.subplots(figsize=(5.2, 4.2))
    y = np.arange(len(labels))
    ax.barh(y, vals, color="0.35", edgecolor="black", linewidth=0.6)
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=8)
    ax.invert_yaxis()
    ax.set_xlabel("Row count")
    ax.set_title("Core table counts")
    for i, v in enumerate(vals):
        ax.text(v + max(vals) * 0.01, i, str(v), va="center", fontsize=7)
    ax.set_xlim(0, max(vals) * 1.18)
    fig.tight_layout()
    save(fig, "table_counts.pdf")

    # Jurisdiction
    jrows = list(csv.DictReader((STATS / "docs_by_jurisdiction.csv").open(encoding="utf-8")))
    jlab = [r["JurisdictionCode"] for r in jrows]
    docs = [int(r["DocumentCount"]) for r in jrows]
    chunks = [int(r["ChunkCount"]) for r in jrows]
    x = np.arange(len(jlab))
    w = 0.38
    fig, ax = plt.subplots(figsize=(4.8, 3.2))
    ax.bar(x - w / 2, docs, w, label="Documents", color="0.25", edgecolor="black", linewidth=0.6)
    ax.bar(
        x + w / 2,
        chunks,
        w,
        label="Chunks",
        color="0.75",
        edgecolor="black",
        linewidth=0.6,
        hatch="///",
    )
    ax.set_xticks(x)
    ax.set_xticklabels(jlab)
    ax.set_ylabel("Count")
    ax.set_title("Documents and chunks by jurisdiction")
    ax.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    save(fig, "docs_by_jurisdiction.pdf")

    # Ingestion method
    irows = list(csv.DictReader((STATS / "docs_by_ingestion_method.csv").open(encoding="utf-8")))
    ilab = [f"{r['IngestionMethod']}\n{r['ContentType']}" for r in irows]
    idocs = [int(r["DocumentCount"]) for r in irows]
    ichunks = [int(r["ChunkCount"]) for r in irows]
    x = np.arange(len(ilab))
    fig, ax = plt.subplots(figsize=(5.0, 3.3))
    ax.bar(x - w / 2, idocs, w, label="Documents", color="0.25", edgecolor="black", linewidth=0.6)
    ax.bar(
        x + w / 2,
        ichunks,
        w,
        label="Chunks",
        color="0.75",
        edgecolor="black",
        linewidth=0.6,
        hatch="///",
    )
    ax.set_xticks(x)
    ax.set_xticklabels(ilab, fontsize=7)
    ax.set_ylabel("Count")
    ax.set_title("Documents and chunks by ingestion method")
    ax.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    save(fig, "docs_by_ingestion_method.pdf")

    # Endpoints
    erows = list(csv.DictReader((STATS / "endpoint_methods.csv").open(encoding="utf-8")))
    elab = [f"{r['IngestionMethod']}/{r['ContentType']}" for r in erows]
    act = [int(r["ActiveCount"]) for r in erows]
    ina = [int(r["InactiveCount"]) for r in erows]
    x = np.arange(len(elab))
    fig, ax = plt.subplots(figsize=(5.2, 3.2))
    ax.bar(x, act, color="0.3", edgecolor="black", linewidth=0.6, label="Active")
    ax.bar(
        x,
        ina,
        bottom=act,
        color="0.8",
        edgecolor="black",
        linewidth=0.6,
        hatch="...",
        label="Inactive",
    )
    ax.set_xticks(x)
    ax.set_xticklabels(elab, rotation=25, ha="right", fontsize=7)
    ax.set_ylabel("Endpoints")
    ax.set_title("SourceEndpoints by method and content type")
    ax.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    save(fig, "endpoint_methods.pdf")

    # Per-source docs / chunks
    srows = list(csv.DictReader((STATS / "sources.csv").open(encoding="utf-8")))
    srows_docs = sorted(srows, key=lambda r: int(r["DocumentCount"]), reverse=True)
    codes = [r["SourceCode"] for r in srows_docs]
    dvals = [int(r["DocumentCount"]) for r in srows_docs]
    fig, ax = plt.subplots(figsize=(5.2, 3.6))
    ax.bar(range(len(codes)), dvals, color="0.35", edgecolor="black", linewidth=0.5)
    ax.set_xticks(range(len(codes)))
    ax.set_xticklabels(codes, rotation=55, ha="right", fontsize=7)
    ax.set_ylabel("Documents")
    ax.set_title("Documents per SourceCode")
    fig.tight_layout()
    save(fig, "docs_per_source.pdf")

    srows_ch = sorted(srows, key=lambda r: int(r["ChunkCount"]), reverse=True)
    ccodes = [r["SourceCode"] for r in srows_ch]
    cvals = [int(r["ChunkCount"]) for r in srows_ch]
    fig, ax = plt.subplots(figsize=(5.2, 3.6))
    ax.bar(range(len(ccodes)), cvals, color="0.35", edgecolor="black", linewidth=0.5)
    ax.set_xticks(range(len(ccodes)))
    ax.set_xticklabels(ccodes, rotation=55, ha="right", fontsize=7)
    ax.set_ylabel("Chunks")
    ax.set_title("Chunks per SourceCode")
    fig.tight_layout()
    save(fig, "chunks_per_source.pdf")

    print("done")


if __name__ == "__main__":
    main()
