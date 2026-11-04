"""Retrieve the dbo.Chunks closest to a question by cosine distance over dbo.Embeddings.

- The question is embedded with EMBEDDING_MODEL at EMBEDDING_DIMENSIONS, the same as the stored chunks.
- Distance is VECTOR_DISTANCE('cosine', ...) against dbo.Embeddings.Embedding; smaller is closer.
- Each chunk is joined to its Documents row and to the DocumentVersions row it was cut from.

    python src/rag/retrieval.py "your question"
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
from openai import OpenAI

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
EMBEDDING_MODEL = "text-embedding-3-small"
EMBEDDING_DIMENSIONS = 1536
TOP_K = 50
KEEP = 5
DATE_WEIGHT = 0.2
DATE_WEIGHT_WITH_YEAR = 0.5
RECENCY_DECAY_DAYS = 365
MISSING_RECENCY = 0.5
YEAR_PATTERN = re.compile(r"\b(19|20)\d{2}\b")
CITATION_PATTERN = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")
ANSWER_MODEL = "gpt-4o-mini"
ANSWER_TEMPERATURE = 0.2
# Soft cap matching a template-style messages[] list (user+assistant pairs).
HISTORY_MAX_MESSAGES = 20
FOLLOWUP_RE = re.compile(
    r"^\s*(what|when|where|who|which|how|is|are|can|does|do|will|why|"
    r"tell me|and|also|about)\b|"
    r"\b(it|that|those|this|these|them|the program|the incentive|the grant|"
    r"due date|deadline|eligib|blocker|condition)\b|"
    r"\?$",
    re.I,
)
ANSWER_INSTRUCTIONS = (
    "Answer the question using only the numbered sources provided. "
    "Cite sources inline with their numbers, like [1] or [2]. "
    "Every factual claim must carry a citation; leave out any claim the sources do not support. "
    "Do not use sources that are not relevant to the question. "
    "If the sources do not cover the question, or the region it asks about, say so instead of guessing. "
    "Keep the answer concise. "
    "Do not repeat the same sentence or claim. "
    "When the user asks about funding, programs, incentives, tariffs, or pilots, "
    "format the answer as a Markdown bullet or numbered list with one item per program: "
    "**Name** — short description — [link](url) when a URL appears in the source header. "
    "Do not stuff multiple programs into one paragraph for those list-shaped questions. "
    "When prior conversation turns are provided, treat them as the ongoing chat: "
    "resolve pronouns (it, that program, those incentives) against the last listed "
    "programs or cited documents, and answer follow-ups about due dates, eligibility, "
    "company-condition eligibility, and special policy blockers."
)

SEARCH = f"""
    SELECT TOP (?) c.ChunkId, c.DocumentId, d.Title, d.CanonicalUrl AS URL, v.PublishedAt, c.ChunkText,
           VECTOR_DISTANCE('cosine', e.Embedding, CAST(CAST(? AS NVARCHAR(MAX)) AS VECTOR({EMBEDDING_DIMENSIONS}))) AS Distance
    FROM dbo.Embeddings e
    JOIN dbo.Chunks c ON c.ChunkId = e.ChunkId
    JOIN dbo.Documents d ON d.DocumentId = c.DocumentId
    JOIN dbo.DocumentVersions v ON v.DocumentId = c.DocumentId AND v.Version = c.DocVersion
    ORDER BY Distance"""

load_dotenv(os.path.join(ROOT, ".env"))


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
    date_weight = DATE_WEIGHT_WITH_YEAR if YEAR_PATTERN.search(question) else DATE_WEIGHT
    today = date.today()
    scored = []
    for row in results:
        similarity = 1 - row["Distance"]
        score = (1 - date_weight) * similarity + date_weight * recency(row["PublishedAt"], today)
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


def _history_messages(history):
    """Prior chat turns as OpenAI messages (user/assistant only), like a template messages[].

    Caps at HISTORY_MAX_MESSAGES but trims to a user-start boundary so we do not
    drop a lone assistant reply without its question.
    """
    if not history:
        return []
    cleaned = []
    for turn in history:
        role = (turn.get("role") or "").strip()
        content = (turn.get("content") or "").strip()
        if role not in {"user", "assistant"} or not content:
            continue
        # Keep assistant turns shorter in the prompt to leave room for sources.
        if role == "assistant" and len(content) > 1200:
            content = content[:1197].rstrip() + "…"
        cleaned.append({"role": role, "content": content})
    if len(cleaned) > HISTORY_MAX_MESSAGES:
        cleaned = cleaned[-HISTORY_MAX_MESSAGES:]
        while cleaned and cleaned[0]["role"] != "user":
            cleaned.pop(0)
    return cleaned


def _retrieval_query(question, history=None):
    """Embed/search text: expand short follow-ups with recent chat context."""
    q = (question or "").strip()
    hist = _history_messages(history)
    if not hist:
        return q
    looks_followup = len(q.split()) <= 18 or bool(FOLLOWUP_RE.search(q))
    if not looks_followup:
        return q
    # Last user question + truncated last assistant answer give pronoun targets.
    prior_bits = []
    for turn in hist[-4:]:
        label = "User" if turn["role"] == "user" else "Assistant"
        snippet = turn["content"]
        if turn["role"] == "assistant" and len(snippet) > 400:
            snippet = snippet[:397].rstrip() + "…"
        prior_bits.append(f"{label}: {snippet}")
    return (
        "Conversation so far:\n"
        + "\n".join(prior_bits)
        + f"\nFollow-up question: {q}"
    )


def answer(question, results, history=None):
    """Answer question from the reranked results with ANSWER_MODEL, citing sources by number.
    Returns (answer text, sources), where sources lists only the sources the answer cites, as dicts with
    Number, Title, URL, Excerpt, DocumentId and PublishedDate; Number is renumbered by first
    appearance in the answer, and PublishedDate is left out of a source whose PublishedAt is NULL.
    Optional history is prior user/assistant turns for multi-turn follow-ups."""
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
            "DocumentId": row.get("DocumentId"),
        }
        header = f"[{number}] Title: {row['Title']}"
        if url:
            header += f"\nURL: {url}"
        if date_text:
            source["PublishedDate"] = date_text
            header += f"\nPublished: {date_text}"
        sources.append(source)
        blocks.append(f"{header}\n{row['ChunkText']}")

    prior = _history_messages(history)
    messages = [{"role": "system", "content": ANSWER_INSTRUCTIONS}]
    messages.extend(prior)
    user_body = "Sources:\n\n" + "\n\n".join(blocks) + f"\n\nQuestion: {question}"
    if prior:
        user_body += (
            "\n\n(Use the prior conversation turns above to resolve pronouns "
            "and answer this as a follow-up when relevant.)"
        )
    messages.append({"role": "user", "content": user_body})

    response = openai_client().chat.completions.create(
        model=ANSWER_MODEL,
        temperature=ANSWER_TEMPERATURE,
        messages=messages)
    text = response.choices[0].message.content or ""
    cited = {int(n) for group in CITATION_PATTERN.findall(text) for n in group.split(",")}
    cited_sources = [source for source in sources if source["Number"] in cited]
    return _renumber_by_appearance(text, cited_sources)


def ask(question, history=None):
    """Search, rerank and answer question. Returns (answer text, sources) as answer() does.
    Pass prior chat turns as history=[{role, content}, ...] for multi-turn follow-ups.
    Retrieval query is expanded for short follow-ups; the answer prompt receives the
    full prior messages list (capped)."""
    query = _retrieval_query(question, history)
    return answer(question, rerank(query, search(query)), history=history)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("question", help="the question to answer")
    args = parser.parse_args(argv)

    text, sources = ask(args.question)
    print(text)
    print("\nSources:")
    for source in sources:
        date_text = f" ({source['PublishedDate']})" if "PublishedDate" in source else ""
        print(f"[{source['Number']}] {source['Title']}{date_text}\n    {source['URL']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
