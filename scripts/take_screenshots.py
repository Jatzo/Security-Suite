# SPDX-License-Identifier: GPL-3.0-only
# Additional terms apply under GPLv3 section 7: see NOTICE.md.
"""Capture the README screenshots from a demo database with headless Microsoft Edge.

    python scripts/make_demo_db.py --db .uitest/demo.db
    python scripts/take_screenshots.py --db .uitest/demo.db

Runs the app on a copy of the demo database, sets up a few live states (a question with its feedback,
a performance-based question, a mock exam in progress) and writes PNGs to docs/screenshots/.
"""
from __future__ import annotations

import argparse
import json
import random
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EDGE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
WIDE = (1280, 860)
PHONE = (500, 980)  # headless Edge will not render narrower than about 500 px


def api(base: str, path: str, body: dict | None = None) -> dict:
    data = None if body is None else json.dumps(body).encode()
    headers = {"Content-Type": "application/json", "X-Tutor-Request": "1"} if body is not None else {}
    request = urllib.request.Request(base + path, data=data, headers=headers, method="POST" if body is not None else "GET")
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read())


def questions() -> dict[str, dict]:
    bank = {}
    for path in (ROOT / "data" / "questions").glob("*.json"):
        for q in json.loads(path.read_text(encoding="utf-8"))["questions"]:
            bank[q["id"]] = q
    return bank


def wrong_answer(question: dict, rng: random.Random) -> dict:
    wrong = [o["key"] for o in question["options"] if not o["correct"]]
    if question["type"] == "single":
        return {"choice": rng.choice(wrong)}
    right = [o["key"] for o in question["options"] if o["correct"]]
    return {"choices": right[:-1] + [wrong[0]]}


def shoot(browser: Path, url: str, out: Path, size: tuple[int, int], dark: bool = False) -> None:
    with tempfile.TemporaryDirectory() as profile:
        args = [str(browser), "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
                f"--user-data-dir={profile}", f"--window-size={size[0]},{size[1]}", "--virtual-time-budget=6000",
                f"--screenshot={out}", url]
        # Headless Edge follows the Windows theme unless told otherwise: 0 is dark, 1 is light.
        args.insert(1, f"--blink-settings=preferredColorScheme={0 if dark else 1}")
        subprocess.run(args, check=True, capture_output=True, timeout=120)
    print("captured", out.name)


def main() -> int:
    parser = argparse.ArgumentParser(description="Capture README screenshots.")
    parser.add_argument("--db", required=True, help="demo database from scripts/make_demo_db.py")
    parser.add_argument("--port", type=int, default=8704)
    parser.add_argument("--browser", default=str(EDGE))
    parser.add_argument("--out", default=str(ROOT / "docs" / "screenshots"))
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    browser = Path(args.browser)
    work = Path(tempfile.mkdtemp()) / "progress.db"
    shutil.copy2(args.db, work)
    base = f"http://127.0.0.1:{args.port}"
    server = subprocess.Popen([sys.executable, str(ROOT / "app.py"), "--port", str(args.port), "--db", str(work)],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):
            try:
                api(base, "/api/dashboard")
                break
            except OSError:
                time.sleep(0.5)
        rng = random.Random(3)
        bank = questions()
        views = [
            ("dashboard", "#/dashboard", WIDE, False),
            ("dashboard-dark", "#/dashboard", WIDE, True),
            ("plan", "#/plan/top", (1280, 1100), False),
            ("curriculum", "#/curriculum", WIDE, False),
            ("lesson", "#/lesson/L1.4b/4", WIDE, False),
            ("progress", "#/analytics", WIDE, False),
            ("revision", "#/revision", WIDE, False),
            ("dashboard-phone", "#/dashboard", PHONE, False),
        ]
        mocks = [s for s in api(base, "/api/sessions?kind=mock") if s["status"] == "completed"]
        if mocks:
            views.append(("mock-results", f"#/results/{mocks[0]['id']}", WIDE, False))
        for name, route, size, dark in views:
            shoot(browser, base + "/" + route, out / f"{name}.png", size, dark)

        sid = api(base, "/api/sessions", {"kind": "practice", "objectives": ["2.4"], "n": 5})["session_id"]
        state = api(base, f"/api/sessions/{sid}")
        while bank[state["current"]["question"]["id"]]["type"] not in ("single", "multi"):
            sid = api(base, "/api/sessions", {"kind": "practice", "objectives": ["2.4"], "n": 5})["session_id"]
            state = api(base, f"/api/sessions/{sid}")
        question = bank[state["current"]["question"]["id"]]
        api(base, f"/api/sessions/{sid}/answer", {"question_id": question["id"], "response": wrong_answer(question, rng),
                                                   "confidence": 3, "time_taken_sec": 48})
        shoot(browser, f"{base}/#/session/{sid}", out / "feedback.png", (1280, 1400))

        sid = api(base, "/api/sessions", {"kind": "pbq_practice"})["session_id"]
        shoot(browser, f"{base}/#/session/{sid}", out / "pbq.png", (1280, 1000))

        api(base, f"/api/sessions/{sid}/abandon", {})
        sid = api(base, "/api/sessions", {"kind": "mock", "length": "full"})["session_id"]
        for _ in range(7):
            state = api(base, f"/api/sessions/{sid}")
            question = bank[state["current"]["question"]["id"]]
            if question["type"] in ("single", "multi"):
                right = [o["key"] for o in question["options"] if o["correct"]]
                body = {"choice": right[0]} if question["type"] == "single" else {"choices": right}
                api(base, f"/api/sessions/{sid}/answer", {"question_id": question["id"], "response": body, "confidence": 2})
            else:
                api(base, f"/api/sessions/{sid}/goto", {"index": state["current"]["index"] + 1})
        api(base, f"/api/sessions/{sid}/flag", {"index": 2})
        shoot(browser, f"{base}/#/session/{sid}", out / "mock.png", WIDE)
    finally:
        server.terminate()
        server.wait(timeout=20)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
