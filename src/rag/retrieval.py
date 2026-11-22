"""Retrieve the dbo.Chunks closest to a question by cosine distance over dbo.Embeddings.

- The question is embedded with EMBEDDING_MODEL at EMBEDDING_DIMENSIONS, the same as the stored chunks.
- Distance is VECTOR_DISTANCE('cosine', ...) against dbo.Embeddings.Embedding; smaller is closer.
- Each chunk is joined to its Documents row and to the DocumentVersions row it was cut from.
- Multi-turn: rewrite follow-ups to standalone questions before retrieve; answer with history.

    python -m src.rag.retrieval [--local-db] (interactive chat; type exit to quit)
"""

import argparse
import json
import math
import os
import re
import sys
from datetime import date, datetime

import pyodbc
from dotenv import load_dotenv

from ..database.connection import add_local_db_argument, get_database_connection

try:
    from rag.conversation import (  # type: ignore
        HISTORY_TURN_LIMIT,
        llm_summarize,
        prepare_prompt_history,
        rewrite_standalone,
        split_followups,
    )
except ImportError:  # running as a script from src/rag/
    from conversation import (  # type: ignore
        HISTORY_TURN_LIMIT,
        llm_summarize,
        prepare_prompt_history,
        rewrite_standalone,
        split_followups,
    )

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
EMBEDDING_MODEL = "text-embedding-3-small"
EMBEDDING_DIMENSIONS = 1536
TOP_K = 50
KEEP = 5

load_dotenv(os.path.join(ROOT, ".env"))
DB_SCHEMA = os.getenv("DB_SCHEMA") or "dbo"
if not re.fullmatch(r"[A-Za-z_]+", DB_SCHEMA):
    sys.exit("DB_SCHEMA in .env may only contain letters and underscores")

HISTORY_TURNS = 5
DATE_WEIGHT = 0.2
DATE_WEIGHT_WITH_YEAR = 0.5
RECENCY_DECAY_DAYS = 365
MISSING_RECENCY = 0.5
VECTOR_PARAMETER_CHUNK_SIZE = 3000
YEAR_PATTERN = re.compile(r"\b(19|20)\d{2}\b")
CITATION_PATTERN = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")
ANSWER_MODEL = "gpt-4o-mini"
ANSWER_TEMPERATURE = 0.2
# Back-compat alias — prompt window uses HISTORY_TURN_LIMIT (default 10).
HISTORY_MAX_MESSAGES = HISTORY_TURN_LIMIT

ANSWER_INSTRUCTIONS = (
    "Answer the question using only the numbered sources provided. "
    "Cite sources inline with their numbers, like [1] or [2]. "
    "Every factual claim must carry a citation; leave out any claim the sources do not support. "
    "Do not use sources that are not relevant to the question. "
    "Only include an item if it matches the kind of thing the question asks for and the group it names; "
    "leave out items that only loosely relate. "
    "If the question names a region, such as California, include only programs or facts that belong to that "
    "region, and leave out items from other regions, even if they appear in the sources. "
    "If the sources do not cover the question, or the region it asks about, say so instead of guessing. "
    "If the user's question is ambiguous even with prior turns, ask a short clarifying question "
    "instead of inventing details. "
    "Be short and to the point: about 4 to 6 sentences, or a short list when there are several items. "
    "Do not repeat the same sentence or claim, and do not add background unless asked. "
    "When the user asks about funding, programs, incentives, tariffs, or pilots, "
    "format the answer as a Markdown bullet or numbered list with one item per program: "
    "**Name** — short description — [link](url) when a URL appears in the source header. "
    "Do not stuff multiple programs into one paragraph for those list-shaped questions. "
    "When prior conversation turns are provided, treat them as the ongoing chat: "
    "resolve pronouns (it, that program, those incentives) against the last listed "
    "programs or cited documents, and answer follow-ups about due dates, eligibility, "
    "company-condition eligibility, and special policy blockers."
)

FOLLOWUP_INSTRUCTIONS = (
    " After the answer, optionally add a final section titled "
    "'Suggested follow-ups:' with 1 to 3 short bullet questions the user could ask next "
    "about due dates, eligibility, or policy blockers. Do not invent facts in those bullets."
)

SEARCH = f"""
    SELECT TOP (?) c.ChunkId, c.DocumentId, c.DocVersion, d.Title, d.CanonicalUrl AS URL,
           v.PublishedAt, v.ValidFrom, v.ValidTo, v.RetrievedAt, v.Status, c.ChunkText,
           VECTOR_DISTANCE('cosine', e.Embedding, {{vector_expression}}) AS Distance
    FROM {DB_SCHEMA}.Embeddings e
    JOIN {DB_SCHEMA}.Chunks c ON c.ChunkId = e.ChunkId
    JOIN {DB_SCHEMA}.Documents d ON d.DocumentId = c.DocumentId
    JOIN {DB_SCHEMA}.DocumentVersions v ON v.DocumentId = c.DocumentId AND v.Version = c.DocVersion
    ORDER BY Distance"""


def openai_client():
    """OpenAI client using OPENAI_API_KEY from .env."""
    from openai import OpenAI

    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        sys.exit("OPENAI_API_KEY is not set in .env")
    return OpenAI(api_key=api_key)


def embed_question(question):
    """Embedding vector for question."""
    response = openai_client().embeddings.create(
        model=EMBEDDING_MODEL, input=question, dimensions=EMBEDDING_DIMENSIONS)
    return response.data[0].embedding


def vector_parameter(vector):
    """Split an embedding JSON array into bounded ANSI parameters for SQL Server."""
    vector_json = json.dumps(vector, separators=(",", ":"))
    parts = [
        vector_json[index:index + VECTOR_PARAMETER_CHUNK_SIZE]
        for index in range(0, len(vector_json), VECTOR_PARAMETER_CHUNK_SIZE)
    ]
    if not parts:
        raise ValueError("The question embedding cannot be empty.")

    text_expression = "CAST(? AS VARCHAR(MAX))"
    if len(parts) > 1:
        text_expression += "".join(
            f" + CAST(? AS VARCHAR({VECTOR_PARAMETER_CHUNK_SIZE}))"
            for _ in range(len(parts) - 1)
        )
    expression = f"CAST(({text_expression}) AS VECTOR({EMBEDDING_DIMENSIONS}))"
    parameter_sizes = [
        (pyodbc.SQL_VARCHAR, VECTOR_PARAMETER_CHUNK_SIZE, 0)
        for _ in parts
    ]
    return expression, parts, parameter_sizes


def search(question, top_k=TOP_K, local_db=False):
    """The top_k chunks closest to question, closest first, as dicts with ChunkId, DocumentId, Title,
    URL, version validity metadata, PublishedAt, ChunkText and Distance.

    Set local_db=True to retrieve from the configured local SQL Server."""
    vector = embed_question(question)
    vector_expression, vector_parts, parameter_sizes = vector_parameter(vector)
    search_sql = SEARCH.format(vector_expression=vector_expression)

    conn = None
    try:
        conn = get_database_connection(local=local_db)
        cur = conn.cursor()
        cur.setinputsizes([None, *parameter_sizes])
        cur.execute(search_sql, top_k, *vector_parts)
        columns = [col[0] for col in cur.description]
        return [dict(zip(columns, row)) for row in cur.fetchall()]
    finally:
        if conn is not None:
            conn.close()


def recency(published_at, today):
    """exp(-age_days / RECENCY_DECAY_DAYS), or MISSING_RECENCY when published_at is NULL."""
    if published_at is None:
        return MISSING_RECENCY
    published = published_at.date() if isinstance(published_at, datetime) else published_at
    age_days = (today - published).days
    return min(1.0, math.exp(-age_days / RECENCY_DECAY_DAYS))


def rerank(question, results, keep=KEEP, preserve_versions=False, requested_date=None):
    """The top keep results by score, best first, each a copy of its dict with Score added.
    Score = (1 - date_weight) * similarity + date_weight * recency, where similarity is 1 - Distance and
    date_weight is DATE_WEIGHT_WITH_YEAR if question contains a four-digit year, else DATE_WEIGHT."""
    year_match = YEAR_PATTERN.search(question)
    question_year = int(year_match.group(0)) if year_match else None
    date_weight = DATE_WEIGHT_WITH_YEAR if year_match else DATE_WEIGHT
    request_day = _date_value(requested_date) if requested_date is not None else None
    today = date.today()
    scored = []
    for row in results:
        if (preserve_versions or request_day is not None) and row.get("Status") == "withdrawn":
            continue
        if request_day is not None:
            valid_from = row.get("ValidFrom")
            valid_to = row.get("ValidTo")
            if valid_from is not None:
                valid_from = _date_value(valid_from)
                if valid_from > request_day:
                    continue
            if valid_to is not None:
                valid_to = _date_value(valid_to)
                if valid_to <= request_day:
                    continue
        similarity = 1 - row["Distance"]
        if question_year is None:
            date_score = recency(row["PublishedAt"], today)
        else:
            valid_from = _date_value(row["ValidFrom"]) if row.get("ValidFrom") is not None else None
            valid_to = _date_value(row["ValidTo"]) if row.get("ValidTo") is not None else None
            if valid_from is not None and valid_to is not None:
                low, high = sorted((valid_from.year, valid_to.year))
                distance = 0 if low <= question_year <= high else min(abs(question_year - low),
                                                                       abs(question_year - high))
                date_score = math.exp(-distance)
            elif valid_from is not None:
                distance = max(0, valid_from.year - question_year)
                date_score = math.exp(-distance)
            elif valid_to is not None:
                distance = max(0, question_year - valid_to.year)
                date_score = math.exp(-distance)
            elif row["PublishedAt"] is not None:
                published = _date_value(row["PublishedAt"])
                date_score = math.exp(-abs(published.year - question_year))
            else:
                date_score = MISSING_RECENCY
        score = (1 - date_weight) * similarity + date_weight * date_score
        scored.append({**row, "Score": score})
    scored.sort(key=lambda row: row["Score"], reverse=True)
    seen = set()
    best_per_document = []
    for row in scored:
        version_key = (row["DocumentId"], row.get("DocVersion")) if preserve_versions else row["DocumentId"]
        if version_key not in seen:
            seen.add(version_key)
            best_per_document.append(row)
    return best_per_document[:keep]


def _date_value(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def published_date(published_at):
    """published_at as YYYY-MM-DD, or None when it is NULL."""
    if published_at is None:
        return None
    return published_at.date().isoformat() if isinstance(published_at, datetime) else published_at.isoformat()


def _excerpt(chunk_text, max_chars=320):
    """Short skimmable snippet from a chunk for the Ask source panel."""
    flat = " ".join((chunk_text or "").split())
    if len(flat) <= max_chars:
        return flat
    cut = flat[: max_chars - 1].rsplit(" ", 1)[0]
    return cut.rstrip(".,;:") + "…"


def _renumber_by_appearance(text, sources):
    """Remap citation numbers to order of first appearance in the answer text."""
    order = []
    seen = set()
    for group in CITATION_PATTERN.findall(text or ""):
        for part in group.split(","):
            part = part.strip()
            if not part:
                continue
            try:
                n = int(part)
            except ValueError:
                continue
            if n not in seen:
                seen.add(n)
                order.append(n)
    if not order:
        return text, sources

    old_to_new = {old: i for i, old in enumerate(order, start=1)}
    by_old = {s["Number"]: s for s in sources}

    def replace(match):
        nums = []
        for part in match.group(1).split(","):
            part = part.strip()
            if not part:
                continue
            try:
                n = int(part)
            except ValueError:
                nums.append(part)
                continue
            nums.append(str(old_to_new.get(n, n)))
        return "[" + ", ".join(nums) + "]"

    new_text = CITATION_PATTERN.sub(replace, text)
    remapped = []
    for old in order:
        src = by_old.get(old)
        if src is None:
            continue
        row = dict(src)
        row["Number"] = old_to_new[old]
        remapped.append(row)
    return new_text, remapped


def answer(
    question,
    results,
    history=None,
    *,
    rewritten=None,
    suggest_followups=True,
    history_max=None,
):
    """Answer question from the reranked results with ANSWER_MODEL, citing sources by number.

    Returns (answer text, sources, meta) where meta includes rewritten query and
    suggested follow-ups (also stripped from the returned answer body when present).
    """
    sources = []
    blocks = []
    for number, row in enumerate(results, start=1):
        date_text = published_date(row["PublishedAt"])
        url = row.get("URL") or ""
        source = {
            "Number": number,
            "Title": row["Title"],
            "URL": url,
            "Excerpt": _excerpt(row.get("ChunkText")),
        }
        if "DocumentId" in row:
            source["DocumentId"] = row["DocumentId"]
        if "DocVersion" in row:
            source["DocVersion"] = row["DocVersion"]
        header = f"[{number}] Title: {row['Title']}"
        if url:
            header += f"\nURL: {url}"
        if date_text:
            source["PublishedDate"] = date_text
            header += f"\nPublished: {date_text}"
        sources.append(source)
        blocks.append(f"{header}\n{row['ChunkText']}")

    max_turns = history_max if history_max is not None else HISTORY_TURN_LIMIT
    client = None
    try:
        client = openai_client()
    except SystemExit:
        client = None

    def _summ(older):
        return llm_summarize(older, client=client, model=ANSWER_MODEL)

    prior, summary = prepare_prompt_history(
        history, max_turns=max_turns, summarize_fn=_summ if client else None
    )

    system = ANSWER_INSTRUCTIONS
    if suggest_followups:
        system = system + FOLLOWUP_INSTRUCTIONS

    messages = [{"role": "system", "content": system}]
    if summary:
        messages.append({
            "role": "system",
            "content": f"Earlier conversation summary:\n{summary}",
        })
    messages.extend(prior)

    user_body = "Sources:\n\n" + "\n\n".join(blocks) + f"\n\nQuestion: {question}"
    if rewritten and rewritten.strip() and rewritten.strip() != (question or "").strip():
        user_body += f"\n\n(Retrieval used standalone form: {rewritten.strip()})"
    if prior or summary:
        user_body += (
            "\n\n(Use the prior conversation turns / summary above to resolve pronouns "
            "and answer this as a follow-up when relevant.)"
        )
    messages.append({"role": "user", "content": user_body})

    response = openai_client().chat.completions.create(
        model=ANSWER_MODEL,
        temperature=ANSWER_TEMPERATURE,
        messages=messages)
    text = response.choices[0].message.content or ""
    body, followups = split_followups(text)
    cited = {int(n) for group in CITATION_PATTERN.findall(body) for n in group.split(",")}
    cited_sources = [source for source in sources if source["Number"] in cited]
    body, cited_sources = _renumber_by_appearance(body, cited_sources)
    meta = {
        "rewritten": rewritten or question,
        "followups": followups if suggest_followups else [],
        "summary_used": bool(summary),
    }
    return body, cited_sources, meta


_CREATE_QUESTION_LOG = """
IF NOT EXISTS (
    SELECT 1 FROM sys.tables t
    JOIN sys.schemas s ON s.schema_id = t.schema_id
    WHERE t.name = 'QuestionLog' AND s.name = 'dbo'
)
BEGIN
    CREATE TABLE dbo.QuestionLog (
        Id BIGINT IDENTITY(1,1) NOT NULL PRIMARY KEY,
        SessionId NVARCHAR(64) NULL,
        Turn INT NOT NULL,
        Question NVARCHAR(MAX) NOT NULL,
        RewrittenQuestion NVARCHAR(MAX) NULL,
        Answer NVARCHAR(MAX) NULL,
        Citations NVARCHAR(MAX) NULL,
        Model NVARCHAR(128) NULL,
        CreatedAt DATETIME2 NOT NULL CONSTRAINT DF_QuestionLog_CreatedAt
            DEFAULT SYSUTCDATETIME()
    );
END
"""


def _history_turn_number(history):
    """1-based turn index for QuestionLog (supports Sandeep Q/A or role/content history)."""
    history = history or []
    if not history:
        return 1
    first = history[0] if isinstance(history[0], dict) else {}
    if "question" in first or "answer" in first:
        return len(history) + 1
    return sum(1 for turn in history if str(turn.get("role") or "") == "user") + 1


def log_question(session_id, turn, question, rewritten, text, sources):
    """Save one row to dbo.QuestionLog (Sandeep). Never breaks ask() if saving fails."""
    if os.environ.get("V2G_ASK_LOG_QUESTIONLOG", "1").strip().lower() in {"0", "false", "no"}:
        return

    params = (
        session_id,
        int(turn),
        question,
        rewritten,
        text,
        json.dumps(sources, default=str),
        ANSWER_MODEL,
    )
    insert_sql = (
        "INSERT INTO dbo.QuestionLog "
        "(SessionId, Turn, Question, RewrittenQuestion, Answer, Citations, Model) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)"
    )

    def _write(cur, conn):
        try:
            cur.execute(_CREATE_QUESTION_LOG)
            conn.commit()
        except Exception:
            try:
                conn.rollback()
            except Exception:
                pass
        cur.execute(insert_sql, params)
        conn.commit()

    try:
        # Prefer UI connection helper (secrets→env bridge on Streamlit/Render).
        try:
            from connection import use_azure, connect  # type: ignore
        except ImportError:
            try:
                from ui.connection import use_azure, connect  # type: ignore
            except ImportError:
                use_azure = None
                connect = None

        if use_azure is not None and connect is not None and use_azure():
            with connect() as azure_conn:
                _write(azure_conn.cursor(), azure_conn)
            return

        conn_str = os.getenv("DATABASE_CONNECTION_STRING") or os.getenv(
            "AZURE_SQL_CONNECTION_STRING"
        )
        if not conn_str:
            return
        raw_conn = pyodbc.connect(conn_str)
        try:
            _write(raw_conn.cursor(), raw_conn)
        finally:
            raw_conn.close()
    except Exception as e:
        print(f"Could not log question: {e}")


def ask(
    question,
    history=None,
    session_id=None,
    *,
    suggest_followups=True,
    history_max=None,
    local_db=False,
):
    """Rewrite follow-up → search/rerank → answer with history.

    history: prior turns as role/content messages (Streamlit) or {question, answer}
    dicts (Sandeep CLI). When session_id is set, also writes dbo.QuestionLog.
    Set local_db=True to retrieve from the configured local SQL Server.

    Returns (answer text, sources, meta). meta has rewritten, followups, summary_used.
    """
    history = history or []
    client = None
    try:
        client = openai_client()
    except SystemExit:
        client = None
    rewritten = rewrite_standalone(
        question, history, client=client, model=ANSWER_MODEL
    )
    results = rerank(rewritten, search(rewritten, local_db=local_db))
    text, sources, meta = answer(
        question,
        results,
        history=history,
        rewritten=rewritten,
        suggest_followups=suggest_followups,
        history_max=history_max,
    )
    if session_id is not None:
        log_question(
            session_id,
            _history_turn_number(history),
            question,
            (meta or {}).get("rewritten") or rewritten or question,
            text,
            sources,
        )
    return text, sources, meta


def main(argv=None):
    parser = argparse.ArgumentParser(description="Chat with the V2G RAG assistant.")
    add_local_db_argument(parser)
    args = parser.parse_args(argv)
    history = []
    print("Ask a question about V2G. Type 'exit' to quit.")
    while True:
        try:
            question = input("\nQuestion: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if question.lower() == "exit":
            break
        if not question:
            continue

        text, sources, meta = ask(question, history, local_db=args.local_db)
        rewritten = (meta or {}).get("rewritten")
        if rewritten and rewritten != question:
            print(f"\nRewritten question: {rewritten}")
        print(f"\n{text}")
        if (meta or {}).get("followups"):
            print("\nSuggested follow-ups:")
            for tip in meta["followups"]:
                print(f"- {tip}")
        if sources:
            print("\nSources:")
            for source in sources:
                date_text = f" ({source['PublishedDate']})" if "PublishedDate" in source else ""
                print(f"[{source['Number']}] {source['Title']}{date_text}\n    {source['URL']}")

        history.append({"question": question, "answer": text})
        history = history[-HISTORY_TURNS:]
    return 0


if __name__ == "__main__":
    sys.exit(main())
