# SPDX-License-Identifier: GPL-3.0-only
# Additional terms apply under GPLv3 section 7: see NOTICE.md.
"""Build a demo progress database for screenshots and trying the app out.

    python scripts/make_demo_db.py --db demo/progress.db

It simulates a learner working through the first 23 days of a 30-day course, ending yesterday: the
diagnostic, every planned lesson with its checks, daily quizzes, reviews, domain assessments and the
first mock exam, with accuracy rising from about 60% to 85%. The result is deterministic and contains no
personal data. It never touches progress/progress.db unless you point --db at it, and refuses to
overwrite an existing file.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tutor import db as dbm  # noqa: E402
from tutor.content import load_all  # noqa: E402
from tutor.engine import Tutor, TutorError  # noqa: E402

COURSE_DAYS = 30
DAYS_DONE = 23


class Clock:
    """A clock the simulation can move forward one study day at a time."""

    def __init__(self, today: date):
        self.today = today

    def __call__(self) -> date:
        return self.today


def response(tutor: Tutor, session_id: int, question: dict, right: bool, rng: random.Random) -> dict:
    """A right or plausibly wrong answer to any question type."""
    if question["type"] == "single":
        options = [o for o in question["options"] if o["correct"] == right]
        return {"choice": rng.choice(options)["key"]}
    if question["type"] == "multi":
        correct = [o["key"] for o in question["options"] if o["correct"]]
        if right:
            return {"choices": correct}
        wrong = [o["key"] for o in question["options"] if not o["correct"]]
        return {"choices": correct[:-1] + [rng.choice(wrong)]}
    items = json.loads(tutor._session(session_id)["items_json"])
    item = next(i for i in items if i["qid"] == question["id"])
    if question["type"] == "pbq_match":
        answers = {}
        for index, pair in enumerate(question["pairs"]):
            ok = right or rng.random() < 0.6
            answers[item["pair_tokens"][index]] = pair["answer"] if ok else rng.choice(
                [c for c in question["categories"] if c != pair["answer"]])
        return {"answers": answers}
    order = list(item["step_tokens"])
    if not right:
        order[0], order[1] = order[1], order[0]
    return {"order": order}


def run(tutor: Tutor, session_id: int, accuracy: float, rng: random.Random) -> dict:
    while True:
        state = tutor.session_state(session_id)
        if state["status"] != "active":
            return state
        question = tutor.b.questions_by_id[state["current"]["question"]["id"]]
        right = rng.random() < accuracy
        confidence = 3 if right and rng.random() < 0.7 else (2 if rng.random() < 0.7 else 1)
        tutor.submit_answer(session_id, question["id"], response(tutor, session_id, question, right, rng),
                            confidence, rng.randint(25, 95))
        if state["feedback"] == "deferred":
            if state["current"]["index"] + 1 >= state["total"]:
                return tutor.finish_session(session_id)
        else:
            tutor.advance(session_id)


def build(db_path: Path, today: date, seed: int = 7) -> None:
    rng = random.Random(seed)
    start = today - timedelta(days=DAYS_DONE)
    clock = Clock(start)
    conn, _ = dbm.open_database(db_path)
    tutor = Tutor(conn, load_all(), clock=clock, seed=seed)
    tutor.update_settings((start + timedelta(days=COURSE_DAYS)).isoformat(), 120, 6, start.isoformat())
    run(tutor, tutor.start_diagnostic(), 0.55, rng)
    for day in range(DAYS_DONE):
        clock.today = start + timedelta(days=day)
        accuracy = min(0.86, 0.6 + day * 0.012)
        for activity in tutor.today_day()["activities"]:
            kind, ref = activity["kind"], activity["ref"]
            try:
                if kind == "review" and tutor.due_topics():
                    run(tutor, tutor.start_review(), accuracy, rng)
                elif kind == "lesson":
                    view = tutor.open_lesson(ref)
                    for index in range(len(view["sections"])):
                        tutor.record_section(ref, index, rng.randint(240, 600))
                    run(tutor, tutor.start_lesson_session(ref, "knowledge_check"), accuracy, rng)
                    run(tutor, tutor.start_lesson_session(ref, "lesson_test"), accuracy - 0.05, rng)
                    if rng.random() < 0.5:
                        tutor.explain_prompt(ref, 0, "In my own words: the control is chosen for what it does "
                                                     "in the scenario, not for the technology involved.")
                elif kind == "daily_quiz":
                    run(tutor, tutor.start_daily_quiz(), accuracy, rng)
                elif kind == "domain_quiz":
                    run(tutor, tutor.start_domain_quiz(ref), accuracy, rng)
                elif kind == "cumulative_quiz":
                    run(tutor, tutor.start_cumulative(), accuracy, rng)
                elif kind == "mock":
                    mock = run(tutor, tutor.start_mock("full"), accuracy, rng)
                    tutor.mark_mock_reviewed(mock["id"])
                elif kind == "remediation":
                    run(tutor, tutor.start_remediation(), accuracy, rng)
                elif kind == "pbq_practice":
                    run(tutor, tutor.start_pbq_practice(), accuracy, rng)
            except TutorError:
                continue
    conn.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Build a demo progress database.")
    parser.add_argument("--db", required=True, help="where to write the demo database")
    parser.add_argument("--today", help="the date the demo should end on (YYYY-MM-DD), default today")
    args = parser.parse_args()
    target = Path(args.db).resolve()
    if target == (ROOT / "progress" / "progress.db").resolve() or target.exists():
        print("Refusing to overwrite an existing database. Choose a new path.")
        return 1
    build(target, date.fromisoformat(args.today) if args.today else date.today())
    print(f"Demo database written to {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
