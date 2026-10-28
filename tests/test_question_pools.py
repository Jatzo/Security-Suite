# SPDX-License-Identifier: GPL-3.0-only
# Additional terms apply under GPLv3 section 7: see NOTICE.md.
"""Retired and mock-only questions: who may see them, and who may not."""
from __future__ import annotations

import json
from datetime import timedelta

import pytest

from tutor import db as dbm
from tutor.content import load_all
from tutor.engine import Tutor, TutorError

from .conftest import START, Clock, answer_current, build_content


def _flag(q: dict) -> str | None:
    """Every fifth numbered question is held back for mocks, every seventh is retired."""
    if q["id"].endswith("-pbq02"):
        return "mock_only"
    tail = q["id"].split("-")[1]
    if not tail.isdigit():
        return None
    n = int(tail)
    if n % 5 == 0:
        return "mock_only"
    if n % 7 == 0:
        return "retired"
    return None


@pytest.fixture(scope="module")
def pooled_bundle(tmp_path_factory):
    d = tmp_path_factory.mktemp("pooled")
    build_content(d)
    for path in (d / "questions").glob("*.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        for q in data["questions"]:
            flag = _flag(q)
            if flag:
                q[flag] = True
        path.write_text(json.dumps(data), encoding="utf-8")
    b = load_all(d)
    assert b.report.ok, b.report.errors[:5]
    return b


@pytest.fixture
def pooled(pooled_bundle, tmp_path):
    conn, _ = dbm.open_database(tmp_path / "progress.db")
    t = Tutor(conn, pooled_bundle, clock=Clock(START), seed=11)
    t.update_settings("2026-11-08", 120, 6, "2026-10-09")
    yield t
    conn.close()


def _qids(t: Tutor, sid: int) -> set[str]:
    return {it["qid"] for it in json.loads(t._session(sid)["items_json"])}


def test_retired_questions_still_resolve_but_are_never_in_a_pool(pooled_bundle):
    retired = [q for q in pooled_bundle.questions_by_id.values() if q.get("retired")]
    assert retired
    assert not any(q.get("retired") for q in pooled_bundle.questions)
    assert not any(q.get("retired") or q.get("mock_only") for q in pooled_bundle.practice_questions)
    assert any(q.get("mock_only") for q in pooled_bundle.questions)


def test_no_session_outside_a_mock_shows_a_mock_only_or_retired_question(pooled):
    t, seen = pooled, set()
    sid = t.start_diagnostic()
    seen |= _qids(t, sid)
    t.abandon(sid)
    for oid in t.objective_ids:
        sid = t.start_practice(objectives=[oid], n=40)
        for _ in range(3):
            answer_current(t, sid, False)  # wrong answers add follow-ups and record confusions
            st = t.advance(sid)
            if st["status"] != "active":
                break
        seen |= _qids(t, sid)
        t.finish_session(sid)
    for d in ("1", "2", "3", "4", "5"):
        seen |= _qids(t, t.start_domain_quiz(d))
    for start in (t.start_cumulative, t.start_daily_quiz, t.start_remediation):
        seen |= _qids(t, start())
    seen |= _qids(t, t.start_pbq_practice(n=40))
    for lesson in t.b.lessons[:6]:
        for kind in ("knowledge_check", "lesson_test"):
            seen |= _qids(t, t.start_lesson_session(lesson["id"], kind))
    t.clock.today = START + timedelta(days=1)
    seen |= _qids(t, t.start_review())
    try:
        seen |= _qids(t, t.start_contrast())
    except TutorError:
        pass  # no repeated confusion in this run; the drill shares the practice pool either way
    bad = {q for q in seen if t.b.questions_by_id[q].get("mock_only") or t.b.questions_by_id[q].get("retired")}
    assert seen and not bad


def test_a_mock_takes_unseen_mock_only_questions_first_and_never_retired_ones(pooled):
    sid = pooled.start_mock("full")
    qids = _qids(pooled, sid)
    pool = pooled.b.questions_by_id
    assert not any(pool[q].get("retired") for q in qids)
    # The mock spreads its picks across objectives, so the rule holds per objective: an ordinary
    # question is chosen only once that objective's mock-only questions are used up.
    for oid in {pool[q]["objective_id"] for q in qids}:
        mcq = [q for q in pooled.b.questions if q["objective_id"] == oid and q["type"] in ("single", "multi")]
        unused_held_back = [q for q in mcq if q.get("mock_only") and q["id"] not in qids]
        ordinary_chosen = [q for q in mcq if not q.get("mock_only") and q["id"] in qids]
        assert not (unused_held_back and ordinary_chosen), oid
    assert sum(1 for q in qids if pool[q].get("mock_only")) >= 60
