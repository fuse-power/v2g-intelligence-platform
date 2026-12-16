"""Insert output/endpoint_crawl.json into Azure SQL.

- Documents: new CanonicalUrls only, inserted in one batch; documents whose CanonicalUrl is already in
  the table (or repeated in the file) are skipped.
- DocumentVersions: one row (Version 1) per new DocumentId, filled from the document's fields of the same name.
- Existing CanonicalUrl: the crawled ContentHash is compared with the hash of the document's latest
  DocumentVersions row. Same hash: skipped. Different hash: a new DocumentVersions row is inserted with the
  next Version and SupersedesVersion = the previous latest Version; the previous version gets Status
  'superseded' and ValidTo = the new version's ValidFrom; the Documents row is left as it is.
- SourceEndpoints: only LastFetchedAt, LastFetchIsSuccessful and LastFetchError are updated, by EndpointId.

Column types, lengths and nullability are read from the database and every value is checked against
them before anything is written; the tables' CHECK constraints are then evaluated by the server on the
rows to be written. A missing PublishedAt or DocumentType stays NULL. Any problem aborts the run with
nothing written. One connection, one transaction.

    python src/ingestion/insert_crawl.py [--dry-run] [--json PATH]
"""
import argparse
import json
import os
import sys
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from email.utils import parsedate_to_datetime

import pyodbc
from dotenv import load_dotenv

from ..database.connection import add_local_db_argument, get_database_connection

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
INPUT_JSON = os.path.join(ROOT, "output", "endpoint_crawl.json")
ENDPOINT_UPDATE_FIELDS = ["LastFetchedAt", "LastFetchIsSuccessful", "LastFetchError"]

INT_RANGES = {"tinyint": (0, 255), "smallint": (-2**15, 2**15 - 1), "int": (-2**31, 2**31 - 1),
              "bigint": (-2**63, 2**63 - 1), "bit": (0, 1)}
STRING_TYPES = {"char", "varchar", "nchar", "nvarchar", "text", "ntext"}
DATE_TYPES = {"date", "datetime", "smalldatetime", "datetime2", "datetimeoffset"}
NUMBER_TYPES = {"decimal", "numeric", "float", "real", "money", "smallmoney"}


class Column:
    def __init__(self, name, data_type, max_length, precision, scale, nullable, default, generated):
        self.name, self.type = name, data_type.lower()
        self.max_length = max_length  # -1 = (max)
        self.precision, self.scale = precision, scale
        self.nullable, self.default = nullable, default  # default: SQL expression or None
        self.has_default = default is not None
        self.generated = generated  # identity or computed: never inserted

    @property
    def required(self):
        return not (self.nullable or self.has_default or self.generated)

    def sql_type(self):
        """Type for the OPENJSON WITH clause."""
        if self.type in ("char", "varchar", "nchar", "nvarchar", "binary", "varbinary"):
            return f"{self.type}({'max' if self.max_length == -1 else self.max_length})"
        if self.type in ("text", "ntext"):
            return "nvarchar(max)"
        if self.type in ("decimal", "numeric"):
            return f"{self.type}({self.precision},{self.scale})"
        return self.type


def load_schema(cur, table):
    cur.execute("""
        SELECT c.COLUMN_NAME, c.DATA_TYPE, c.CHARACTER_MAXIMUM_LENGTH, c.NUMERIC_PRECISION, c.NUMERIC_SCALE,
               c.IS_NULLABLE, c.COLUMN_DEFAULT,
               COLUMNPROPERTY(OBJECT_ID(QUOTENAME(c.TABLE_SCHEMA) + '.' + QUOTENAME(c.TABLE_NAME)), c.COLUMN_NAME, 'IsIdentity'),
               COLUMNPROPERTY(OBJECT_ID(QUOTENAME(c.TABLE_SCHEMA) + '.' + QUOTENAME(c.TABLE_NAME)), c.COLUMN_NAME, 'IsComputed')
        FROM INFORMATION_SCHEMA.COLUMNS c
        WHERE c.TABLE_NAME = ? AND c.TABLE_SCHEMA = SCHEMA_NAME() ORDER BY c.ORDINAL_POSITION""", table)
    columns = {r[0]: Column(r[0], r[1], r[2], r[3], r[4], r[5] == "YES", r[6], bool(r[7] or r[8]))
               for r in cur.fetchall()}
    if not columns:
        raise RuntimeError(f"Table {table} not found")
    return columns


# ---------------------------------------------------------------------------
# Checking values against column types; each returns the value as it goes into the JSON batch
# ---------------------------------------------------------------------------
def parse_datetime(value):
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day)
    if not isinstance(value, str):
        raise ValueError(f"expected a date string, got {type(value).__name__}")
    try:
        return datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        try:
            return parsedate_to_datetime(value)  # HTTP date, e.g. Last-Modified
        except (TypeError, ValueError):
            raise ValueError(f"not a date: {value!r}")


def check_value(col, value):
    """Raise ValueError when value does not fit col; otherwise return it in a form SQL Server converts."""
    t = col.type
    if t in STRING_TYPES:
        if not isinstance(value, str):
            raise ValueError(f"expected text, got {type(value).__name__}")
        if col.max_length != -1:
            # nchar/nvarchar lengths count UTF-16 code units; char/varchar count bytes.
            size = len(value.encode("utf-16-le")) // 2 if t.startswith("n") else len(value.encode("utf-8"))
            if size > col.max_length:
                raise ValueError(f"length {size} exceeds {col.sql_type()}")
        return value
    if t in INT_RANGES:
        if isinstance(value, bool):
            value = int(value)
        if not isinstance(value, int):
            raise ValueError(f"expected an integer, got {type(value).__name__}")
        low, high = INT_RANGES[t]
        if not low <= value <= high:
            raise ValueError(f"{value} is out of range for {t}")
        return value
    if t in NUMBER_TYPES:
        if isinstance(value, bool) or not isinstance(value, (int, float, str)):
            raise ValueError(f"expected a number, got {type(value).__name__}")
        try:
            number = Decimal(str(value))
        except InvalidOperation:
            raise ValueError(f"not a number: {value!r}")
        if not number.is_finite():
            raise ValueError(f"not a finite number: {value!r}")
        if t in ("decimal", "numeric"):
            whole_digits = len(str(abs(int(number)))) if abs(number) >= 1 else 0
            if whole_digits > col.precision - col.scale:
                raise ValueError(f"{value} does not fit {col.sql_type()}")
        return float(number) if t in ("float", "real") else str(number)
    if t in DATE_TYPES:
        dt = parse_datetime(value)
        if t == "datetimeoffset":
            return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).isoformat()
        if dt.tzinfo:
            dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
        if t == "date":
            return dt.date().isoformat()
        if t == "datetime":
            if dt.year < 1753:
                raise ValueError(f"{value!r} is before 1753, the earliest datetime")
            return dt.isoformat(timespec="milliseconds")
        if t == "smalldatetime":
            if not 1900 <= dt.year <= 2079:
                raise ValueError(f"{value!r} is outside the smalldatetime range")
            return dt.isoformat(timespec="seconds")
        return dt.isoformat()
    if t == "uniqueidentifier":
        try:
            return str(uuid.UUID(str(value)))
        except ValueError:
            raise ValueError(f"not a uniqueidentifier: {value!r}")
    raise ValueError(f"column type {t} is not supported by this script")


def check_row(columns, row, label, provided=None, check_required=True):
    """Check every value of row against its column and, with check_required, that row has every required
    column. provided: names filled in by the script itself (e.g. DocumentId). Returns (clean row, problems)."""
    clean, problems = {}, []
    for name, value in row.items():
        col = columns[name]
        if value is None:
            if not col.nullable:
                problems.append(f"{label}: {name} is NULL but the column is NOT NULL")
            clean[name] = None
            continue
        try:
            clean[name] = check_value(col, value)
        except ValueError as e:
            problems.append(f"{label}: {name} {e}")
    for col in columns.values() if check_required else ():
        if col.required and col.name not in row and col.name not in (provided or ()):
            problems.append(f"{label}: no value for required column {col.name}")
    return clean, problems


def insertable(columns, source):
    """Fields of source that have a column of the same name that can be inserted into."""
    return {k: v for k, v in source.items() if k in columns and not columns[k].generated}


# ---------------------------------------------------------------------------
# SQL
# ---------------------------------------------------------------------------
def quote(name):
    return "[" + name.replace("]", "]]") + "]"


def openjson_with(columns, names):
    return ", ".join(f"{quote(n)} {columns[n].sql_type()} '$.\"{n}\"'" for n in names)


def existing_documents(cur, urls):
    """{lowercase CanonicalUrl: (DocumentId, latest Version, its ContentHash)} for urls already in Documents.
    A document with no DocumentVersions row has (DocumentId, None, None)."""
    cur.execute("""
        SELECT d.CanonicalUrl, d.DocumentId, v.Version, v.ContentHash
        FROM Documents d JOIN OPENJSON(?) j ON d.CanonicalUrl = j.[value]
        OUTER APPLY (SELECT TOP 1 Version, ContentHash FROM DocumentVersions
                     WHERE DocumentId = d.DocumentId ORDER BY Version DESC) v""", json.dumps(urls))
    return {r[0].lower(): (r[1], r[2], r[3]) for r in cur.fetchall()}


def insert_documents(cur, columns, rows, names):
    """One INSERT ... SELECT FROM OPENJSON for all rows. Returns {CanonicalUrl: DocumentId}.
    OUTPUT goes INTO a table variable so the insert also works when Documents has triggers."""
    id_col = columns["DocumentId"]
    cols = ", ".join(quote(n) for n in names)
    cur.execute(f"""
        SET NOCOUNT ON;
        DECLARE @new TABLE (DocumentId {id_col.sql_type()}, CanonicalUrl nvarchar(max));
        INSERT INTO Documents ({cols})
        OUTPUT INSERTED.DocumentId, INSERTED.CanonicalUrl INTO @new
        SELECT {cols} FROM OPENJSON(?) WITH ({openjson_with(columns, names)});
        SELECT DocumentId, CanonicalUrl FROM @new;""", json.dumps(rows, ensure_ascii=False))
    return {url: doc_id for doc_id, url in cur.fetchall()}


def insert_versions(cur, columns, rows, names):
    cols = ", ".join(quote(n) for n in names)
    cur.execute(f"INSERT INTO DocumentVersions ({cols}) "
                f"SELECT {cols} FROM OPENJSON(?) WITH ({openjson_with(columns, names)})",
                json.dumps(rows, ensure_ascii=False, default=str))
    return cur.rowcount


def supersede_version(cur, doc_id, version, valid_from):
    """Mark the previous version superseded and end its validity when the new version starts. When the new
    version has no ValidFrom, the previous ValidTo is left as it is. (Status 'superseded' is allowed by
    CK_DocumentVersions_Status.)"""
    if version is None:  # the document had no version row before
        return
    cur.execute("UPDATE DocumentVersions SET Status = N'superseded', ValidTo = COALESCE(?, ValidTo) "
                "WHERE DocumentId = ? AND Version = ?", valid_from, doc_id, version)
    if cur.rowcount != 1:
        raise RuntimeError(f"Expected to supersede one version of document {doc_id} (version {version}), "
                           f"updated {cur.rowcount}")


def constraint_violations(cur, table, derived_sql, payload, label_of):
    """Rows of derived_sql that an enabled CHECK constraint on table rejects. SQL Server evaluates the
    constraint itself; like a CHECK, a row only fails when the condition is false, not when it is NULL.
    derived_sql must return a [__row] key plus the table's columns as they would be stored."""
    cur.execute("SELECT name, definition FROM sys.check_constraints "
                "WHERE parent_object_id = OBJECT_ID(?) AND is_disabled = 0", table)
    problems = []
    for name, definition in cur.fetchall():
        try:
            cur.execute(f"SELECT [__row] FROM ({derived_sql}) AS t WHERE NOT ({definition})", payload)
            problems += [f"{label_of(r[0])}: violates {name} {definition}" for r in cur.fetchall()]
        except pyodbc.Error as e:
            problems.append(f"{table}: could not check {name} {definition}: {e}")
    return problems


def insert_violations(cur, table, columns, rows, labels):
    """CHECK constraint problems of rows inserted into table. Columns the insert leaves out get their
    default (or NULL), as they would on insert."""
    if not rows:
        return []
    names = column_names(rows, columns)
    others = [f"{c.default if c.default and not c.generated else 'NULL'} AS {quote(c.name)}"
              for n, c in columns.items() if n not in names]
    derived = (f"SELECT {', '.join(['[__row]'] + [quote(n) for n in names] + others)} "
               f"FROM OPENJSON(?) WITH ([__row] int '$.\"__row\"', {openjson_with(columns, names)})")
    payload = json.dumps([{"__row": i, **r} for i, r in enumerate(rows)], ensure_ascii=False, default=str)
    return constraint_violations(cur, table, derived, payload, lambda i: labels[i])


def update_violations(cur, columns, rows):
    """CHECK constraint problems of SourceEndpoints rows as they would be after the update."""
    if not rows:
        return []
    fields = ["EndpointId"] + ENDPOINT_UPDATE_FIELDS
    cols = [f"j.{quote(n)}" if n in ENDPOINT_UPDATE_FIELDS else f"s.{quote(n)}" for n in columns]
    derived = (f"SELECT j.EndpointId AS [__row], {', '.join(cols)} FROM SourceEndpoints s "
               f"JOIN OPENJSON(?) WITH ({openjson_with(columns, fields)}) j ON s.EndpointId = j.EndpointId")
    return constraint_violations(cur, "SourceEndpoints", derived, json.dumps(rows, ensure_ascii=False),
                                 lambda endpoint_id: f"endpoint {endpoint_id!r}")


def update_endpoints(cur, rows):
    updated = 0
    for row in rows:
        cur.execute("UPDATE SourceEndpoints SET LastFetchedAt = ?, LastFetchIsSuccessful = ?, LastFetchError = ? "
                    "WHERE EndpointId = ?",
                    row["LastFetchedAt"], row["LastFetchIsSuccessful"], row["LastFetchError"], row["EndpointId"])
        updated += cur.rowcount
    return updated


# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------
def plan(cur, data):
    """Everything is read and checked here; nothing is written. Returns the rows to write and the problems."""
    doc_cols = load_schema(cur, "Documents")
    ver_cols = load_schema(cur, "DocumentVersions")
    ep_cols = load_schema(cur, "SourceEndpoints")
    problems = [f"{t} has no {c} column" for t, cols, c in
                [("Documents", doc_cols, "DocumentId"), ("Documents", doc_cols, "CanonicalUrl"),
                 ("DocumentVersions", ver_cols, "DocumentId"), ("SourceEndpoints", ep_cols, "EndpointId")]
                + [("SourceEndpoints", ep_cols, f) for f in ENDPOINT_UPDATE_FIELDS] if c not in cols]
    if problems:
        return None, problems

    documents = data.get("documents", [])
    found = existing_documents(cur, [d.get("CanonicalUrl") for d in documents if d.get("CanonicalUrl")])
    cur.execute("SELECT EndpointId FROM SourceEndpoints")
    known_endpoints = {r[0] for r in cur.fetchall()}

    new_docs, labels, skipped_existing, skipped_repeat, seen = [], [], [], [], set()
    new_versions, version_labels = [], []  # new DocumentVersions rows of documents already in Documents
    for i, doc in enumerate(documents):
        url = doc.get("CanonicalUrl")
        label = f"document {i} ({url or doc.get('DocCode')})"
        if not url:
            problems.append(f"{label}: no CanonicalUrl")
            continue
        if url.lower() in seen:  # repeated in the file (Documents collation is usually case-insensitive)
            skipped_repeat.append(url)
            continue
        seen.add(url.lower())
        if url.lower() in found:
            doc_id, latest, latest_hash = found[url.lower()]
            if latest is not None and doc.get("ContentHash") == latest_hash:
                skipped_existing.append(url)  # unchanged since the latest stored version
                continue
            version = {**doc, "Version": (latest or 0) + 1, "SupersedesVersion": latest}
            ver_row, ver_problems = check_row(ver_cols, insertable(ver_cols, version), f"{label} new version",
                                              provided={"DocumentId"})
            ver_row.pop("DocumentId", None)
            problems += ver_problems
            new_versions.append((doc_id, ver_row, latest))
            version_labels.append(f"{label} new version")
            continue
        if doc.get("EndpointId") not in known_endpoints:
            problems.append(f"{label}: EndpointId {doc.get('EndpointId')!r} is not in SourceEndpoints")
        doc_row, doc_problems = check_row(doc_cols, insertable(doc_cols, doc), label)
        ver_row, ver_problems = check_row(ver_cols, insertable(ver_cols, doc), f"{label} version",
                                          provided={"DocumentId"})
        ver_row.pop("DocumentId", None)
        problems += doc_problems + ver_problems
        new_docs.append((url, doc_row, ver_row))
        labels.append(label)

    endpoint_rows = []
    for ep in data.get("endpoints", []):
        label = f"endpoint {ep.get('EndpointId')!r}"
        missing = [f for f in ["EndpointId"] + ENDPOINT_UPDATE_FIELDS if f not in ep]
        if missing:
            problems.append(f"{label}: missing {', '.join(missing)}")
            continue
        # The row already exists, so only the updated values are checked.
        row, ep_problems = check_row(ep_cols, {f: ep[f] for f in ["EndpointId"] + ENDPOINT_UPDATE_FIELDS}, label,
                                     check_required=False)
        problems += ep_problems
        endpoint_rows.append(row)

    # CHECK constraints are evaluated by the server, so only once every value converts to its column type.
    if not problems:
        problems += insert_violations(cur, "Documents", doc_cols, [d for _, d, _ in new_docs], labels)
        problems += insert_violations(cur, "DocumentVersions", ver_cols,
                                      [v for _, _, v in new_docs] + [v for _, v, _ in new_versions],
                                      [f"{label} version" for label in labels] + version_labels)
        problems += update_violations(cur, ep_cols, endpoint_rows)

    return {"doc_cols": doc_cols, "ver_cols": ver_cols, "new_docs": new_docs, "new_versions": new_versions,
            "skipped_existing": skipped_existing, "skipped_repeat": skipped_repeat,
            "endpoints": endpoint_rows,
            "endpoints_missing": [r["EndpointId"] for r in endpoint_rows if r["EndpointId"] not in known_endpoints]
            }, problems


def column_names(rows, columns):
    """Columns used by at least one row, in table order."""
    used = set().union(*(r.keys() for r in rows)) if rows else set()
    return [n for n in columns if n in used]


def write(cur, p):
    doc_rows = [doc_row for _, doc_row, _ in p["new_docs"]]
    ids = insert_documents(cur, p["doc_cols"], doc_rows, column_names(doc_rows, p["doc_cols"])) if doc_rows else {}
    if len(ids) != len(doc_rows):
        raise RuntimeError(f"Inserted {len(ids)} documents but expected {len(doc_rows)}")
    lowered = {url.lower(): doc_id for url, doc_id in ids.items()}
    ver_rows = [{"DocumentId": lowered[url.lower()], **ver_row} for url, _, ver_row in p["new_docs"]]
    ver_rows += [{"DocumentId": doc_id, **ver_row} for doc_id, ver_row, _ in p["new_versions"]]
    versions = insert_versions(cur, p["ver_cols"], ver_rows, column_names(ver_rows, p["ver_cols"])) if ver_rows else 0
    for doc_id, ver_row, previous in p["new_versions"]:
        supersede_version(cur, doc_id, previous, ver_row.get("ValidFrom"))
    return len(ids), versions, update_endpoints(cur, p["endpoints"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="check and print the counts; write nothing")
    parser.add_argument("--json", default=INPUT_JSON, help="crawl output (default: output/endpoint_crawl.json)")
    add_local_db_argument(parser)
    args = parser.parse_args(argv)

    with open(args.json, encoding="utf-8") as f:
        data = json.load(f)
    load_dotenv(os.path.join(ROOT, ".env"))
    if not args.local_db and not os.getenv("DATABASE_CONNECTION_STRING"):
        sys.exit("DATABASE_CONNECTION_STRING is not set in .env; use --local-db for the local SQL Server.")

    conn = None
    try:
        conn = get_database_connection(local=args.local_db)
        cur = conn.cursor()
        p, problems = plan(cur, data)
        if problems:
            print(f"{len(problems)} problems; nothing written:")
            for problem in problems:
                print(f"  - {problem}")
            conn.rollback()
            return 1

        skipped = len(p["skipped_existing"]) + len(p["skipped_repeat"])
        for url in p["skipped_existing"]:
            print(f"  [skip] already in Documents, content unchanged: {url}")
        for url in p["skipped_repeat"]:
            print(f"  [skip] repeated in {os.path.basename(args.json)}: {url}")
        for endpoint_id in p["endpoints_missing"]:
            print(f"  [missing] EndpointId {endpoint_id} is not in SourceEndpoints; nothing to update")

        if args.dry_run:
            conn.rollback()
            print(f"Dry run, nothing written. Would insert {len(p['new_docs'])} Documents and "
                  f"{len(p['new_docs'])} DocumentVersions for them, create {len(p['new_versions'])} new "
                  f"versions of existing documents, skip {skipped} documents, update "
                  f"{len(p['endpoints']) - len(p['endpoints_missing'])} SourceEndpoints.")
            return 0

        documents, versions, updated = write(cur, p)
        conn.commit()
        print(f"Inserted {documents} Documents and {versions} DocumentVersions "
              f"({len(p['new_versions'])} of them new versions of existing documents), skipped {skipped} "
              f"documents, updated {updated} SourceEndpoints.")
        return 0
    except Exception:
        if conn is not None:
            try:
                conn.rollback()
            except pyodbc.Error:
                pass  # closing the connection without a commit rolls back too
        print("Failed; nothing was written.", file=sys.stderr)
        raise
    finally:
        if conn is not None:
            conn.close()


if __name__ == "__main__":
    sys.exit(main())
