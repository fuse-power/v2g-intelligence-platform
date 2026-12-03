"""Retrieve the dbo.Chunks closest to a question by cosine distance over dbo.Embeddings.

- The question is embedded with EMBEDDING_MODEL at EMBEDDING_DIMENSIONS, the same as the stored chunks.
- Distance is VECTOR_DISTANCE('cosine', ...) against dbo.Embeddings.Embedding; smaller is closer.
- Each chunk is joined to its Documents row and to the DocumentVersions row it was cut from.

    python src/rag/retrieval.py     (interactive chat; type exit to quit)
"""

import json
import math
import os
import re
import sys
from datetime import date, datetime

import pyodbc
from dotenv import load_dotenv
from openai import OpenAI

# Streamlit on Render adds `/app/src` to sys.path and imports `rag.retrieval` as a
# top-level package, so `from ..database...` raises ImportError. Prefer absolute
# `database.*` when src is on the path; fall back to package-relative for
# `python -m src.rag.retrieval`.
try:
    from database.connection import get_database_connection
except ImportError:  # pragma: no cover - package-relative CLI / tests
    from ..database.connection import get_database_connection

try:
    from rag.conversation import split_followups
except ImportError:  # pragma: no cover
    try:
        from .conversation import split_followups
    except ImportError:
        from conversation import split_followups  # type: ignore

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
EMBEDDING_MODEL = "text-embedding-3-small"
EMBEDDING_DIMENSIONS = 1536
TOP_K = 50
KEEP = 5
MAX_PER_DOC = 2
USE_CATEGORY_FILTER = True
MIN_FILTERED = 15
CATEGORIES = [
    "Funding and Incentives", "Policy and Law", "Regulatory Proceedings", "Tariffs and Rates",
    "Utility Programs and Pilots", "Standards and Protocols", "Research and Reports",
    "News and Updates", "Other"]

load_dotenv(os.path.join(ROOT, ".env"))
DB_SCHEMA = os.getenv("DB_SCHEMA") or "dbo"
if not re.fullmatch(r"[A-Za-z_]+", DB_SCHEMA):
    sys.exit("DB_SCHEMA in .env may only contain letters and underscores")

HISTORY_TURNS = 5
DATE_WEIGHT = 0.2
DATE_WEIGHT_WITH_YEAR = 0.5
RECENCY_DECAY_DAYS = 365
MISSING_RECENCY = 0.5
YEAR_PATTERN = re.compile(r"\b(19|20)\d{2}\b")
CITATION_PATTERN = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")
ANSWER_MODEL = "gpt-4o-mini"
ANSWER_TEMPERATURE = 0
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
    "Be short and to the point: answer in about 4 to 6 sentences, or as a short list when there are several "
    "items, such as funding programs, with each item giving a name, one sentence and a citation. "
    "Do not repeat information, do not add background unless the question asks for it, "
    "and do not write long paragraphs.")
FOLLOWUP_INSTRUCTIONS = (
    " After the answer, optionally add a final section titled "
    "'Suggested follow-ups:' with 1 to 3 short bullet questions the user could ask next "
    "about due dates, eligibility, or policy blockers. Do not invent facts in those bullets."
)
REWRITE_INSTRUCTIONS = (
    "Rewrite the new question as one standalone question that makes sense without the conversation history, "
    "changing it as little as possible. "
    "Keep the user's own words, wording and abbreviations exactly as written, such as V2G; "
    "do not expand, rephrase, reorder or correct them. "
    "Only add the missing context from the history, such as the topic or region, and only where the question "
    "depends on it, for example by replacing a pronoun or adding a missing subject. "
    "If the question is a follow-up that names a new item but no topic, add the topic from the previous question. "
    "If it brings its own topic or is unrelated, return it unchanged. "
    "If the question already makes sense on its own, return it exactly unchanged. "
    "Do not answer the question. Return only the question.")

SEARCH = f"""
    SELECT TOP (?) c.ChunkId, c.DocumentId, d.Title, d.CanonicalUrl AS URL, v.PublishedAt, v.ValidFrom, v.ValidTo, c.ChunkText,
           c.DocVersion,
           VECTOR_DISTANCE('cosine', e.Embedding, CAST(CAST(? AS NVARCHAR(MAX)) AS VECTOR({EMBEDDING_DIMENSIONS}))) AS Distance
    FROM {DB_SCHEMA}.Embeddings e
    JOIN {DB_SCHEMA}.Chunks c ON c.ChunkId = e.ChunkId
    JOIN {DB_SCHEMA}.Documents d ON d.DocumentId = c.DocumentId
    JOIN {DB_SCHEMA}.DocumentVersions v ON v.DocumentId = c.DocumentId AND v.Version = c.DocVersion
    ORDER BY Distance"""


def openai_client():
    """OpenAI client using OPENAI_API_KEY from .env."""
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
    """Return a SQL vector expression and bounded VARCHAR parameters for an embedding."""
    serialized = json.dumps(vector, separators=(",", ":"))
    parts = [
        serialized[index:index + 3000]
        for index in range(0, len(serialized), 3000)
    ]
    expression_parts = ["CAST(? AS VARCHAR(MAX))"] + [
        "CAST(? AS VARCHAR(3000))" for _ in parts[1:]
    ]
    expression = (
        "CAST("
        + " + ".join(expression_parts)
        + f" AS VECTOR({EMBEDDING_DIMENSIONS}))"
    )
    sizes = [(pyodbc.SQL_VARCHAR, 3000, 0) for _ in parts]
    return expression, parts, sizes


def search(question, top_k=TOP_K, categories=None, local_db=False):
    """The top_k chunks closest to question, closest first, as dicts with ChunkId, DocumentId, Title,
    URL, PublishedAt, ChunkText and Distance. If categories is given, only chunks from documents whose
    DocumentType contains one of them are searched."""
    expression, vector_parts, vector_sizes = vector_parameter(embed_question(question))

    placeholder = f"CAST(CAST(? AS NVARCHAR(MAX)) AS VECTOR({EMBEDDING_DIMENSIONS}))"
    sql = SEARCH.replace(placeholder, expression)
    category_params = []
    if categories:
        clause = "WHERE (" + " OR ".join("d.DocumentType LIKE ?" for _ in categories) + ")"
        sql = sql.replace("ORDER BY Distance", clause + " ORDER BY Distance")
        category_params = [f"%{category}%" for category in categories]

    conn = None
    try:
        conn = get_database_connection(local=local_db)
        cur = conn.cursor()
        set_input_sizes = getattr(cur, "setinputsizes", None)
        if set_input_sizes is not None:
            set_input_sizes([None, *vector_sizes, *([None] * len(category_params))])
        cur.execute(sql, top_k, *vector_parts, *category_params)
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


def _as_date(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def rerank(
    question,
    results,
    keep=KEEP,
    question_year=None,
    preserve_versions=False,
    requested_date=None,
):
    """The top keep results by score, best first, each a copy of its dict with Score added.
    Score = (1 - date_weight) * similarity + date_weight * recency, where similarity is 1 - Distance and
    date_weight is DATE_WEIGHT_WITH_YEAR if question contains a four-digit year, else DATE_WEIGHT.
    Evaluation may preserve version diversity and filter to the version valid on requested_date."""
    requested_day = _as_date(requested_date)
    if requested_day is not None:
        question_year = question_year or requested_day.year
    date_weight = DATE_WEIGHT_WITH_YEAR if question_year else DATE_WEIGHT
    today = date.today()
    scored = []
    for row in results:
        valid_from = _as_date(row.get("ValidFrom"))
        valid_to = _as_date(row.get("ValidTo"))
        if requested_day is not None and not (
            (valid_from is None or valid_from <= requested_day)
            and (valid_to is None or requested_day < valid_to)
        ):
            continue
        similarity = 1 - row["Distance"]
        if question_year is None:
            date_score = recency(row["PublishedAt"], today)
        else:
            if valid_from is not None and valid_to is not None:
                low, high = sorted((valid_from.year, valid_to.year))
                distance = 0 if low <= question_year <= high else min(abs(question_year - low),
                                                                       abs(question_year - high))
                date_score = math.exp(-distance)
            elif row["PublishedAt"] is not None:
                date_score = math.exp(-abs(row["PublishedAt"].year - question_year))
            else:
                date_score = MISSING_RECENCY
        score = (1 - date_weight) * similarity + date_weight * date_score
        scored.append({**row, "Score": score})
    scored.sort(key=lambda row: row["Score"], reverse=True)
    per_document = {}
    per_version = {}
    picked = []
    for row in scored:
        document_id = row["DocumentId"]
        count = per_document.get(document_id, 0)
        if count >= MAX_PER_DOC:
            continue
        if preserve_versions:
            version_key = (document_id, row.get("DocVersion"))
            if per_version.get(version_key, 0):
                continue
            per_version[version_key] = 1
        per_document[document_id] = count + 1
        picked.append(row)
    return picked[:keep]


def published_date(published_at):
    """published_at as YYYY-MM-DD, or None when it is NULL."""
    if published_at is None:
        return None
    return published_at.date().isoformat() if isinstance(published_at, datetime) else published_at.isoformat()


def answer(question, results, *, suggest_followups=False):
    """Answer question from the reranked results with ANSWER_MODEL, citing sources by number.

    Returns (answer text, sources) by default. When suggest_followups is True, returns
    (answer text, sources, followups) and strips any trailing Suggested follow-ups section
    from the answer body. Sources lists only the sources the answer cites, as dicts with
    Number, Title, URL and PublishedDate; Number is the number used in the answer, and
    PublishedDate is left out of a source whose PublishedAt is NULL.
    """
    sources = []
    blocks = []
    for number, row in enumerate(results, start=1):
        date_text = published_date(row["PublishedAt"])
        source = {"Number": number, "Title": row["Title"], "URL": row["URL"]}
        header = f"[{number}] Title: {row['Title']}"
        if date_text:
            source["PublishedDate"] = date_text
            header += f"\nPublished: {date_text}"
        sources.append(source)
        blocks.append(f"{header}\n{row['ChunkText']}")

    system = ANSWER_INSTRUCTIONS
    if suggest_followups:
        system = system + FOLLOWUP_INSTRUCTIONS

    response = openai_client().chat.completions.create(
        model=ANSWER_MODEL,
        temperature=ANSWER_TEMPERATURE,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": "Sources:\n\n" + "\n\n".join(blocks) + f"\n\nQuestion: {question}"},
        ])
    text = response.choices[0].message.content
    text, cited = renumber_citations(text, sources)
    if not suggest_followups:
        return text, cited
    body, followups = split_followups(text or "")
    return body, cited, followups


def renumber_citations(text, sources):
    """Renumber the cited sources 1, 2, 3 in order of first appearance, giving sources with the same URL
    one shared number, and rewrite the inline citations to match. Returns (new text, cited sources with
    their new Number). Citations that do not match any source are removed."""
    by_number = {source["Number"]: source for source in sources}
    url_numbers = {}
    new_numbers = {}
    for group in CITATION_PATTERN.findall(text):
        for n in (int(part) for part in group.split(",")):
            if n in by_number and n not in new_numbers:
                url = by_number[n]["URL"]
                if url not in url_numbers:
                    url_numbers[url] = len(url_numbers) + 1
                new_numbers[n] = url_numbers[url]

    def replace(match):
        mapped = []
        for part in match.group(1).split(","):
            n = new_numbers.get(int(part))
            if n is not None and n not in mapped:
                mapped.append(n)
        if not mapped:
            return ""
        return "[" + ", ".join(str(n) for n in sorted(mapped)) + "]"

    new_text = CITATION_PATTERN.sub(replace, text)
    new_text = re.sub(r"(\[\d+(?:, \d+)*\])(?:\s*\1)+", r"\1", new_text)
    new_sources = []
    seen = set()
    for old, new in new_numbers.items():
        if new not in seen:
            seen.add(new)
            new_sources.append({**by_number[old], "Number": new})
    return new_text, new_sources
    

def normalize_history(history, history_max=None):
    """Normalize Ask UI role/content messages or CLI question/answer turns into Q/A pairs.

    Streamlit passes [{"role","content"}, ...]; rewrite_question and the CLI use
    [{"question","answer"}, ...]. Accept either and return question/answer pairs,
    capped at history_max (default HISTORY_TURNS).
    """
    history = history or []
    limit = HISTORY_TURNS if history_max is None else max(1, int(history_max))
    if not history:
        return []

    first = history[0] if isinstance(history[0], dict) else {}
    if "question" in first:
        pairs = []
        for turn in history:
            if not isinstance(turn, dict):
                continue
            q = str(turn.get("question") or "").strip()
            a = str(turn.get("answer") or "").strip()
            if q:
                pairs.append({"question": q, "answer": a})
        return pairs[-limit:]

    pairs = []
    pending_q = None
    for turn in history:
        if not isinstance(turn, dict):
            continue
        role = str(turn.get("role") or "").strip()
        content = str(turn.get("content") or "").strip()
        if not content:
            continue
        if role == "user":
            pending_q = content
        elif role == "assistant" and pending_q is not None:
            pairs.append({"question": pending_q, "answer": content})
            pending_q = None
    return pairs[-limit:]


def rewrite_question(history, question, history_max=None):
    """question as one standalone question. Returns question unchanged when history is empty; otherwise
    asks ANSWER_MODEL to rewrite it using the last history_max (default HISTORY_TURNS) turns of history,
    a list of dicts with question and answer (role/content messages are normalized first)."""
    pairs = normalize_history(history, history_max=history_max)
    if not pairs:
        return question
    turns = "\n\n".join(
        f"User: {turn['question']}\nAssistant: {turn['answer']}" for turn in pairs)
    response = openai_client().chat.completions.create(
        model=ANSWER_MODEL,
        temperature=0,
        messages=[
            {"role": "system", "content": REWRITE_INSTRUCTIONS},
            {"role": "user", "content": f"History:\n\n{turns}\n\nNew question: {question}"},
        ])
    return (response.choices[0].message.content or "").strip() or question

YEAR_PROMPT = """You decide whether a four-digit year in a question is a time filter or just part of a name.

A year is a TIME FILTER when the user wants information from, about, or valid in that period. Return that year.
A year is PART OF A NAME when it belongs to the title of a program, call, event, report, document or law, such as "2026 Call for Innovation" or "State of Managed Charging in 2024". Return NONE.

If the question has several years, return the one the user wants information for. If you cannot tell, return NONE.

Examples:
Question: What funding was available in 2023?
Answer: 2023

Question: What are the tariff requirements for 2026?
Answer: 2026

Question: What changed in V2G policy since 2024?
Answer: 2024

Question: What is the application deadline for the NorthX and BC Hydro 2026 Call for Innovation?
Answer: NONE

Question: Tell me about the 2025 Call for Wildfire Tech Innovation.
Answer: NONE

Question: In The State of Managed Charging in 2024, which organizations are acknowledged?
Answer: NONE

Question: What was discussed at the symposium in 2019?
Answer: 2019

Return only the year or NONE."""


def year_in_question(question):
    """The year the question asks about as a time filter, or None if there is none or it is part of a name."""
    if not YEAR_PATTERN.search(question):
        return None
    response = openai_client().chat.completions.create(
        model=ANSWER_MODEL,
        temperature=0,
        messages=[
            {"role": "system", "content": YEAR_PROMPT},
            {"role": "user", "content": f"Question: {question}"},
        ])
    reply = (response.choices[0].message.content or "").strip()
    return int(reply) if re.fullmatch(r"(19|20)\d{2}", reply) else None


CLASSIFY_QUESTION_PROMPT = """You classify questions about vehicle-to-grid and EV charging by the kind of document that would answer them.

Choose the class whose documents would contain the answer. Return the best class, and add a second class only if the question clearly needs that kind of document too. Never return more than two classes. If the question fits none of the classes, return Other.

Classes:
Funding and Incentives: Documents that announce or describe financial support such as grants, rebates, calls for applications and investments.
Policy and Law: Documents that outline government strategies, consultations, legislation, treaties and joint statements.
Regulatory Proceedings: Documents that are formal filings, comments, protests or decisions made before regulatory bodies.
Tariffs and Rates: Documents that describe utility rate designs, tariffs and EV rate plans.
Utility Programs and Pilots: Documents that describe programs and pilot projects run by utilities or governments.
Standards and Protocols: Documents that establish technical standards, protocols and certification rules.
Research and Reports: Documents that present studies, analyses, market reports and datasets, whoever published them.
News and Updates: Documents that are press releases, announcements, event notices, event agendas, conference pages and trade press coverage.
Other: Documents that fit none of the classes above.

Examples:
Question: What funding programs are available for EV charging in California?
Answer: Funding and Incentives

Question: What did the VGIC argue in its comments on the Rule 21 proceeding?
Answer: Regulatory Proceedings

Question: What are the EV rate plans offered by PG&E?
Answer: Tariffs and Rates

Question: Which standard defines communication between an EV and a charger?
Answer: Standards and Protocols

Question: What does research say about vehicle-to-grid battery degradation?
Answer: Research and Reports

Question: What did the minister announce about nuclear energy?
Answer: News and Updates; Policy and Law

Question: What is the capital of France?
Answer: Other

Return only the class names, separated by semicolons."""

def classify_question(question):
    """The categories the question is about, as a list. Empty if the model's reply matches no class."""
    response = openai_client().chat.completions.create(
        model=ANSWER_MODEL,
        temperature=0,
        messages=[
            {"role": "system", "content": CLASSIFY_QUESTION_PROMPT},
            {"role": "user", "content": f"Question: {question}"},
        ])
    reply = response.choices[0].message.content or ""
    return [part.strip() for part in reply.split(";") if part.strip() in CATEGORIES]


def log_question(session_id, turn, question, rewritten, text, sources):
    """Save one row to dbo.QuestionLog. Never breaks ask() if saving fails."""
    conn = None
    try:
        conn = pyodbc.connect(os.getenv("DATABASE_CONNECTION_STRING"))
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO dbo.QuestionLog "
            "(SessionId, Turn, Question, RewrittenQuestion, Answer, Citations, Model) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            session_id, turn, question, rewritten, text,
            json.dumps(sources, default=str), ANSWER_MODEL)
        conn.commit()
    except Exception as e:
        print(f"Could not log question: {e}")
    finally:
        if conn is not None:
            conn.close()


def ask(
    question,
    history=None,
    session_id=None,
    *,
    suggest_followups=True,
    history_max=None,
):
    """Rewrite question using history, then search, rerank and answer.

    history may be question/answer turns or Streamlit role/content messages.
    Returns (answer text, sources, meta) where meta has rewritten, followups
    (followups empty when suggest_followups is False), and document_types
    (query-classifier DocumentType labels; empty when category filter is off).
    """
    pairs = normalize_history(history, history_max=history_max)
    rewritten = rewrite_question(pairs, question, history_max=history_max)
    year = year_in_question(rewritten)
    chunks = []
    # Capture classifier labels for UI display only; filter path unchanged.
    document_types = []
    if USE_CATEGORY_FILTER:
        document_types = classify_question(rewritten)
        wanted = [c for c in document_types if c != "Other"]
        if wanted:
            chunks = search(rewritten, categories=wanted)
    if len(chunks) < MIN_FILTERED:
        chunks = search(rewritten)
    ranked = rerank(rewritten, chunks, question_year=year)
    if suggest_followups:
        text, sources, followups = answer(
            rewritten, ranked, suggest_followups=True
        )
    else:
        text, sources = answer(rewritten, ranked, suggest_followups=False)
        followups = []
    log_question(session_id, len(pairs) + 1, question, rewritten, text, sources)
    meta = {
        "rewritten": rewritten,
        "followups": followups if suggest_followups else [],
        "document_types": document_types,
    }
    return text, sources, meta


def main():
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

        text, sources, meta = ask(question, history)
        rewritten = meta.get("rewritten") if isinstance(meta, dict) else meta
        print(f"\nRewritten question: {rewritten}")
        print(f"\n{text}")
        if isinstance(meta, dict) and meta.get("followups"):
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
