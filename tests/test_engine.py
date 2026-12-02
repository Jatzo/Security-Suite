# SPDX-License-Identifier: GPL-3.0-only
# Additional terms apply under GPLv3 section 7: see NOTICE.md.
"""Engine, persistence and API behaviour on a temporary database with synthetic content."""
from __future__ import annotations

import json
from datetime import date, timedelta

import pytest

from tutor import db as dbm
from tutor import mastery as mm
from tutor.engine import Tutor, TutorError

from .conftest import HDR, START, answer_current, response_for

SECRET_KEYS = {"correct", "rationale", "misconception", "explanation", "teaching_point", "reinforcement_example",
               "answer", "steps_order"}


def _walk_keys(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from _walk_keys(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk_keys(v)


# ------------------------------------------------------------------ answers are never exposed early
def test_question_payload_never_contains_answers(tutor):
    sid = tutor.start_practice(objectives=["1.1"], n=10)
    state = tutor.session_state(sid)
    keys = set(_walk_keys(state["current"]))
    assert not keys & SECRET_KEYS, keys & SECRET_KEYS
    sid2 = tutor.start_pbq_practice()
    for _ in range(4):
        st = tutor.session_state(sid2)
        assert not set(_walk_keys(st["current"])) & SECRET_KEYS
        answer_current(tutor, sid2, True)
        st = tutor.advance(sid2)
        if st["status"] != "active":
            break


def test_api_hides_answers_until_submitted(client, tutor):
    sid = client.post("/api/sessions", json={"kind": "practice", "objectives": ["2.4"], "n": 5}, headers=HDR).get_json()["session_id"]
    body = client.get(f"/api/sessions/{sid}").get_data(as_text=True)
    for word in ('"correct"', '"rationale"', '"explanation_html"', '"misconception"'):
        assert word not in body
    review = client.get(f"/api/sessions/{sid}/review")
    assert review.status_code == 409


def test_pbq_order_tokens_do_not_reveal_order(tutor):
    sid = tutor.start_pbq_practice(n=8)
    items = json.loads(tutor._session(sid)["items_json"])
    for it in items:
        if "step_tokens" in it:
            assert it["step_order"] != sorted(it["step_order"])
            assert all(len(t) == 8 for t in it["step_tokens"])


# ------------------------------------------------------------------ evaluation and remediation
def test_correct_and_incorrect_answers_are_evaluated(tutor):
    sid = tutor.start_practice(objectives=["1.4"], n=6)
    r = answer_current(tutor, sid, True)
    assert r["correct"] is True and r["score"] == 1.0
    tutor.advance(sid)
    r = answer_current(tutor, sid, False)
    assert r["correct"] is False
    assert r["misconception"] and r["explanation_html"] and r["reinforcement_html"]
    assert any(o["correct"] for o in r["options"]) and any(o["chosen"] and not o["correct"] for o in r["options"])
    assert all(o["rationale_html"] for o in r["options"])


def test_wrong_answer_adds_follow_up_on_same_principle(tutor):
    sid = tutor.start_practice(objectives=["2.1"], n=4)
    first_q = tutor.session_state(sid)["current"]["question"]
    r = answer_current(tutor, sid, False)
    assert r["follow_up_added"]
    nxt = tutor.advance(sid)
    assert nxt["current"]["is_follow_up"]
    fq = nxt["current"]["question"]
    assert fq["id"] != first_q["id"]
    bank = tutor.b.questions_by_id
    assert set(bank[fq["id"]]["topics"]) & set(bank[first_q["id"]]["topics"])


def test_double_submission_and_wrong_question_rejected(tutor):
    sid = tutor.start_practice(objectives=["1.1"], n=4)
    q = tutor.session_state(sid)["current"]["question"]
    answer_current(tutor, sid, True)
    with pytest.raises(TutorError):
        tutor.submit_answer(sid, q["id"], {"choice": "A"})
    with pytest.raises(TutorError):
        tutor.submit_answer(sid, "9.9-999", {"choice": "A"})


def test_malformed_answers_rejected(tutor):
    sid = tutor.start_practice(objectives=["1.1"], n=4)
    q = tutor.session_state(sid)["current"]["question"]
    for bad in ({"choice": "Z"}, {}, {"choices": ["A"]}, "nonsense"):
        with pytest.raises(TutorError):
            tutor.submit_answer(sid, q["id"], bad)


def test_pbq_partial_credit(tutor):
    q = tutor.b.questions_by_id["1.1-pbq01"]
    sid = tutor.create_session("pbq_practice", [q["id"]])
    toks = json.loads(tutor._session(sid)["items_json"])[0]["pair_tokens"]
    answers = {toks[i]: p["answer"] for i, p in enumerate(q["pairs"])}
    answers[toks[0]] = next(c for c in q["categories"] if c != q["pairs"][0]["answer"])
    r = tutor.submit_answer(sid, q["id"], {"answers": answers}, 2)
    assert not r["correct"] and r["score"] == pytest.approx(0.75)

    q = tutor.b.questions_by_id["1.1-pbq02"]
    sid = tutor.create_session("pbq_practice", [q["id"]])
    toks = json.loads(tutor._session(sid)["items_json"])[0]["step_tokens"]
    swapped = [toks[1], toks[0]] + toks[2:]
    r = tutor.submit_answer(sid, q["id"], {"order": swapped}, 2)
    assert not r["correct"] and r["score"] == pytest.approx(0.5)


def test_reveal_counts_as_not_known(tutor):
    sid = tutor.start_practice(objectives=["3.1"], n=4)
    q = tutor.session_state(sid)["current"]["question"]
    r = tutor.reveal(sid, q["id"])
    assert r["dont_know"] and not r["correct"]
    row = tutor.conn.execute("SELECT dont_know, correct FROM attempts ORDER BY id DESC LIMIT 1").fetchone()
    assert row["dont_know"] == 1 and row["correct"] == 0


# ------------------------------------------------------------------ mastery and revision effects
def test_incorrect_answers_lower_mastery_and_schedule_review(tutor, clock):
    topic = "1.2.cia"
    for i in range(6):
        sid = tutor.start_practice(topics=[topic], n=3)
        answer_current(tutor, sid, True)
        clock.today = clock.today + timedelta(days=2)
    before = tutor.topic_levels()[topic]
    assert before >= mm.PRACTISING
    sid = tutor.start_practice(topics=[topic], n=3)
    r = answer_current(tutor, sid, False)
    change = next(m for m in r["mastery"] if m["topic_id"] == topic)
    assert change["new_level"] < before
    assert change["next_review"] == (clock.today + timedelta(days=1)).isoformat()
    assert tutor.conn.execute("SELECT lapses FROM topic_state WHERE topic_id=?", (topic,)).fetchone()["lapses"] >= 1


def test_review_session_targets_due_topics(tutor, clock):
    sid = tutor.start_practice(topics=["4.6.mfa"], n=3)
    answer_current(tutor, sid, False)
    tutor.finish_session(sid)
    with pytest.raises(TutorError):
        tutor.start_review()  # nothing due today
    clock.today += timedelta(days=1)
    assert [d["topic_id"] for d in tutor.due_topics()] == ["4.6.mfa"]
    rid = tutor.start_review()
    q = tutor.session_state(rid)["current"]["question"]
    assert "4.6.mfa" in tutor.b.questions_by_id[q["id"]]["topics"]


def test_confusions_recorded_and_contrast_drill(tutor):
    for _ in range(2):
        sid = tutor.start_practice(topics=["1.1.categories"], n=3)
        answer_current(tutor, sid, False)
    pairs = tutor.confusion_pairs()
    assert pairs and pairs[0]["count"] >= 2
    cid = tutor.start_contrast()
    st = tutor.session_state(cid)
    assert st["kind"] == "contrast" and st["config"] == {}
    assert "chosen" not in json.dumps(st["contrast"]) and not st["contrast"]["distinctions"]
    answer_current(tutor, cid, True)
    assert tutor.session_state(cid)["contrast"]["distinctions"]


# ------------------------------------------------------------------ lessons
def test_viewing_a_lesson_does_not_complete_or_master_it(tutor):
    view = tutor.open_lesson("L1.1")
    assert view["progress"]["status"] == "in_progress"
    for i in range(len(view["sections"])):
        tutor.record_section("L1.1", i, 60)
    levels = tutor.topic_levels()
    assert all(levels[t] == mm.INTRODUCED for t in ("1.1.categories", "1.1.types"))
    assert "L1.1" not in tutor.completed_lessons()
    for kind in ("knowledge_check", "lesson_test"):
        sid = tutor.start_lesson_session("L1.1", kind)
        while True:
            st = tutor.session_state(sid)
            if st["status"] != "active":
                break
            answer_current(tutor, sid, True)
            tutor.advance(sid)
    assert "L1.1" in tutor.completed_lessons()


def test_explain_prompt_saved_to_notes(tutor):
    with pytest.raises(TutorError):
        tutor.explain_prompt("L1.1", 0, "short")
    r = tutor.explain_prompt("L1.1", 0, "Because the control stops it happening in the first place.")
    assert "Model answer" in r["model_answer_html"]
    assert tutor.search("control stops")["notes"]


# ------------------------------------------------------------------ deferred assessments and timing
def test_mock_exam_scored_consistently_and_answers_hidden(tutor):
    sid = tutor.start_mock("half")
    st = tutor.session_state(sid)
    assert st["total"] == 45 and st["feedback"] == "deferred"
    expected = 0.0
    for i in range(st["total"]):
        st = tutor.goto(sid, i)
        q = tutor.b.questions_by_id[st["current"]["question"]["id"]]
        if i % 3 == 2:
            continue  # leave unanswered
        right = i % 3 == 0
        r = tutor.submit_answer(sid, q["id"], response_for(tutor, sid, q, right), 2, 40)
        assert set(r) == {"saved", "position", "answered", "total"}
        expected += 1.0 if right else 0.0
    res = tutor.finish_session(sid)["result"]
    assert res["total"] == 45
    assert res["score"] == pytest.approx(expected)
    assert res["percent"] == pytest.approx(round(100 * expected / 45, 1))
    domain_n = sum(v["n"] for v in res["by_domain"].values())
    assert domain_n == 45
    assert "not CompTIA scaled scores" in res["note"]


def test_full_mock_follows_domain_weights(tutor):
    sid = tutor.start_mock("full")
    items = json.loads(tutor._session(sid)["items_json"])
    assert len(items) == 90
    by_dom = {}
    for it in items:
        d = it["qid"][0]
        by_dom[d] = by_dom.get(d, 0) + 1
    assert by_dom == {"1": 11, "2": 20, "3": 16, "4": 25, "5": 18}
    tutor.abandon(sid)


def test_mock_timer_expiry_rejects_answers(tutor):
    sid = tutor.start_mock("half")
    items = json.loads(tutor._session(sid)["items_json"])
    q0 = tutor.b.questions_by_id[items[0]["qid"]]
    tutor.submit_answer(sid, q0["id"], response_for(tutor, sid, q0, True), 2)
    tutor.conn.execute("UPDATE sessions SET deadline_at='2000-01-01T00:00:00Z' WHERE id=?", (sid,))
    tutor.conn.commit()
    q = tutor.b.questions_by_id[items[1]["qid"]]
    with pytest.raises(TutorError):
        tutor.submit_answer(sid, q["id"], response_for(tutor, sid, q, True))
    st = tutor.session_state(sid)
    assert st["status"] == "completed" and st["result"]["ended"] == "time expired"


def test_cannot_start_another_session_during_mock(tutor):
    tutor.start_mock("half")
    with pytest.raises(TutorError):
        tutor.start_practice(objectives=["1.1"])


def test_diagnostic_covers_every_objective_and_rebuilds_plan(tutor):
    sid = tutor.start_diagnostic()
    items = json.loads(tutor._session(sid)["items_json"])
    objs = {tutor.b.questions_by_id[i["qid"]]["objective_id"] for i in items}
    assert objs == set(tutor.b.objectives_by_id)
    assert len(items) == 35
    for i in range(len(items)):
        tutor.submit_answer(sid, items[i]["qid"], None, dont_know=True) if i % 2 else \
            tutor.submit_answer(sid, items[i]["qid"], response_for(tutor, sid, tutor.b.questions_by_id[items[i]["qid"]], True), 2)
    tutor.finish_session(sid)
    assert tutor.diagnostic_done()
    assert tutor.current_plan()["reason"] == "diagnostic results applied"
    assert tutor.next_activity()["kind"] != "diagnostic"


# ------------------------------------------------------------------ planning integrity
def test_plan_contains_every_lesson_and_rebalances_when_behind(tutor, clock):
    plan = tutor.current_plan()
    scheduled = {l for d in plan["days"] for l in d["lessons"]}
    assert scheduled == set(tutor.b.lessons_by_id)
    clock.today = START + timedelta(days=6)
    plan2 = tutor.ensure_plan_current()
    assert plan2["reason"].startswith("rebalanced")
    future = {l for d in plan2["days"] if not d.get("past") for l in d["lessons"]}
    assert future == set(tutor.b.lessons_by_id) - tutor.completed_lessons()


def test_plan_day_status_reflects_completed_work(tutor, clock):
    day1 = tutor.today_day()
    assert next(a for a in day1["activities"] if a["kind"] == "review")["done"]  # nothing due on day 1
    tutor.open_lesson("L1.1")
    sid = tutor.start_daily_quiz()
    while tutor.session_state(sid)["status"] == "active":
        answer_current(tutor, sid, True)
        tutor.advance(sid)
    day1 = tutor.today_day()
    assert next(a for a in day1["activities"] if a["kind"] == "daily_quiz")["done"]
    clock.today += timedelta(days=1)
    past = next(d for d in tutor.plan_with_status()["days"] if d["date"] == START.isoformat())
    acts = {a["kind"]: a["done"] for a in past["activities"]}
    assert acts["review"] and acts["daily_quiz"]


def test_settings_validation(tutor):
    with pytest.raises(TutorError):
        tutor.update_settings("2020-01-01", 120, 6)
    with pytest.raises(TutorError):
        tutor.update_settings("2026-11-08", 5, 6)
    with pytest.raises(TutorError):
        tutor.update_settings("not-a-date", 120, 6)


# ------------------------------------------------------------------ persistence and recovery
def test_progress_persists_across_restart(bundle, clock, db_file):
    conn, _ = dbm.open_database(db_file)
    t = Tutor(conn, bundle, clock=clock, seed=3)
    t.update_settings("2026-11-08", 90, 6, "2026-10-09")
    t.open_lesson("L2.2")
    sid = t.start_practice(objectives=["2.2"], n=5)
    answer_current(t, sid, False)
    levels = t.topic_levels()
    conn.close()

    conn2, notices = dbm.open_database(db_file)
    t2 = Tutor(conn2, bundle, clock=clock, seed=3)
    assert notices == []
    assert t2.settings()["minutes_per_day"] == 90
    assert t2.topic_levels() == levels
    nxt = t2.next_activity()
    assert nxt["kind"] == "resume_session" and nxt["session_id"] == sid
    assert t2.session_state(sid)["answered"] == 1
    conn2.close()


def test_corrupt_database_is_quarantined_and_restored(bundle, clock, db_file):
    conn, _ = dbm.open_database(db_file)
    t = Tutor(conn, bundle, clock=clock)
    t.update_settings("2026-11-08", 120, 6, "2026-10-09")
    dbm.backup(conn, db_file, "test")
    conn.close()
    for side in (db_file.with_name(db_file.name + "-wal"), db_file.with_name(db_file.name + "-shm")):
        if side.exists():
            side.unlink()
    db_file.write_bytes(b"this is not a sqlite database" * 100)
    conn2, notices = dbm.open_database(db_file)
    assert any("integrity" in n for n in notices) and any("restored" in n for n in notices)
    assert list(db_file.parent.glob("corrupt-*"))
    assert dbm.get_settings(conn2)["exam_date"] == "2026-11-08"
    conn2.close()


def test_export_import_round_trip(tutor, db_file):
    sid = tutor.start_practice(objectives=["5.2"], n=4)
    answer_current(tutor, sid, True)
    data = dbm.export_progress(tutor.conn)
    n_attempts = len(data["tables"]["attempts"])
    sid2 = tutor.start_practice(objectives=["5.3"], n=4)
    answer_current(tutor, sid2, True)
    dbm.import_progress(tutor.conn, data, db_file)
    assert tutor.conn.execute("SELECT COUNT(*) AS c FROM attempts").fetchone()["c"] == n_attempts
    assert any("pre-import" in b.name for b in dbm.list_backups(db_file))
    with pytest.raises(ValueError):
        dbm.import_progress(tutor.conn, {"format": "something-else"}, db_file)
    with pytest.raises(ValueError):
        bad = json.loads(json.dumps(data))
        bad["tables"]["attempts"] = [{"id": 1, "evil": "x"}]
        dbm.import_progress(tutor.conn, bad, db_file)


# ------------------------------------------------------------------ API
def test_api_requires_csrf_header_and_local_host(client):
    assert client.post("/api/sessions", json={"kind": "practice"}).status_code == 403
    assert client.get("/api/dashboard", headers={"Host": "evil.example"}).status_code == 403
    r = client.get("/api/dashboard")
    assert r.status_code == 200 and "Content-Security-Policy" in r.headers


def test_api_full_answer_flow(client, tutor):
    sid = client.post("/api/sessions", json={"kind": "practice", "objectives": ["1.3"], "n": 3}, headers=HDR).get_json()["session_id"]
    st = client.get(f"/api/sessions/{sid}").get_json()
    qid = st["current"]["question"]["id"]
    q = tutor.b.questions_by_id[qid]
    resp = response_for(tutor, sid, q, True)
    r = client.post(f"/api/sessions/{sid}/answer", json={"question_id": qid, "response": resp, "confidence": 3}, headers=HDR)
    assert r.status_code == 200 and r.get_json()["correct"] is True
    assert client.post(f"/api/sessions/{sid}/next", headers=HDR).status_code == 200


def test_api_handles_missing_and_invalid(client):
    assert client.get("/api/lessons/L9.9").status_code == 404
    assert client.get("/api/sessions/99999").status_code == 404
    assert client.post("/api/sessions", json={"kind": "nope"}, headers=HDR).status_code == 400
    assert client.post("/api/settings", data="not json", headers={**HDR, "Content-Type": "application/json"}).status_code == 400
    assert client.post("/api/import", json={"data": {}, "confirm": False}, headers=HDR).status_code == 400


def test_api_views_load(client):
    for path in ("/api/dashboard", "/api/plan", "/api/curriculum", "/api/analytics", "/api/review/status",
                 "/api/search?q=term", "/api/sources", "/api/backups", "/api/lessons/L4.5", "/api/sessions?kind=mock"):
        assert client.get(path).status_code == 200, path
    assert client.get("/").status_code == 200


def test_dashboard_reflects_saved_data(tutor):
    d0 = tutor.dashboard()
    assert d0["progress"]["topics_practising"] == 0 and d0["next"]["kind"] == "diagnostic"
    sid = tutor.start_practice(objectives=["2.4"], n=3)
    answer_current(tutor, sid, True)
    tutor.finish_session(sid)
    d1 = tutor.dashboard()
    assert d1["recent_sessions"][0]["id"] == sid
    assert d1["last_session"]["questions_answered"] >= 1


# ------------------------------------------------------------------ regression tests from code review
def test_pbq_match_payload_uses_opaque_tokens(tutor):
    sid = tutor.start_pbq_practice(n=8)
    items = json.loads(tutor._session(sid)["items_json"])
    for it in items:
        q = tutor.b.questions_by_id[it["qid"]]
        if q["type"] != "pbq_match":
            continue
        pub = tutor.public_question(q, it)
        assert all("index" not in p for p in pub["pairs"])
        assert {p["token"] for p in pub["pairs"]} == set(it["pair_tokens"])
        assert sorted(pub["categories"]) == sorted(q["categories"])


def test_failed_request_is_rolled_back(client, tutor):
    sid = client.post("/api/sessions", json={"kind": "practice", "objectives": ["1.2"], "n": 3}, headers=HDR).get_json()["session_id"]
    st = client.get(f"/api/sessions/{sid}").get_json()
    q = tutor.b.questions_by_id[st["current"]["question"]["id"]]
    bad = client.post(f"/api/sessions/{sid}/answer", json={"question_id": q["id"], "response": {"choice": ["A"]}}, headers=HDR)
    assert bad.status_code == 400
    weird = client.post(f"/api/sessions/{sid}/answer", json={"question_id": q["id"], "response": response_for(tutor, sid, q, True),
                                                              "time_taken_sec": 1e400}, headers=HDR)
    assert weird.status_code == 200
    client.post("/api/notes", json={"body": "a note"}, headers=HDR)
    assert tutor.conn.execute("SELECT COUNT(*) AS c FROM attempts").fetchone()["c"] == 1
    assert not tutor.conn.in_transaction


def test_malformed_inputs_return_400(client):
    for path, body in (("/api/sessions", {"kind": "practice", "n": "abc"}),
                       ("/api/sessions", {"kind": "practice", "objectives": [["x"]]}),
                       ("/api/lessons/L1.1/section", {"index": "x"}),
                       ("/api/settings", {"exam_date": "2026-11-13", "rest_weekday": "abc"}),
                       ("/api/notes", {"body": ["x"]}),
                       ("/api/import", {"confirm": True, "data": {"format": "secplus-tutor-progress", "schema_version": None, "tables": {}}})):
        r = client.post(path, json=body, headers=HDR)
        assert r.status_code == 400, (path, r.status_code, r.get_json())


def test_unanswered_mock_items_do_not_touch_mastery(tutor):
    sid = tutor.start_mock("half")
    items = json.loads(tutor._session(sid)["items_json"])
    q = tutor.b.questions_by_id[items[0]["qid"]]
    tutor.submit_answer(sid, q["id"], response_for(tutor, sid, q, True), 3)
    res = tutor.finish_session(sid)["result"]
    assert res["total"] == 45 and res["unanswered"] == 44
    assert tutor.conn.execute("SELECT COUNT(*) AS c FROM attempts").fetchone()["c"] == 1
    touched = tutor.conn.execute("SELECT COUNT(*) AS c FROM topic_state WHERE srs_due IS NOT NULL").fetchone()["c"]
    assert touched == len(q["topics"])
    review = tutor.session_review(sid)
    assert len(review["items"]) == 45 and sum(1 for i in review["items"] if i["feedback"]["unanswered"]) == 44


def test_empty_sessions_do_not_complete_lessons(tutor):
    v = tutor.open_lesson("L1.3")
    for i in range(len(v["sections"])):
        tutor.record_section("L1.3", i, 10)
    for kind in ("knowledge_check", "lesson_test"):
        sid = tutor.start_lesson_session("L1.3", kind)
        assert tutor.finish_session(sid)["status"] == "abandoned"
    assert "L1.3" not in tutor.completed_lessons()


def test_reload_after_answer_restores_feedback(tutor):
    sid = tutor.start_practice(objectives=["2.2"], n=3)
    answer_current(tutor, sid, False)
    st = tutor.session_state(sid)
    assert st["current"]["answered"] and st["current"]["feedback"]["explanation_html"]
    nxt = tutor.advance(sid)
    assert nxt["status"] == "active" and not nxt["current"]["answered"]


def test_the_diagnostic_does_not_schedule_reviews_for_untaught_topics(tutor):
    sid = tutor.start_diagnostic()
    items = json.loads(tutor._session(sid)["items_json"])
    for it in items:
        q = tutor.b.questions_by_id[it["qid"]]
        tutor.submit_answer(sid, q["id"], response_for(tutor, sid, q, True), 3)
    tutor.finish_session(sid)
    assert tutor.conn.execute("SELECT COUNT(*) AS c FROM topic_state WHERE srs_due IS NOT NULL").fetchone()["c"] == 0
    assert tutor.conn.execute("SELECT COUNT(*) AS c FROM topic_state WHERE level >= 1").fetchone()["c"] > 0
    sid = tutor.start_practice(topics=["1.1.types"], n=3)
    answer_current(tutor, sid, True)
    assert tutor.conn.execute("SELECT srs_due FROM topic_state WHERE topic_id='1.1.types'").fetchone()["srs_due"]


def test_backups_pruned_per_label(tutor, db_file):
    manual = dbm.backup(tutor.conn, db_file, "manual")
    for _ in range(25):
        dbm.backup(tutor.conn, db_file, "startup")
    names = [b.name for b in dbm.list_backups(db_file)]
    assert manual.name in names
    assert sum(1 for n in names if n.endswith("-startup.db")) <= dbm.BACKUP_KEEP


# ------------------------------------------------------------------ no hints, and first-seen scores
HINT_KEYS = {"topics", "topic_names", "difficulty", "objective_id", "objective_title"}


def _singles(tutor, objective: str, n: int) -> list[str]:
    return [q["id"] for q in tutor.b.questions if q["objective_id"] == objective and q["type"] == "single"][:n]


def test_a_question_shows_no_topic_objective_or_difficulty_before_it_is_answered(tutor):
    mid = tutor.start_mock("half")
    for i in range(5):
        assert not HINT_KEYS & set(tutor.goto(mid, i)["current"]["question"])
    tutor.abandon(mid)
    sid = tutor.start_practice(objectives=["2.1"], n=3)
    assert not HINT_KEYS & set(tutor.session_state(sid)["current"]["question"])
    fb = answer_current(tutor, sid, False)
    assert fb["topic_names"] and fb["difficulty"] in (1, 2, 3) and fb["objective_id"] == "2.1"


def test_first_seen_score_counts_only_questions_never_answered_before(tutor):
    seen, new = _singles(tutor, "2.1", 2)
    first = tutor.create_session("practice", [seen])
    answer_current(tutor, first, True)
    tutor.finish_session(first)
    second = tutor.create_session("practice", [seen, new])
    answer_current(tutor, second, True)
    tutor.advance(second)
    answer_current(tutor, second, False)
    tutor.finish_session(second)
    assert tutor.first_seen_score(second) == {"n": 1, "correct": 0, "percent": 0.0}
    assert tutor.first_seen_score(first)["n"] == 1
    review = tutor.session_review(second)
    assert review["first_seen"]["n"] == 1
    assert {it["question"]["id"]: it["first_seen"] for it in review["items"]} == {seen: False, new: True}


def test_readiness_names_measures_that_rest_on_repeated_questions(tutor):
    qid = _singles(tutor, "1.1", 1)[0]
    for _ in range(6):
        sid = tutor.create_session("practice", [qid])
        answer_current(tutor, sid, True)
        tutor.finish_session(sid)
    r = tutor.readiness()
    assert "Domain 1 accuracy" in r["repeat_heavy"]
    assert any("Mostly repeated questions" in reason for reason in r["reasons"])


def test_an_answer_can_be_challenged_only_after_its_feedback_is_shown(tutor):
    sid = tutor.start_practice(objectives=["3.1"], n=3)
    qid = tutor.session_state(sid)["current"]["question"]["id"]
    with pytest.raises(TutorError):
        tutor.challenge_answer(sid, qid, "Option B is also right per NIST SP 800-53.")
    answer_current(tutor, sid, False)
    with pytest.raises(TutorError):
        tutor.challenge_answer(sid, qid, "no")
    assert tutor.challenge_answer(sid, qid, "Option B is also right per NIST SP 800-53.") == {"ok": True}
    row = tutor.conn.execute("SELECT detail_json FROM events WHERE kind='answer_challenge'").fetchone()
    assert json.loads(row["detail_json"])["question_id"] == qid


def test_a_running_mock_cannot_be_challenged(client, tutor):
    sid = tutor.start_mock("half")
    qid = tutor.session_state(sid)["current"]["question"]["id"]
    r = client.post(f"/api/sessions/{sid}/challenge", json={"question_id": qid, "reason": "Looks wrong to me."},
                    headers=HDR)
    assert r.status_code == 409
    tutor.abandon(sid)


# ------------------------------------------------------------------ weak areas
def _answer_n(t: Tutor, objective: str, n: int, right: bool) -> None:
    sid = t.start_practice(objectives=[objective], n=n)
    for _ in range(n):
        answer_current(t, sid, right)
        t.advance(sid)


def test_weak_areas_on_an_empty_database(tutor):
    w = tutor.weak_areas()
    assert len(w["objectives"]) == len(tutor.b.objectives_by_id)
    assert {o["state"] for o in w["objectives"]} == {"not_started"}
    assert w["pbq"] == []


def test_weak_areas_ranks_weakest_first_and_keeps_thin_samples_out(tutor):
    _answer_n(tutor, "1.1", 3, False)
    _answer_n(tutor, "1.2", 3, True)
    _answer_n(tutor, "1.3", 3, False)
    _answer_n(tutor, "1.4", 3, True)
    sid = tutor.start_practice(objectives=["2.1"], n=3)
    answer_current(tutor, sid, False)
    by_id = {o["id"]: o for o in tutor.weak_areas()["objectives"]}
    assert by_id["1.1"]["state"] == "weak" and by_id["1.2"]["state"] == "ok"
    assert by_id["2.1"]["state"] == "thin" and by_id["2.2"]["state"] == "not_started"
    order = [o["id"] for o in tutor.weak_areas()["objectives"]]
    assert set(order[:2]) == {"1.1", "1.3"} and order[-1] != "1.1"
    assert by_id["1.1"]["weak_topics"] and by_id["1.1"]["lessons"]


def test_weak_areas_counts_first_attempts_only(tutor):
    _answer_n(tutor, "1.1", 3, False)
    # Wrong answers add follow-up questions, so take the questions actually answered from the log.
    qids = [r["question_id"] for r in tutor.conn.execute("SELECT question_id FROM attempts")]
    before = {o["id"]: o for o in tutor.weak_areas()["objectives"]}["1.1"]
    for qid in qids:
        again = tutor.create_session("practice", [qid], "repeat")
        answer_current(tutor, again, True)
    after = {o["id"]: o for o in tutor.weak_areas()["objectives"]}["1.1"]
    assert before["first_attempts"] == len(qids) >= 3 and before["accuracy"] == 0
    assert after["first_attempts"] == before["first_attempts"] and after["accuracy"] == 0


def test_weak_areas_leaks_no_answers(client, tutor):
    _answer_n(tutor, "1.1", 3, False)
    body = client.get("/api/weak-areas").get_json()
    assert not SECRET_KEYS & set(_walk_keys(body))
    assert "qid" not in json.dumps(body) and "question_id" not in json.dumps(body)


def test_contrast_drill_can_be_started_from_an_unordered_pair(tutor):
    for _ in range(2):
        sid = tutor.start_practice(topics=["1.1.categories"], n=3)
        answer_current(tutor, sid, False)
    pair = tutor.confusion_pairs()[0]
    cid = tutor.start_contrast(tags=[pair["correct"], pair["chosen"]])
    assert tutor.session_state(cid)["kind"] == "contrast"
    with pytest.raises(TutorError):
        tutor.start_contrast(tags=["no-such-concept", "other-concept"])


def test_merged_pairs_ignore_direction_and_keep_the_biggest_first():
    rows = [{"chosen": "a", "correct": "b", "count": 3}, {"chosen": "b", "correct": "a", "count": 2},
            {"chosen": "c", "correct": "d", "count": 4}]
    out = Tutor._merged_pairs(rows)
    assert out == [{"count": 5, "tags": ["a", "b"]}, {"count": 4, "tags": ["c", "d"]}]


def test_contrast_tags_must_be_a_list_of_text(tutor):
    for bad in (5, {"a": 1}, [1, 2]):
        with pytest.raises(TutorError):
            tutor.start_contrast(tags=bad)


# ------------------------------------------------------------------ unseen questions
def test_unseen_summary_counts_only_practice_questions_never_answered(tutor):
    before = tutor.unseen_summary()
    assert before["unseen"] == before["total"] > 0
    sid = tutor.start_practice(objectives=["1.1"], n=3)
    answer_current(tutor, sid, True)
    after = tutor.unseen_summary()
    row = next(o for o in after["objectives"] if o["id"] == "1.1")
    old = next(o for o in before["objectives"] if o["id"] == "1.1")
    assert row["unseen"] == old["unseen"] - 1 and row["total"] == old["total"]
    mock_only = {q["id"] for q in tutor.b.questions if q.get("mock_only")}
    practice = {q["id"] for q in tutor.b.practice_questions}
    assert not mock_only & practice


def test_unseen_only_practice_never_repeats_an_answered_question(tutor):
    sid = tutor.start_practice(objectives=["1.1"], n=4)
    for _ in range(2):
        answer_current(tutor, sid, True)
        tutor.advance(sid)
    answered = {r["question_id"] for r in tutor.conn.execute("SELECT question_id FROM attempts")}
    new = tutor.start_practice(objectives=["1.1"], n=10, unseen_only=True)
    ids = {i["qid"] for i in json.loads(tutor._session(new)["items_json"])}
    assert ids and not ids & answered


def test_unseen_only_practice_refuses_when_nothing_is_left(tutor):
    for q in tutor.b.practice_questions:
        if q["objective_id"] == "1.1" and q["type"] in ("single", "multi"):
            sid = tutor.create_session("practice", [q["id"]], "x")
            answer_current(tutor, sid, True)
    with pytest.raises(TutorError):
        tutor.start_practice(objectives=["1.1"], unseen_only=True)


def test_unseen_api_leaks_nothing_and_only_true_means_unseen_only(client, tutor):
    body = client.get("/api/unseen").get_json()
    assert not SECRET_KEYS & set(_walk_keys(body))
    assert "stem" not in json.dumps(body) and "qid" not in json.dumps(body)
    def title(flag):
        r = client.post("/api/sessions", json={"kind": "practice", "objectives": ["1.1"], "n": 3, "unseen_only": flag},
                        headers=HDR)
        assert r.status_code == 200
        return tutor.session_state(r.get_json()["session_id"])["title"]
    assert title(True).endswith("(unseen questions)")
    assert not title("yes").endswith("(unseen questions)")


# ------------------------------------------------------------------ quick recall
def _q(stem, options, qtype="single"):
    return {"type": qtype, "stem": stem, "options": [{"text": t} for t in options]}


def test_quick_recall_is_short_single_answer_without_an_exhibit():
    short = ["Hot site", "Cold site", "Warm site", "Mobile site"]
    assert Tutor._is_quick_recall(_q("Which site type is ready to run now?", short))
    assert not Tutor._is_quick_recall(_q("Which site type is ready to run now?", short, qtype="multi"))
    assert not Tutor._is_quick_recall(_q("Read the log.\n```\nline 1\n```\nWhich host is infected?", short))
    assert not Tutor._is_quick_recall(_q("Which site type is ready to run now?", short[:3] + ["A site that holds copies of every file"]))
    assert not Tutor._is_quick_recall(_q("word " * 40, short))


def test_quick_recall_ignores_bracketed_acronym_expansions():
    options = ["SAE (Simultaneous Authentication of Equals)", "EAP (Extensible Authentication Protocol)", "WEP", "WPS"]
    assert Tutor._is_quick_recall(_q("Which protocol replaced the four-way handshake?", options))


def test_quick_recall_practice_draws_only_matching_questions(tutor, monkeypatch):
    chosen = {q["id"] for q in tutor.b.practice_questions if q["type"] == "single"}
    keep = set(sorted(chosen)[:6])
    monkeypatch.setattr(Tutor, "_is_quick_recall", staticmethod(lambda q: q["id"] in keep))
    sid = tutor.start_practice(n=10, quick_recall=True)
    ids = {i["qid"] for i in json.loads(tutor._session(sid)["items_json"])}
    assert ids and ids <= keep
    assert tutor.session_state(sid)["title"].endswith("(quick recall)")


def test_quick_recall_refuses_when_nothing_matches(tutor):
    # The synthetic content has long options, so nothing counts as quick recall.
    with pytest.raises(TutorError):
        tutor.start_practice(n=5, quick_recall=True)


def test_api_only_true_turns_quick_recall_on(client, tutor, monkeypatch):
    keep = {q["id"] for q in tutor.b.practice_questions if q["type"] == "single"}
    monkeypatch.setattr(Tutor, "_is_quick_recall", staticmethod(lambda q: q["id"] in keep))

    def title(flag):
        r = client.post("/api/sessions", json={"kind": "practice", "n": 3, "quick_recall": flag}, headers=HDR)
        assert r.status_code == 200
        return tutor.session_state(r.get_json()["session_id"])["title"]
    assert title(True).endswith("(quick recall)")
    assert not title("yes").endswith("(quick recall)")


# ------------------------------------------------------------------ exam day sheet and acronym study
def test_acronym_study_orders_by_how_often_an_acronym_is_met():
    from types import SimpleNamespace
    questions = {
        "a": {"stem": "A SIEM (security information and event management) alert fires.", "options": [{"text": "EDR"}, {"text": "IPS"}]},
        "b": {"stem": "Which SIEM rule is best?", "options": [{"text": "SIEM"}, {"text": "WAF"}]},
        "c": {"stem": "A SIEM feeds the SOC.", "options": [{"text": "EDR"}]},
        "d": {"stem": "Retired question about DLP.", "retired": True, "options": []},
    }
    acronyms = [{"acronym": "DLP", "expansion": "Data Loss Prevention"}, {"acronym": "EDR", "expansion": "Endpoint Detection\n and Response"},
                {"acronym": "SIEM", "expansion": "Security Information and Event Management"},
                {"acronym": "WAF", "expansion": "Web Application Firewall"}, {"acronym": "SOC", "expansion": "Security Operations Center"}]
    out = Tutor.acronym_study(SimpleNamespace(b=SimpleNamespace(acronyms=acronyms, questions_by_id=questions)))
    order = [(r["acronym"], r["questions"], r["tier"]) for r in out["rows"]]
    # SIEM is in three questions (tier 1, counted once per question); the bracketed expansion is ignored.
    assert order == [("SIEM", 3, 1), ("EDR", 2, 2), ("SOC", 1, 2), ("WAF", 1, 2), ("DLP", 0, 3)]
    assert out["tiers"] == {1: 1, 2: 3, 3: 1}
    assert next(r for r in out["rows"] if r["acronym"] == "EDR")["expansion"] == "Endpoint Detection and Response"


def test_acronym_study_lists_every_official_acronym_once(tutor):
    out = tutor.acronym_study()
    assert len(out["rows"]) == len(tutor.b.acronyms)
    assert sum(out["tiers"].values()) == len(out["rows"])
    assert [r["tier"] for r in out["rows"]] == sorted(r["tier"] for r in out["rows"])


def test_exam_day_sheet_and_acronym_api(client):
    sheet = client.get("/api/exam-day-sheet").get_json()["html"]
    assert "mix-ups" in sheet
    assert "—" not in sheet and "<script" not in sheet
    body = client.get("/api/acronym-study").get_json()
    assert not SECRET_KEYS & set(_walk_keys(body))
    assert set(body["tiers"]) == {"1", "2", "3"}


def test_analytics_first_try_ignores_repeats(tutor):
    qid = next(q["id"] for q in tutor.b.practice_questions if q["objective_id"] == "1.1" and q["type"] == "single")
    topic = tutor.b.questions_by_id[qid]["topics"][0]

    def first_try():
        obj = next(o for o in tutor.analytics()["objectives"] if o["id"] == "1.1")
        return obj["first_try"], next(t for t in obj["topics"] if t["id"] == topic)["first_try"]

    assert first_try()[0] == {"accuracy": None, "n": 0}
    answer_current(tutor, tutor.create_session("practice", [qid], "x"), False)
    assert first_try()[0] == {"accuracy": 0.0, "n": 1}
    answer_current(tutor, tutor.create_session("practice", [qid], "x"), True)
    obj_first, topic_first = first_try()
    assert obj_first == {"accuracy": 0.0, "n": 1} and topic_first == {"accuracy": 0.0, "n": 1}


def test_unseen_only_mock_never_includes_an_answered_question(tutor):
    for q in tutor.b.practice_questions[:12]:
        answer_current(tutor, tutor.create_session("practice", [q["id"]], "x"), True)
    seen = tutor._answered_ids()
    sid = tutor.start_mock("half", unseen_only=True)
    ids = [i["qid"] for i in json.loads(tutor._session(sid)["items_json"])]
    assert len(ids) == 45 and not set(ids) & seen


def test_unseen_only_mock_refuses_instead_of_falling_back_to_repeats(client, tutor):
    left = {q["id"] for q in tutor.b.questions[:5]}
    for q in tutor.b.questions:
        if q["id"] not in left:
            answer_current(tutor, tutor.create_session("practice", [q["id"]], "x"), True)
    with pytest.raises(TutorError) as e:
        tutor.start_mock("half", unseen_only=True)
    assert e.value.status == 409 and "unseen" in str(e.value)
    r = client.post("/api/sessions", json={"kind": "mock", "length": "half", "unseen_only": True}, headers=HDR)
    assert r.status_code == 409
    r = client.post("/api/sessions", json={"kind": "mock", "length": "half", "unseen_only": "yes"}, headers=HDR)
    assert r.status_code == 200


def test_the_page_keeps_the_built_by_jatzo_credit_and_licence_notice(client):
    page = client.get("/").get_data(as_text=True)
    assert "Built by Jatzo" in page and 'href="https://jatzo.co.uk/' in page
    assert '/static/brand/jatzo-48.png' in page and 'rel="license" href="/notice"' in page
    assert client.get("/static/brand/jatzo-48.png").status_code == 200
    notice = client.get("/notice")
    assert notice.status_code == 200 and "section 7(b)" in notice.get_data(as_text=True)


def test_acronym_study_says_when_the_official_list_is_ready(tutor):
    assert tutor.acronym_study()["official_ready"] is True
