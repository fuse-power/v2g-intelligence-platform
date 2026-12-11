#!/usr/bin/env python3
"""Read-only V2G document type classification review for the project SQLite database.

Classifies by transparent keyword rules into Article, News, Research, Report,
Policy, and Event. Suggestions require human review; scores are not probabilities.
"""
import argparse
import csv
import re
import sqlite3
from collections import Counter
from pathlib import Path

RULES = {
    "Policy": [(r"policy brief|policy note", 8), (r"regulation|regulatory", 4)],
    "Research": [(r"research|study|task 53|interoperability", 5)],
    "Report": [(r"report|interim results|catalogue metadata", 5)],
    "News": [(r"news|weekly roundup|discovery brief|press release", 7)],
    "Event": [(r"open call|\brfp\b|request for proposals|proceedings snapshot|webinar", 8)],
    "Article": [(r"overview|explainer|guidance|introduction", 6)],
}

def suggest_type(title, body="", tags=""):
    text = " ".join(str(x or "") for x in (title, body, tags)).lower()
    scores = {
        kind: sum(weight for pattern, weight in rules if re.search(pattern, text))
        for kind, rules in RULES.items()
    }
    best = max(scores, key=scores.get)
    return (best, scores[best]) if scores[best] else ("Article", 0)

def review(db_path):
    # Read-only SQLite connection: the script never changes project data.
    uri = Path(db_path).resolve().as_uri() + "?mode=ro"
    with sqlite3.connect(uri, uri=True) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute("""
            SELECT d.doc_code, d.title, dt.name AS existing_type,
                   COALESCE(dv.raw_text, '') AS raw_text
            FROM documents d
            JOIN document_types dt ON dt.document_type_id = d.document_type_id
            LEFT JOIN document_versions dv
              ON dv.document_id = d.document_id
             AND dv.version = (
                SELECT MAX(v.version) FROM document_versions v
                WHERE v.document_id = d.document_id
             )
            ORDER BY d.doc_code
        """).fetchall()
    results = []
    for row in rows:
        suggestion, score = suggest_type(row["title"], row["raw_text"])
        results.append({
            "doc_code": row["doc_code"],
            "title": row["title"],
            "existing_type": row["existing_type"],
            "suggested_type": suggestion,
            "agrees_with_existing": suggestion == row["existing_type"],
            "rule_score_not_probability": score,
        })
    return results

def main():
    parser = argparse.ArgumentParser(description="Review V2G document classifications")
    parser.add_argument("--db", required=True, help="Path to SQLite database")
    parser.add_argument("--csv", help="Optional CSV output path")
    args = parser.parse_args()
    results = review(args.db)
    print(f"Documents reviewed: {len(results)}")
    print("Existing types:", dict(Counter(r["existing_type"] for r in results)))
    disagreements = [r for r in results if not r["agrees_with_existing"]]
    print(f"Suggested labels needing review: {len(disagreements)}")
    for row in disagreements:
        print(f"  {row['doc_code']}: {row['existing_type']} -> {row['suggested_type']}")
    if args.csv:
        fields = ["doc_code", "title", "existing_type", "suggested_type",
                  "agrees_with_existing", "rule_score_not_probability"]
        with open(args.csv, "w", newline="", encoding="utf-8") as output:
            writer = csv.DictWriter(output, fieldnames=fields)
            writer.writeheader()
            writer.writerows(results)
        print(f"Saved: {args.csv}")

if __name__ == "__main__":
    main()
