"""Build Ask vs general-LLM comparison figures for the Capstone report.

Uses live Azure Ask when available; labels panels Live vs General (no RAG).
Does not print secrets.
"""
from __future__ import annotations

import json
import os
import textwrap
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
import sys

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")
os.environ.setdefault("V2G_DB_BACKEND", "azure")

OUT_DIR = ROOT / "report" / "figures"
STORE_MEDIA = Path(
    r"C:\Users\User\AppData\Local\Cursor\AgentStores\cursor_agent_stores"
    r"\bc-3a4704b6-6834-4d68-b832-27f1da5676d3\files\media"
)
STORE_DOCS = Path(
    r"C:\Users\User\AppData\Local\Cursor\AgentStores\cursor_agent_stores"
    r"\bc-3a4704b6-6834-4d68-b832-27f1da5676d3\files\docs\report_build"
)
META_PATH = ROOT / "docs" / "report_build" / "ask_vs_general_meta.json"

QUESTIONS = [
    {
        "id": "q1",
        "question": (
            "What funding or incentive programs support vehicle-to-grid or "
            "bidirectional EV charging in British Columbia or Canada, and what "
            "deadlines or eligibility notes appear in the sources?"
        ),
        "short": "V2G / bidirectional funding in BC or Canada",
    },
    {
        "id": "q2",
        "question": (
            "When is the deadline for the NorthX Emissions Reduction Fund or "
            "related NorthX climate-tech funding call, according to the "
            "published program materials?"
        ),
        "short": "NorthX funding deadline",
    },
]


def _font(size: int, bold: bool = False):
    candidates = [
        r"C:\Windows\Fonts\segoeuib.ttf" if bold else r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\arialbd.ttf" if bold else r"C:\Windows\Fonts\arial.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def wrap(draw, text: str, font, max_width: int) -> list[str]:
    words = (text or "").replace("\r", "").split()
    if not words:
        return [""]
    lines: list[str] = []
    cur = words[0]
    for w in words[1:]:
        trial = f"{cur} {w}"
        if draw.textlength(trial, font=font) <= max_width:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines


def run_ask(question: str) -> dict:
    from src.rag.retrieval import ask

    text, sources, meta = ask(
        question, history=None, session_id=None, suggest_followups=False
    )
    return {
        "answer": text or "",
        "citations": sources or [],
        "meta": meta if isinstance(meta, dict) else {},
    }


def run_general(question: str) -> dict:
    client = OpenAI()
    prompt = (
        "Answer as a general assistant with no access to a private document "
        "catalogue. Do not invent precise program deadlines if unsure. "
        "If you lack a citable public source, say so.\n\n"
        f"Question: {question}"
    )
    resp = client.chat.completions.create(
        model="gpt-4o-mini",
        temperature=0,
        messages=[{"role": "user", "content": prompt}],
    )
    text = resp.choices[0].message.content or ""
    return {"answer": text, "citations": [], "model": "gpt-4o-mini (no RAG)"}


def format_citations(citations) -> str:
    if not citations:
        return "(no numbered catalogue citations returned)"
    lines = []
    for c in citations[:6]:
        if isinstance(c, dict):
            num = c.get("Number") or c.get("number") or "?"
            title = c.get("Title") or c.get("title") or "source"
            url = c.get("URL") or c.get("url") or ""
            published = c.get("PublishedDate") or c.get("PublishedAt") or ""
            bit = f"[{num}] {title}"
            if published:
                bit += f" | {published}"
            if url:
                bit += f" | {str(url)[:70]}"
            lines.append(bit)
        else:
            lines.append(str(c)[:120])
    return "\n".join(lines)


def panel_image(
    *,
    title: str,
    subtitle: str,
    question: str,
    answer: str,
    footer: str,
    width: int = 900,
    accent: tuple[int, int, int],
) -> Image.Image:
    pad = 28
    title_f = _font(22, bold=True)
    sub_f = _font(14, bold=True)
    body_f = _font(15)
    small_f = _font(13)
    q_f = _font(14, bold=True)

    # provisional height via measuring
    tmp = Image.new("RGB", (width, 200), "white")
    d0 = ImageDraw.Draw(tmp)
    q_lines = wrap(d0, f"Q: {question}", q_f, width - 2 * pad)
    a_lines = wrap(d0, answer, body_f, width - 2 * pad)
    f_lines = []
    for block in footer.split("\n"):
        f_lines.extend(wrap(d0, block, small_f, width - 2 * pad) or [""])

    line_h = 22
    height = (
        pad
        + 36
        + 24
        + 16
        + len(q_lines) * 20
        + 16
        + min(len(a_lines), 28) * line_h
        + 20
        + min(len(f_lines), 12) * 18
        + pad
        + 40
    )
    height = max(height, 520)
    img = Image.new("RGB", (width, height), (252, 252, 251))
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, width, 8], fill=accent)
    y = pad
    draw.text((pad, y), title, font=title_f, fill=(20, 30, 40))
    y += 32
    draw.text((pad, y), subtitle, font=sub_f, fill=accent)
    y += 28
    for line in q_lines:
        draw.text((pad, y), line, font=q_f, fill=(40, 50, 60))
        y += 20
    y += 10
    draw.line([(pad, y), (width - pad, y)], fill=(220, 220, 220), width=1)
    y += 12
    for line in a_lines[:28]:
        draw.text((pad, y), line, font=body_f, fill=(30, 30, 30))
        y += line_h
    if len(a_lines) > 28:
        draw.text((pad, y), "…", font=body_f, fill=(100, 100, 100))
        y += line_h
    y += 10
    draw.line([(pad, y), (width - pad, y)], fill=(220, 220, 220), width=1)
    y += 10
    for line in f_lines[:12]:
        draw.text((pad, y), line, font=small_f, fill=(70, 80, 90))
        y += 18
    return img


def side_by_side(left: Image.Image, right: Image.Image, banner: str) -> Image.Image:
    gap = 24
    banner_h = 56
    w = left.width + right.width + gap + 40
    h = max(left.height, right.height) + banner_h + 30
    canvas = Image.new("RGB", (w, h), (245, 247, 248))
    draw = ImageDraw.Draw(canvas)
    draw.text((20, 16), banner, font=_font(20, bold=True), fill=(20, 30, 40))
    canvas.paste(left, (20, banner_h))
    canvas.paste(right, (20 + left.width + gap, banner_h))
    return canvas


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    STORE_MEDIA.mkdir(parents=True, exist_ok=True)
    STORE_DOCS.mkdir(parents=True, exist_ok=True)

    meta = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "ask_path": "live Azure via src.rag.retrieval.ask",
        "general_path": "OpenAI gpt-4o-mini with no catalogue retrieval",
        "questions": [],
        "errors": [],
    }

    for qi, item in enumerate(QUESTIONS, 1):
        q = item["question"]
        print(f"Running {item['id']}…")
        try:
            ask_out = run_ask(q)
            ask_live = True
        except Exception as exc:  # noqa: BLE001
            ask_live = False
            ask_out = {
                "answer": (
                    f"[Ask unavailable in this build environment: {type(exc).__name__}. "
                    "Figure uses a placeholder note only.]"
                ),
                "citations": [],
            }
            meta["errors"].append({"id": item["id"], "ask": str(exc)[:300]})
            print("ASK_FAIL", exc)

        try:
            gen_out = run_general(q)
        except Exception as exc:  # noqa: BLE001
            gen_out = {
                "answer": f"[General model call failed: {type(exc).__name__}]",
                "citations": [],
                "model": "gpt-4o-mini (no RAG)",
            }
            meta["errors"].append({"id": item["id"], "general": str(exc)[:300]})
            print("GEN_FAIL", exc)

        cite_txt = format_citations(ask_out.get("citations"))
        ask_footer = (
            f"Mode: {'LIVE Azure TimelyRAG Ask' if ask_live else 'UNAVAILABLE / noted'}\n"
            f"Catalogue citations:\n{cite_txt}"
        )
        gen_footer = (
            f"Mode: General chat model, no private catalogue\n"
            f"Model: {gen_out.get('model', 'gpt-4o-mini')}\n"
            "No TimelyRAG edition or Blob-backed source list attached."
        )

        left = panel_image(
            title="Platform Ask (TimelyRAG)",
            subtitle="Cited passages from the approved Azure catalogue",
            question=item["short"],
            answer=str(ask_out.get("answer") or ""),
            footer=ask_footer,
            accent=(0, 110, 120),
        )
        right = panel_image(
            title="General tool (no RAG catalogue)",
            subtitle="Same question to a free-tier-style chat model",
            question=item["short"],
            answer=str(gen_out.get("answer") or ""),
            footer=gen_footer,
            accent=(140, 70, 50),
        )
        combo = side_by_side(
            left,
            right,
            banner=f"Figure comparison {qi}: {item['short']}",
        )
        name = f"ask_vs_general_{item['id']}.png"
        out = OUT_DIR / name
        combo.save(out, optimize=True)
        (STORE_MEDIA / name).write_bytes(out.read_bytes())
        print("wrote", out)

        meta["questions"].append(
            {
                "id": item["id"],
                "short": item["short"],
                "question": q,
                "ask_live": ask_live,
                "ask_answer_preview": str(ask_out.get("answer") or "")[:500],
                "ask_citation_count": len(ask_out.get("citations") or []),
                "general_preview": str(gen_out.get("answer") or "")[:500],
                "figure": str(out.relative_to(ROOT)).replace("\\", "/"),
            }
        )

    META_PATH.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    (STORE_DOCS / "ask_vs_general_meta.json").write_text(
        json.dumps(meta, indent=2), encoding="utf-8"
    )
    print("meta", META_PATH)


if __name__ == "__main__":
    main()
