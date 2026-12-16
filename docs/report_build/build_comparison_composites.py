"""Compose Ask (live Render) vs general chat-model comparison figures."""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")

FIG = ROOT / "report" / "figures"
STORE_MEDIA = Path(
    r"C:\Users\User\AppData\Local\Cursor\AgentStores\cursor_agent_stores"
    r"\bc-3a4704b6-6834-4d68-b832-27f1da5676d3\files\media"
)
STORE_DOCS = Path(
    r"C:\Users\User\AppData\Local\Cursor\AgentStores\cursor_agent_stores"
    r"\bc-3a4704b6-6834-4d68-b832-27f1da5676d3\files\docs\report_build"
)

PAIRS = [
    {
        "id": "q1",
        "ask_png": "ask_live_render_q1.png",
        "out": "ask_vs_general_q1.png",
        "question": (
            "What funding opportunities are available from NorthX for the 2026 "
            "Call for Innovation Capacity and Energy Solutions?"
        ),
        "short": "NorthX 2026 Call funding opportunities",
    },
    {
        "id": "q2",
        "ask_png": "ask_live_render_q2.png",
        "out": "ask_vs_general_q2.png",
        "question": (
            "When does the first application window close for the NorthX / BC Hydro "
            "2026 Call for Innovation: Capacity & Energy Solutions?"
        ),
        "short": "NorthX / BC Hydro 2026 Call deadline",
    },
]


def font(size: int, bold: bool = False):
    path = (
        r"C:\Windows\Fonts\segoeuib.ttf" if bold else r"C:\Windows\Fonts\segoeui.ttf"
    )
    if Path(path).exists():
        return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def wrap(draw, text: str, fnt, max_w: int) -> list[str]:
    words = (text or "").split()
    if not words:
        return [""]
    lines, cur = [], words[0]
    for w in words[1:]:
        trial = f"{cur} {w}"
        if draw.textlength(trial, font=fnt) <= max_w:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines


def general_answer(question: str) -> str:
    client = OpenAI()
    resp = client.chat.completions.create(
        model="gpt-4o-mini",
        temperature=0,
        messages=[
            {
                "role": "system",
                "content": (
                    "You are a general web-style assistant with no private document "
                    "catalogue. Do not invent a precise application deadline if you "
                    "are not certain. Prefer saying when a date is unverified."
                ),
            },
            {"role": "user", "content": question},
        ],
    )
    return (resp.choices[0].message.content or "").strip()


def general_panel(question: str, answer: str, width: int, height: int) -> Image.Image:
    img = Image.new("RGB", (width, height), (252, 250, 247))
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, width, 10], fill=(150, 75, 55))
    pad = 24
    y = 24
    draw.text((pad, y), "General chat model (no TimelyRAG catalogue)", font=font(20, True), fill=(30, 30, 30))
    y += 32
    draw.text((pad, y), "Same question · gpt-4o-mini · no Azure retrieval", font=font(14, True), fill=(150, 75, 55))
    y += 28
    for line in wrap(draw, f"Q: {question}", font(14, True), width - 2 * pad):
        draw.text((pad, y), line, font=font(14, True), fill=(50, 50, 50))
        y += 20
    y += 10
    draw.line([(pad, y), (width - pad, y)], fill=(220, 215, 210), width=1)
    y += 12
    for line in wrap(draw, answer, font(15), width - 2 * pad)[:36]:
        draw.text((pad, y), line, font=font(15), fill=(25, 25, 25))
        y += 22
    y = height - 70
    draw.line([(pad, y), (width - pad, y)], fill=(220, 215, 210), width=1)
    y += 10
    note = (
        "No numbered catalogue citations, edition dates, or Blob-backed source list. "
        "Useful for fluent overview; weaker for auditably dated V2G funding facts."
    )
    for line in wrap(draw, note, font(13), width - 2 * pad):
        draw.text((pad, y), line, font=font(13), fill=(90, 80, 70))
        y += 18
    return img


def crop_ask(path: Path, target_h: int) -> Image.Image:
    im = Image.open(path).convert("RGB")
    # Prefer the main content column (right of sidebar ~280px)
    w, h = im.size
    left = min(300, w // 4)
    im = im.crop((left, 0, w, h))
    # scale to width 720
    tw = 720
    th = int(im.height * tw / im.width)
    im = im.resize((tw, th), Image.Resampling.LANCZOS)
    if im.height > target_h:
        # keep upper chat region
        im = im.crop((0, 0, tw, target_h))
    elif im.height < target_h:
        canvas = Image.new("RGB", (tw, target_h), (255, 255, 255))
        canvas.paste(im, (0, 0))
        im = canvas
    # banner strip
    banner = Image.new("RGB", (tw, 48), (0, 110, 120))
    out = Image.new("RGB", (tw, target_h + 48), (255, 255, 255))
    out.paste(banner, (0, 0))
    draw = ImageDraw.Draw(out)
    draw.text((16, 12), "Live Ask on Render (TimelyRAG + citations)", font=font(18, True), fill=(255, 255, 255))
    out.paste(im, (0, 48))
    return out


def compose(ask_img: Image.Image, gen_img: Image.Image, title: str) -> Image.Image:
    gap = 20
    banner_h = 52
    w = ask_img.width + gen_img.width + gap + 40
    h = max(ask_img.height, gen_img.height) + banner_h + 24
    canvas = Image.new("RGB", (w, h), (240, 242, 244))
    draw = ImageDraw.Draw(canvas)
    draw.text((20, 14), title, font=font(18, True), fill=(20, 30, 40))
    canvas.paste(ask_img, (20, banner_h))
    canvas.paste(gen_img, (20 + ask_img.width + gap, banner_h))
    return canvas


def main() -> None:
    FIG.mkdir(parents=True, exist_ok=True)
    STORE_MEDIA.mkdir(parents=True, exist_ok=True)
    STORE_DOCS.mkdir(parents=True, exist_ok=True)
    meta = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "ask_source": "Live Render Ask UI screenshots (v2g-intelligence-platform-1.onrender.com)",
        "general_source": "OpenAI gpt-4o-mini with no catalogue retrieval (stand-in for free general chat tools)",
        "azure_direct_odbc": "Timed out from report-build host; Ask evidence is live Render, not local ODBC",
        "pairs": [],
    }
    for item in PAIRS:
        ask_path = FIG / item["ask_png"]
        answer = general_answer(item["question"])
        ask_img = crop_ask(ask_path, target_h=780)
        gen_img = general_panel(item["short"], answer, width=720, height=ask_img.height)
        combo = compose(
            ask_img,
            gen_img,
            title=f"Ask vs general tool — {item['short']}",
        )
        out = FIG / item["out"]
        combo.save(out, optimize=True)
        (STORE_MEDIA / item["out"]).write_bytes(out.read_bytes())
        # also copy raw ask shot to store
        (STORE_MEDIA / item["ask_png"]).write_bytes(ask_path.read_bytes())
        meta["pairs"].append(
            {
                "id": item["id"],
                "question": item["question"],
                "ask_figure": item["ask_png"],
                "composite": item["out"],
                "general_preview": answer[:600],
            }
        )
        print("wrote", out)
    meta_path = ROOT / "docs" / "report_build" / "ask_vs_general_meta.json"
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    (STORE_DOCS / "ask_vs_general_meta.json").write_text(
        json.dumps(meta, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
