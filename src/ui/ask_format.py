"""Post-process Ask answers: dedupe, citation renumber, list-intent helpers."""

from __future__ import annotations

import re
from typing import Any

_CITATION = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")
_WHITESPACE = re.compile(r"\s+")
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")

_LIST_INTENT = re.compile(
    r"\b("
    r"funding|fund|incentive|incentives|grant|grants|rebate|rebates|"
    r"program|programmes|programs|pilot|pilots|tariff|tariffs|"
    r"which\s+programs?|what\s+funding|list\s+of"
    r")\b",
    re.I,
)


def looks_like_list_intent(question: str) -> bool:
    return bool(_LIST_INTENT.search(question or ""))


def _norm_line(text: str) -> str:
    return _WHITESPACE.sub(" ", (text or "").strip().lower())


def dedupe_answer_text(text: str) -> str:
    """Collapse consecutive duplicate paragraphs/sentences; drop near-duplicate lines."""
    if not text:
        return text

    paragraphs = re.split(r"\n\s*\n", text.strip())
    kept_paras: list[str] = []
    seen_para: set[str] = set()
    for para in paragraphs:
        lines = [ln for ln in para.splitlines() if ln.strip()]
        if not lines:
            continue
        # Deduplicate lines within the paragraph
        kept_lines: list[str] = []
        prev_norm = ""
        seen_line: set[str] = set()
        for line in lines:
            n = _norm_line(line)
            if not n or n == prev_norm or n in seen_line:
                continue
            seen_line.add(n)
            kept_lines.append(line.rstrip())
            prev_norm = n
        if not kept_lines:
            continue
        # Sentence-level collapse for prose paragraphs (skip list markers)
        if not any(ln.lstrip().startswith(("-", "*", "•")) or re.match(r"^\d+[.)]\s", ln.lstrip()) for ln in kept_lines):
            joined = " ".join(kept_lines)
            sentences = _SENTENCE_SPLIT.split(joined)
            uniq_sents: list[str] = []
            seen_sent: set[str] = set()
            prev_s = ""
            for sent in sentences:
                sn = _norm_line(sent)
                if not sn or sn == prev_s or sn in seen_sent:
                    continue
                seen_sent.add(sn)
                uniq_sents.append(sent.strip())
                prev_s = sn
            para_text = " ".join(uniq_sents)
        else:
            para_text = "\n".join(kept_lines)

        pn = _norm_line(para_text)
        if not pn or pn in seen_para:
            continue
        # Near-duplicate: very high overlap with last kept paragraph
        if kept_paras and _near_dup(pn, _norm_line(kept_paras[-1])):
            continue
        seen_para.add(pn)
        kept_paras.append(para_text)

    return "\n\n".join(kept_paras)


def _near_dup(a: str, b: str, threshold: float = 0.92) -> bool:
    if not a or not b:
        return False
    if a == b:
        return True
    # Token Jaccard for short near-copies
    ta, tb = set(a.split()), set(b.split())
    if not ta or not tb:
        return False
    inter = len(ta & tb)
    union = len(ta | tb)
    return (inter / union) >= threshold and abs(len(a) - len(b)) < max(40, 0.2 * max(len(a), len(b)))


def renumber_citations_by_appearance(
    text: str,
    sources: list[dict[str, Any]],
    *,
    number_key: str = "Number",
) -> tuple[str, list[dict[str, Any]]]:
    """Remap [n] by first appearance in the answer; rebuild sources as [1]…[k]."""
    if not text:
        return text, list(sources or [])

    by_old: dict[int, dict[str, Any]] = {}
    for src in sources or []:
        raw = src.get(number_key, src.get("cite_n"))
        try:
            by_old[int(raw)] = dict(src)
        except (TypeError, ValueError):
            continue

    order: list[int] = []
    seen: set[int] = set()

    def _collect(match: re.Match[str]) -> str:
        for part in match.group(1).split(","):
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
        return match.group(0)

    _CITATION.sub(_collect, text)
    if not order:
        # Keep cited sources in retrieval order, renumber 1..k
        remapped = []
        for i, src in enumerate(sources or [], start=1):
            row = dict(src)
            row[number_key] = i
            row["cite_n"] = i
            remapped.append(row)
        return text, remapped

    old_to_new = {old: i for i, old in enumerate(order, start=1)}

    def _replace(match: re.Match[str]) -> str:
        nums: list[str] = []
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

    new_text = _CITATION.sub(_replace, text)
    remapped: list[dict[str, Any]] = []
    for old in order:
        src = by_old.get(old)
        if src is None:
            src = {number_key: old, "Title": f"Source [{old}]", "URL": ""}
        row = dict(src)
        new_n = old_to_new[old]
        row[number_key] = new_n
        row["cite_n"] = new_n
        remapped.append(row)
    return new_text, remapped


def source_url(src: dict[str, Any]) -> str:
    """Best-effort URL/PDF href from chunk / UI source metadata."""
    for key in (
        "canonical_url",
        "URL",
        "url",
        "source_url",
        "document_url",
        "pdf_url",
        "PdfUrl",
    ):
        val = src.get(key)
        if val and str(val).strip():
            return str(val).strip()
    return ""


def enrich_list_links(answer: str, sources: list[dict[str, Any]]) -> str:
    """If list items lack links, append the first unused citation URL as Markdown."""
    if not answer or not sources:
        return answer
    urls = [source_url(s) for s in sources if source_url(s)]
    if not urls:
        return answer

    lines = answer.splitlines()
    out: list[str] = []
    url_i = 0
    link_re = re.compile(r"\[.+?\]\(.+?\)|https?://\S+", re.I)
    item_re = re.compile(r"^(\s*(?:[-*•]|\d+[.)])\s+)(.+)$")
    for line in lines:
        m = item_re.match(line)
        if m and not link_re.search(line) and url_i < len(urls):
            url = urls[url_i]
            url_i += 1
            out.append(f"{m.group(1)}{m.group(2).rstrip()} — [link]({url})")
        else:
            out.append(line)
    return "\n".join(out)
