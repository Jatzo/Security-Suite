# SPDX-License-Identifier: GPL-3.0-only
# Additional terms apply under GPLv3 section 7: see NOTICE.md.
"""Shared fixtures: a synthetic but schema-valid content set built on the real objectives file,
plus a temporary progress database and a controllable clock."""
from __future__ import annotations

import json
import shutil
import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tutor import db as dbm  # noqa: E402
from tutor.api import create_app  # noqa: E402
from tutor.content import load_all  # noqa: E402
from tutor.engine import Tutor  # noqa: E402

START = date(2026, 10, 9)


def _question(qid: str, oid: str, topic: str, n: int, difficulty: int) -> dict:
    correct = "ABCD"[n % 4]
    opts = []
    for k in "ABCD":
        opts.append({
            "key": k,
            "text": f"Synthetic choice {k.lower()}{k.lower()} for {qid} ({topic})",
            "correct": k == correct,
            "rationale": f"Rationale for option {k} of {qid}.",
            "misconception": None if k == correct else f"Misconception {k} on {topic}.",
            "concept": f"concept-{topic.replace('.', '-')}-{k.lower()}" if k != correct else f"concept-{topic.replace('.', '-')}",
        })
    for o in opts:
        if o["misconception"] is None:
            del o["misconception"]
    return {
        "id": qid, "objective_id": oid, "topics": [topic], "type": "single", "style": "scenario",
        "difficulty": difficulty, "concept": f"concept-{topic.replace('.', '-')}",
        "stem": f"A synthetic scenario question number {n} testing topic {topic} in objective {oid}.",
        "options": opts, "explanation": f"Explanation for {qid}.", "teaching_point": f"Principle for {topic}.",
        "reinforcement_example": f"Another example for {topic}.",
    }


def build_content(dest: Path) -> None:
    (dest / "lessons").mkdir(parents=True)
    (dest / "questions").mkdir()
    (dest / "guide").mkdir()
    shutil.copy(ROOT / "data" / "objectives.json", dest / "objectives.json")
    objectives = json.loads((dest / "objectives.json").read_text(encoding="utf-8"))
    (dest / "guide" / "pages.json").write_text(json.dumps({"source": {}, "pages": [
        {"page": 1, "printed_page": 1, "text": "Firewall rules and hashing basics."}]}), encoding="utf-8")
    (dest / "guide" / "sections.json").write_text(json.dumps({"sections": [], "accuracy_notes": []}), encoding="utf-8")
    (dest / "acronyms.json").write_text(json.dumps({"acronyms": [{"acronym": "AES", "expansion": "Advanced Encryption Standard"}]}),
                                        encoding="utf-8")
    for d in objectives["domains"]:
        for o in d["objectives"]:
            oid = o["id"]
            topics = [t["id"] for t in o["topics"]]
            lesson = {
                "id": f"L{oid}", "objective_id": oid, "title": f"Lesson for {oid}", "order": 1, "estimated_minutes": 40,
                "topics": topics, "learning_objectives": ["Explain the first thing.", "Apply the second thing."],
                "sections": [{"heading": "Concept", "topics": topics[:1], "body": "Body **one**."},
                             {"heading": "Detail", "topics": topics, "body": "Body two.\n\n| a | b |\n|---|---|\n| 1 | 2 |"}],
                "exam_relevance": "How it is tested.", "misconceptions": [{"misconception": "M", "correction": "C"}],
                "key_terms": [{"term": f"Term {oid}", "definition": "Definition."}],
                "key_distinctions": [{"concepts": ["X", "Y"], "distinction": "X differs from Y.",
                                      "tags": [f"concept-{topics[0].replace('.', '-')}", f"concept-{topics[0].replace('.', '-')}-a"]}],
                "summary": "- point", "explain_prompts": [{"prompt": "Explain it.", "model_answer": "Model answer."}],
                "guide_refs": [], "supplementary_sources": [],
            }
            (dest / "lessons" / f"L{oid}.json").write_text(json.dumps(lesson), encoding="utf-8")
            qs = []
            n = 0
            for t in topics:
                for difficulty in (1, 2, 2, 3):
                    n += 1
                    qs.append(_question(f"{oid}-{n:03d}", oid, t, n, difficulty))
            qs.append({
                "id": f"{oid}-pbq01", "objective_id": oid, "topics": topics[:1], "type": "pbq_match", "style": "pbq",
                "difficulty": 2, "concept": "match-concept", "stem": "Match each synthetic item to its category please.",
                "categories": ["Alpha", "Beta"],
                "pairs": [{"item": f"Item {i}", "answer": "Alpha" if i % 2 else "Beta", "rationale": "Because."} for i in range(4)],
                "explanation": "E.", "teaching_point": "T.", "reinforcement_example": "R.",
            })
            qs.append({
                "id": f"{oid}-pbq02", "objective_id": oid, "topics": topics[:1], "type": "pbq_order", "style": "pbq",
                "difficulty": 2, "concept": "order-concept", "stem": "Put these synthetic steps into the correct order.",
                "steps": [{"text": f"Step {i}", "rationale": "Order."} for i in range(4)],
                "explanation": "E.", "teaching_point": "T.", "reinforcement_example": "R.",
            })
            (dest / "questions" / f"{oid}.json").write_text(json.dumps({"objective_id": oid, "questions": qs}),
                                                           encoding="utf-8")


class Clock:
    def __init__(self, today: date):
        self.today = today

    def __call__(self) -> date:
        return self.today


@pytest.fixture(scope="session")
def content_dir(tmp_path_factory) -> Path:
    d = tmp_path_factory.mktemp("content")
    build_content(d)
    return d


@pytest.fixture(scope="session")
def bundle(content_dir):
    b = load_all(content_dir)
    assert b.report.ok, b.report.errors[:5]
    return b


@pytest.fixture
def clock() -> Clock:
    return Clock(START)


@pytest.fixture
def db_file(tmp_path) -> Path:
    return tmp_path / "progress" / "progress.db"


@pytest.fixture
def tutor(bundle, clock, db_file):
    conn, _ = dbm.open_database(db_file)
    t = Tutor(conn, bundle, clock=clock, seed=7)
    t.update_settings("2026-11-08", 120, 6, "2026-10-09")
    yield t
    conn.close()


@pytest.fixture
def client(tutor):
    app = create_app(tutor, testing=True)
    c = app.test_client()
    return c


HDR = {"X-Tutor-Request": "1"}


def answer_current(t: Tutor, sid: int, right: bool, confidence: int | None = 3) -> dict:
    """Answer the current question right or wrong (single, multi, PBQ) and return the response."""
    s = t.session_state(sid)
    q = t.b.questions_by_id[s["current"]["question"]["id"]]
    resp = response_for(t, sid, q, right)
    return t.submit_answer(sid, q["id"], resp, confidence, 30)


def response_for(t: Tutor, sid: int, q: dict, right: bool) -> dict:
    if q["type"] == "single":
        key = next(o["key"] for o in q["options"] if o["correct"] == right)
        return {"choice": key}
    if q["type"] == "multi":
        keys = [o["key"] for o in q["options"] if o["correct"]] if right else \
            [o["key"] for o in q["options"] if not o["correct"]][: q["select"]]
        return {"choices": keys}
    items = json.loads(t._session(sid)["items_json"])
    item = next(i for i in items if i["qid"] == q["id"])
    if q["type"] == "pbq_match":
        cats = q["categories"]
        toks = item["pair_tokens"]
        return {"answers": {toks[i]: (p["answer"] if right else next(c for c in cats if c != p["answer"]))
                            for i, p in enumerate(q["pairs"])}}
    toks = item["step_tokens"]
    return {"order": toks if right else list(reversed(toks))}
