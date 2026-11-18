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
YEAR_PATTERN = re.compile(r"\b(19|20)\d{2}\b")
CITATION_PATTERN = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")
ANSWER_MODEL = "gpt-4o-mini"
ANSWER_TEMPERATURE = 0.2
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


def search(question, top_k=TOP_K):
    """The top_k chunks closest to question, closest first, as dicts with ChunkId, DocumentId, Title,
    URL, PublishedAt, ChunkText and Distance."""
    conn_str = os.getenv("DATABASE_CONNECTION_STRING")
    if not conn_str:
        sys.exit("DATABASE_CONNECTION_STRING is not set in .env")
    vector = embed_question(question)

    conn = None
    try:
        conn = pyodbc.connect(conn_str)
        cur = conn.cursor()
        cur.execute(SEARCH, top_k, json.dumps(vector))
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


def rerank(question, results, keep=KEEP):
    """The top keep results by score, best first, each a copy of its dict with Score added.
    Score = (1 - date_weight) * similarity + date_weight * recency, where similarity is 1 - Distance and
    date_weight is DATE_WEIGHT_WITH_YEAR if question contains a four-digit year, else DATE_WEIGHT."""
    year_match = YEAR_PATTERN.search(question)
    question_year = int(year_match.group(0)) if year_match else None
    date_weight = DATE_WEIGHT_WITH_YEAR if year_match else DATE_WEIGHT
    today = date.today()
    scored = []
    for row in results:
        similarity = 1 - row["Distance"]
        if question_year is None:
            date_score = recency(row["PublishedAt"], today)
        else:
            valid_from, valid_to = row.get("ValidFrom"), row.get("ValidTo")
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
    seen = set()
    best_per_document = []
    for row in scored:
        if row["DocumentId"] not in seen:
            seen.add(row["DocumentId"])
            best_per_document.append(row)
    return best_per_document[:keep]


def published_date(published_at):
    """published_at as YYYY-MM-DD, or None when it is NULL."""
    if published_at is None:
        return None
    return published_at.date().isoformat() if isinstance(published_at, datetime) else published_at.isoformat()


def answer(question, results):
    """Answer question from the reranked results with ANSWER_MODEL, citing sources by number.
    Returns (answer text, sources), where sources lists only the sources the answer cites, as dicts with
    Number, Title, URL and PublishedDate; Number is the number used in the answer, and PublishedDate is
    left out of a source whose PublishedAt is NULL."""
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

    response = openai_client().chat.completions.create(
        model=ANSWER_MODEL,
        temperature=ANSWER_TEMPERATURE,
        messages=[
            {"role": "system", "content": ANSWER_INSTRUCTIONS},
            {"role": "user", "content": "Sources:\n\n" + "\n\n".join(blocks) + f"\n\nQuestion: {question}"},
        ])
    text = response.choices[0].message.content
    return renumber_citations(text, sources)


def renumber_citations(text, sources):
    """Renumber the cited sources 1, 2, 3 in order of first appearance in text and rewrite the inline
    citations to match. Returns (new text, cited sources with their new Number). Citations that do not
    match any source are removed."""
    by_number = {source["Number"]: source for source in sources}
    new_numbers = {}
    for group in CITATION_PATTERN.findall(text):
        for n in (int(part) for part in group.split(",")):
            if n in by_number and n not in new_numbers:
                new_numbers[n] = len(new_numbers) + 1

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
    new_sources = [{**by_number[old], "Number": new} for old, new in new_numbers.items()]
    return new_text, new_sources


def rewrite_question(history, question):
    """question as one standalone question. Returns question unchanged when history is empty; otherwise
    asks ANSWER_MODEL to rewrite it using the last HISTORY_TURNS turns of history, a list of dicts with
    question and answer."""
    if not history:
        return question
    turns = "\n\n".join(
        f"User: {turn['question']}\nAssistant: {turn['answer']}" for turn in history[-HISTORY_TURNS:])
    response = openai_client().chat.completions.create(
        model=ANSWER_MODEL,
        temperature=0,
        messages=[
            {"role": "system", "content": REWRITE_INSTRUCTIONS},
            {"role": "user", "content": f"History:\n\n{turns}\n\nNew question: {question}"},
        ])
    return (response.choices[0].message.content or "").strip() or question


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


def ask(question, history=None, session_id=None):
    """Rewrite question using history (a list of dicts with question and answer), then search, rerank and
    answer the rewritten question. Logs the turn. Returns (answer text, sources, rewritten question)."""
    history = history or []
    rewritten = rewrite_question(history, question)
    text, sources = answer(rewritten, rerank(rewritten, search(rewritten)))
    log_question(session_id, len(history) + 1, question, rewritten, text, sources)
    return text, sources, rewritten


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

        text, sources, rewritten = ask(question, history)
        print(f"\nRewritten question: {rewritten}")
        print(f"\n{text}")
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
