# SPDX-License-Identifier: GPL-3.0-only
# Additional terms apply under GPLv3 section 7: see NOTICE.md.
"""The challenge set: harder questions kept apart from mocks, practice and every score."""
from __future__ import annotations

import json
import shutil

import pytest

from tutor import db as dbm
from tutor.api import create_app
from tutor.content import load_all
from tutor.engine import Tutor, TutorError

from .conftest import HDR, START, Clock, _question


def _multi(qid: str) -> dict:
    q = _question(qid, "1.1", "1.1.types", 3, 3)
    q["type"] = "multi"
    q["select"] = 2
    q["stem"] = q["stem"] + " (Select TWO.)"
    for o in q["options"]:
        o["correct"] = o["key"] in ("A", "C")
        o.pop("misconception", None) if o["correct"] else o.setdefault("misconception", "A slip.")
    q["options"].append({"key": "E", "text": "Synthetic choice ee for extra", "correct": False,
                         "rationale": "Rationale for option E.", "misconception": "A slip.", "concept": "concept-extra"})
    return q


@pytest.fixture(scope="module")
def challenge_bundle(content_dir, tmp_path_factory):
    d = tmp_path_factory.mktemp("challenge_content") / "data"
    shutil.copytree(content_dir, d)
    (d / "challenge").mkdir()
    bad = _question("1.1-903", "1.1", "1.1.types", 2, 3)
    bad["mock_only"] = True  # not allowed in the challenge set
    questions = [_question("1.1-901", "1.1", "1.1.types", 0, 3), _multi("1.1-902"), bad]
    (d / "challenge" / "challenge.json").write_text(json.dumps({"questions": questions}), encoding="utf-8")
    return load_all(d)


@pytest.fixture
def ctutor(challenge_bundle, tmp_path):
    conn, _ = dbm.open_database(tmp_path / "progress" / "progress.db")
    t = Tutor(conn, challenge_bundle, clock=Clock(START), seed=7)
    yield t
    conn.close()


def test_challenge_questions_are_loaded_but_kept_out_of_every_other_pool(challenge_bundle):
    ids = {q["id"] for q in challenge_bundle.challenge_questions}
    assert ids == {"1.1-901", "1.1-902"}
    assert not ids & {q["id"] for q in challenge_bundle.questions}
    assert not ids & {q["id"] for q in challenge_bundle.practice_questions}
    assert not ids & set(challenge_bundle.questions_by_id)
    assert any("challenge/challenge.json[2]" in e and "mock_only" in e for e in challenge_bundle.report.errors)


def test_no_mock_or_unseen_mock_ever_contains_a_challenge_question(ctutor):
    ids = {q["id"] for q in ctutor.b.challenge_questions}
    picked = [i["qid"] for i in json.loads(ctutor._session(ctutor.start_mock("half"))["items_json"])]
    assert picked and not ids & set(picked)


def test_challenge_set_leaks_no_answers(ctutor):
    s = ctutor.challenge_set()
    assert s["total"] == 2
    for q in s["questions"]:
        assert set(q) == {"id", "type", "stem_html", "options", "select"}
        assert all(set(o) == {"key", "html"} for o in q["options"])
    multi = next(q for q in s["questions"] if q["id"] == "1.1-902")
    assert multi["select"] == 2 and len(multi["options"]) == 5


def test_challenge_check_marks_and_explains_without_storing_anything(ctutor):
    before = ctutor.conn.execute("SELECT COUNT(*) FROM attempts").fetchone()[0]
    right = ctutor.challenge_check("1.1-901", ["A"])
    assert right["correct"] and right["correct_keys"] == ["A"]
    assert right["objective_id"] == "1.1" and right["explanation_html"] and len(right["options"]) == 4
    wrong = ctutor.challenge_check("1.1-901", ["B"])
    assert not wrong["correct"] and wrong["chosen"] == ["B"]
    assert ctutor.challenge_check("1.1-902", ["C", "A"])["correct"]
    assert not ctutor.challenge_check("1.1-902", ["A", "B"])["correct"]
    assert ctutor.conn.execute("SELECT COUNT(*) FROM attempts").fetchone()[0] == before
    assert ctutor.conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 0


@pytest.mark.parametrize("qid,choices,status", [
    ("nope", ["A"], 404), ("1.1-901", [], 400), ("1.1-901", ["A", "B"], 400), ("1.1-902", ["A"], 400),
    ("1.1-901", ["Z"], 400), ("1.1-901", "A", 400), ("1.1-901", None, 400)])
def test_challenge_check_rejects_bad_input(ctutor, qid, choices, status):
    with pytest.raises(TutorError) as e:
        ctutor.challenge_check(qid, choices)
    assert e.value.status == status


def test_challenge_api(ctutor):
    c = create_app(ctutor, testing=True).test_client()
    got = c.get("/api/challenge-set").get_json()
    assert got["total"] == 2 and "correct" not in json.dumps(got)
    ok = c.post("/api/challenge-set/check", json={"id": "1.1-901", "choices": ["A"]}, headers=HDR)
    assert ok.status_code == 200 and ok.get_json()["correct"] is True
    assert c.post("/api/challenge-set/check", json={"id": "1.1-901", "choices": []}, headers=HDR).status_code == 400
    assert c.post("/api/challenge-set/check", json={"id": "1.1-901", "choices": ["A"]}).status_code in (400, 403)
