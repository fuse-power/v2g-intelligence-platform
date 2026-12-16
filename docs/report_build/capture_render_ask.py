"""Capture Streamlit Ask screenshots from the live Render deploy."""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "report" / "figures"
STORE = Path(
    r"C:\Users\User\AppData\Local\Cursor\AgentStores\cursor_agent_stores"
    r"\bc-3a4704b6-6834-4d68-b832-27f1da5676d3\files\media"
)
URL = "https://v2g-intelligence-platform-1.onrender.com/Ask"
QUESTIONS = [
    (
        "q1",
        "What funding opportunities are available from NorthX for the 2026 Call for Innovation Capacity and Energy Solutions?",
    ),
    (
        "q2",
        "When does the first application window close for the NorthX / BC Hydro 2026 Call for Innovation: Capacity & Energy Solutions?",
    ),
]


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    STORE.mkdir(parents=True, exist_ok=True)
    meta = {"url": URL, "captured_at_utc": datetime.now(timezone.utc).isoformat(), "shots": []}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        page.set_default_timeout(180_000)
        print("goto", URL)
        page.goto(URL, wait_until="domcontentloaded")
        # Streamlit boot
        page.wait_for_timeout(8000)
        # dismiss possible running/spinner
        for qid, question in QUESTIONS:
            print("ask", qid)
            # chat input: Streamlit uses textarea or contenteditable
            box = page.locator("textarea").last
            if box.count() == 0:
                box = page.get_by_role("textbox").last
            box.click()
            box.fill(question)
            box.press("Enter")
            # wait for assistant response - look for Sources or citation markers
            page.wait_for_timeout(45000)
            # extra wait if still running
            for _ in range(24):
                if page.locator("text=Running").count() == 0:
                    break
                page.wait_for_timeout(5000)
            path = OUT / f"ask_live_render_{qid}.png"
            page.screenshot(path=str(path), full_page=True)
            (STORE / path.name).write_bytes(path.read_bytes())
            meta["shots"].append({"id": qid, "question": question, "path": str(path)})
            print("wrote", path)
            # new chat if button exists
            for label in ("New chat", "Clear", "Reset"):
                btn = page.get_by_role("button", name=label)
                if btn.count():
                    try:
                        btn.first.click()
                        page.wait_for_timeout(2000)
                        break
                    except Exception:
                        pass
        browser.close()
    meta_path = ROOT / "docs" / "report_build" / "ask_render_capture_meta.json"
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print("meta", meta_path)


if __name__ == "__main__":
    main()
