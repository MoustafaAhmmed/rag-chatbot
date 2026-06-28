"""
Records a silent screen-capture style demo of the RAG app:
  1. opens the web UI
  2. uploads a test document
  3. waits for it to be processed
  4. asks a question in Arabic
  5. waits for the answer + sources
Saves a .webm video and step screenshots.

Run:  venv\Scripts\python.exe record_demo.py
"""
import os
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

APP_URL   = os.getenv("APP_URL", "http://127.0.0.1:8000")
TEST_FILE = os.getenv("TEST_FILE")
OUT_DIR   = Path(os.getenv("OUT_DIR", "demo_out"))
QUESTION  = os.getenv(
    "QUESTION",
    "ما هي القيمة المقبولة لاختبار هبوط الخرسانة؟ وما نسبة الدمك المطلوبة في اختبار بروكتور؟",
)

OUT_DIR.mkdir(parents=True, exist_ok=True)
SHOTS = OUT_DIR / "screenshots"
SHOTS.mkdir(parents=True, exist_ok=True)

if not TEST_FILE or not Path(TEST_FILE).exists():
    print(f"TEST_FILE not found: {TEST_FILE}", file=sys.stderr)
    sys.exit(1)


def shot(page, name):
    page.screenshot(path=str(SHOTS / name))
    print(f"  screenshot -> {name}")


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            viewport={"width": 1280, "height": 800},
            record_video_dir=str(OUT_DIR),
            record_video_size={"width": 1280, "height": 800},
        )
        page = context.new_page()

        print("1. opening app ...")
        page.goto(APP_URL, wait_until="networkidle")
        page.wait_for_selector(".welcome", timeout=15000)
        time.sleep(2)
        shot(page, "01_home.png")

        print("2. selecting file ...")
        page.set_input_files("#file-input", TEST_FILE)
        page.wait_for_selector("#upload-btn", state="visible", timeout=10000)
        time.sleep(1.5)
        shot(page, "02_file_selected.png")

        print("3. uploading + embedding ...")
        page.click("#upload-btn")
        # wait for the document to appear in the loaded-docs list
        page.wait_for_selector(".doc-item", timeout=180000)
        time.sleep(2)
        shot(page, "03_uploaded.png")

        print("4. asking question ...")
        page.fill("#question-input", QUESTION)
        time.sleep(1)
        shot(page, "04_question_typed.png")
        page.click("#send-btn")

        # typing indicator appears, then is removed when the answer arrives
        try:
            page.wait_for_selector("#typing-msg", timeout=10000)
        except Exception:
            pass
        print("5. waiting for answer (LLM generating) ...")
        page.wait_for_selector("#typing-msg", state="detached", timeout=300000)
        # make sure a bot bubble exists
        page.wait_for_selector(".msg.bot .bubble", timeout=10000)
        time.sleep(4)
        shot(page, "05_answer.png")

        # scroll the answer fully into view and linger so it reads well on video
        page.eval_on_selector("#messages", "el => el.scrollTop = el.scrollHeight")
        time.sleep(4)
        shot(page, "06_answer_full.png")

        print("6. closing (saving video) ...")
        page.close()
        context.close()
        browser.close()

    # report the saved video file
    vids = sorted(OUT_DIR.glob("*.webm"))
    if vids:
        print("VIDEO:", vids[-1].resolve())
    else:
        print("No video produced", file=sys.stderr)


if __name__ == "__main__":
    main()
