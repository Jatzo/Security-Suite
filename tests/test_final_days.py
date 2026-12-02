# SPDX-License-Identifier: GPL-3.0-only
# Additional terms apply under GPLv3 section 7: see NOTICE.md.
"""The hand-written final-days plan (data/final_days.json) is laid over the generated plan at read time."""
from __future__ import annotations

import json

import pytest

from tutor import engine
from tutor.engine import TutorError

from .conftest import response_for


def _write(tmp_path, monkeypatch, tutor, days, exam_date=None):
    path = tmp_path / "final_days.json"
    path.write_text(json.dumps({"exam_date": exam_date or tutor.settings()["exam_date"], "days": days}), encoding="utf-8")
    monkeypatch.setattr(engine, "FINAL_DAYS_FILE", path)


def _day(tutor, date):
    return next(d for d in tutor.plan_with_status()["days"] if d["date"] == date)


def test_overlay_replaces_a_day_and_appends_a_new_one(tutor, tmp_path, monkeypatch):
    today = tutor.today().isoformat()
    after = "2099-01-01"
    _write(tmp_path, monkeypatch, tutor, [
        {"date": today, "title": "Custom day", "activities": [{"kind": "review", "label": "Look again", "minutes": 7},
                                                                {"kind": "slideshows", "label": "Watch them", "minutes": 20}]},
        {"date": after, "title": "Exam day", "activities": [{"kind": "recall", "label": "Say them", "minutes": 30}]}])
    plan = tutor.plan_with_status()
    d = _day(tutor, today)
    assert d["title"] == "Custom day" and d["est_minutes"] == 27 and d["lessons"] == []
    assert [a["kind"] for a in d["activities"]] == ["review", "slideshows"]
    last = plan["days"][-1]
    assert last["date"] == after and last["title"] == "Exam day" and last["day"] > d["day"]


def test_overlay_is_ignored_when_the_exam_date_has_changed(tutor, tmp_path, monkeypatch):
    today = tutor.today().isoformat()
    before = _day(tutor, today)["title"]
    _write(tmp_path, monkeypatch, tutor, [{"date": today, "title": "Custom day", "activities": [
        {"kind": "review", "label": "x", "minutes": 1}]}], exam_date="1999-01-01")
    assert _day(tutor, today)["title"] == before


@pytest.mark.parametrize("content", ["not json", "[]", '{"exam_date": "x"}'])
def test_a_missing_or_broken_file_leaves_the_plan_alone(tutor, tmp_path, monkeypatch, content):
    base = [d["title"] for d in tutor.plan_with_status()["days"]]
    path = tmp_path / "final_days.json"
    path.write_text(content, encoding="utf-8")
    monkeypatch.setattr(engine, "FINAL_DAYS_FILE", path)
    assert [d["title"] for d in tutor.plan_with_status()["days"]] == base
    monkeypatch.setattr(engine, "FINAL_DAYS_FILE", tmp_path / "absent.json")
    assert [d["title"] for d in tutor.plan_with_status()["days"]] == base


def test_slideshows_and_challenge_are_marked_done_by_hand(tutor, tmp_path, monkeypatch):
    today = tutor.today().isoformat()
    _write(tmp_path, monkeypatch, tutor, [{"date": today, "title": "Custom day", "activities": [
        {"kind": "slideshows", "label": "Watch them", "minutes": 20}, {"kind": "challenge", "label": "Do it", "minutes": 20}]}])
    assert not any(a["done"] for a in _day(tutor, today)["activities"])
    tutor.mark_manual("slideshows")
    done = {a["kind"]: a["done"] for a in _day(tutor, today)["activities"]}
    assert done == {"slideshows": True, "challenge": False}
    tutor.mark_manual("challenge")
    assert _day(tutor, today)["status"] == "complete"
    with pytest.raises(TutorError):
        tutor.mark_manual("not-a-real-activity")


def test_unseen_mock_counts_only_when_an_unseen_only_mock_is_finished(tutor, tmp_path, monkeypatch):
    today = tutor.today().isoformat()
    _write(tmp_path, monkeypatch, tutor, [{"date": today, "title": "Custom day", "activities": [
        {"kind": "unseen_mock", "label": "Unseen mock", "minutes": 90}]}])
    # An ordinary mock does not count.
    sid = tutor.start_mock("half")
    st = tutor.session_state(sid)
    q = tutor.b.questions_by_id[st["current"]["question"]["id"]]
    tutor.submit_answer(sid, q["id"], response_for(tutor, sid, q, True), 3)
    tutor.finish_session(sid)
    assert not _day(tutor, today)["activities"][0]["done"]
    # An unseen-only mock does.
    sid = tutor.start_mock("half", unseen_only=True)
    st = tutor.session_state(sid)
    q = tutor.b.questions_by_id[st["current"]["question"]["id"]]
    tutor.submit_answer(sid, q["id"], response_for(tutor, sid, q, True), 3)
    tutor.finish_session(sid)
    assert _day(tutor, today)["activities"][0]["done"]
