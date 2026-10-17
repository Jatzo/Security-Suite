# SPDX-License-Identifier: GPL-3.0-only
# Additional terms apply under GPLv3 section 7: see NOTICE.md.
"""Interactive PBQs: network diagram placement, firewall rule entry and log analysis."""
from __future__ import annotations

import copy
import json

import pytest

from tutor import pbq
from tutor.content import ValidationReport, validate_question
from tutor.engine import TutorError

from .conftest import diagram_item, firewall_item, log_item, response_for

SECRET_KEYS = {"correct", "rationale", "misconception", "misconceptions", "explanation", "teaching_point",
               "reinforcement_example", "answer", "accept", "tests", "expect", "model_rules", "flag_lines",
               "optional_lines", "concepts"}
FW, LOG, DIAGRAM = "4.5-pbq03", "4.5-pbq04", "4.5-pbq05"


def _keys(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from _keys(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _keys(v)


def _session(tutor, qid, kind="pbq_practice"):
    sid = tutor.create_session(kind, [qid])
    return sid, tutor.b.questions_by_id[qid]


def _item(tutor, sid):
    return json.loads(tutor._session(sid)["items_json"])[0]


def _errors(bundle, q):
    report = ValidationReport()
    validate_question(q, bundle.topics_by_id, report, "test")
    return report.errors


# ------------------------------------------------------------------ nothing leaks before answering
@pytest.mark.parametrize("qid", [FW, LOG, DIAGRAM])
def test_public_payload_hides_answers(tutor, qid):
    sid, _ = _session(tutor, qid)
    cur = tutor.session_state(sid)["current"]
    assert not set(_keys(cur)) & SECRET_KEYS, set(_keys(cur)) & SECRET_KEYS


def test_firewall_choices_are_sorted_not_authored_order(tutor):
    sid, q = _session(tutor, FW)
    pub = tutor.session_state(sid)["current"]["question"]
    assert pub["choices"]["destination"] == ["Any", "Admin workstation", "Internal LAN", "Web server"]
    assert pub["choices"]["port"] == ["Any", "22", "443", "3389"]
    assert pub["rule_count"] == q["rule_count"]


# ------------------------------------------------------------------ firewall grading
def test_firewall_model_rules_pass(tutor):
    sid, q = _session(tutor, FW)
    r = tutor.submit_answer(sid, FW, response_for(tutor, sid, q, True), 3)
    assert r["correct"] and r["score"] == 1.0
    assert all(t["ok"] for t in r["tests"]) and r["model_rules"] == q["model_rules"]


def test_firewall_allow_all_scores_half(tutor):
    sid, q = _session(tutor, FW)
    r = tutor.submit_answer(sid, FW, response_for(tutor, sid, q, False), 1)  # one allow-any rule
    assert not r["correct"] and r["score"] == pytest.approx(0.5)


@pytest.mark.parametrize("kind", ["pbq_practice", "mock"])
def test_firewall_untouched_table_is_refused_not_scored(tutor, kind):
    sid, q = _session(tutor, FW, kind=kind)
    with pytest.raises(TutorError, match="at least one rule"):
        tutor.submit_answer(sid, FW, {"rules": [{}] * q["rule_count"]}, 2)
    assert tutor.conn.execute("SELECT COUNT(*) AS c FROM attempts").fetchone()["c"] == 0
    assert tutor.session_state(sid)["answered"] == 0


def test_firewall_rule_order_matters(tutor):
    sid, q = _session(tutor, FW)
    deny_first = [{"source": "Any", "destination": "Any", "protocol": "Any", "port": "Any", "action": "Deny"}]
    rules = deny_first + q["model_rules"]
    r = tutor.submit_answer(sid, FW, {"rules": rules}, 2)
    assert not r["correct"]
    blocked = [t for t in r["tests"] if t["expect"] == "Allow"]
    assert all(t["got"] == "Deny" and t["rule"] == 1 for t in blocked)


def test_firewall_unmatched_traffic_hits_implicit_deny(bundle):
    q = bundle.questions_by_id[FW]
    action, rule_no = pbq.decide(q, q["model_rules"], q["tests"][3])  # ping: no rule covers ICMP
    assert (action, rule_no) == ("Deny", None)


@pytest.mark.parametrize("bad", [
    {"rules": []},                                                               # wrong row count
    {"rules": [{"source": "Any"}, {}, {}]},                                      # half-filled row
    {"rules": [{"source": "Any", "destination": "Web server", "protocol": "TCP", "port": "8080",
                "action": "Allow"}, {}, {}]},                                    # value not offered
    {"rules": [{"source": "Any", "destination": "Web server", "protocol": "TCP", "port": "443",
                "action": "Allow", "comment": "x"}, {}, {}]},                    # unknown key
    {"rules": "allow all"},
])
def test_firewall_malformed_responses_rejected(tutor, bad):
    sid, _ = _session(tutor, FW)
    with pytest.raises(TutorError):
        tutor.submit_answer(sid, FW, bad, 2)


# ------------------------------------------------------------------ log grading
def test_log_right_answer_and_optional_line_is_neutral(tutor):
    sid, q = _session(tutor, LOG)
    resp = response_for(tutor, sid, q, True)
    resp["lines"] = resp["lines"] + q["optional_lines"]
    r = tutor.submit_answer(sid, LOG, resp, 3)
    assert r["correct"] and r["score"] == 1.0
    assert [i for i, line in enumerate(r["log_lines"]) if line["attack"]] == q["flag_lines"]


def test_log_partial_credit(tutor):
    sid, q = _session(tutor, LOG)
    resp = response_for(tutor, sid, q, True)
    resp["lines"] = [q["flag_lines"][0], 0]  # one right line and one benign line: overlap 1 of 4
    r = tutor.submit_answer(sid, LOG, resp, 2)
    assert not r["correct"] and r["score"] == pytest.approx((0.25 + 2) / 3)


def test_log_wrong_field_shows_misconception_and_feeds_drill(tutor):
    for _ in range(2):
        sid, q = _session(tutor, LOG)
        r = tutor.submit_answer(sid, LOG, response_for(tutor, sid, q, False), 1)
        assert r["misconception"] == "Brute force targets one account."
        tutor.finish_session(sid)
    pair = tutor.confusion_pairs()[0]
    assert (pair["chosen"], pair["correct"]) == (q["fields"][0]["concepts"]["Brute force"],
                                                 q["fields"][0]["concepts"]["Password spraying"])
    cid = tutor.start_contrast()
    assert tutor.session_state(cid)["kind"] == "contrast"


@pytest.mark.parametrize("bad", [
    {"lines": [99], "fields": {}},
    {"lines": [True], "fields": {}},
    {"lines": [2, 2], "fields": {}},
    {"lines": [2]},
])
def test_log_malformed_responses_rejected(tutor, bad):
    sid, _ = _session(tutor, LOG)
    with pytest.raises(TutorError):
        tutor.submit_answer(sid, LOG, bad, 2)


def test_log_unanswered_field_rejected(tutor):
    sid, q = _session(tutor, LOG)
    resp = response_for(tutor, sid, q, True)
    resp["fields"].popitem()
    with pytest.raises(TutorError):
        tutor.submit_answer(sid, LOG, resp, 2)


# ------------------------------------------------------------------ diagram (pbq_match with a diagram)
def test_diagram_payload_and_accepted_alternative(tutor):
    sid, q = _session(tutor, DIAGRAM)
    pub = tutor.session_state(sid)["current"]["question"]
    assert [z["name"] for z in pub["diagram"]["zones"]][0] == "Internet" and pub["diagram"]["zones"][0]["drop"] is False
    resp = response_for(tutor, sid, q, True)
    jump = next(i for i, p in enumerate(q["pairs"]) if p.get("accept"))
    resp["answers"][_item(tutor, sid)["pair_tokens"][jump]] = "Internal LAN"
    r = tutor.submit_answer(sid, DIAGRAM, resp, 3)
    assert r["correct"] and r["score"] == 1.0


def test_pbq_category_confusion_without_drillable_tag_is_not_recorded(tutor):
    sid, q = _session(tutor, DIAGRAM)
    tutor.submit_answer(sid, DIAGRAM, response_for(tutor, sid, q, False), 1)
    row = tutor.conn.execute("SELECT chosen_concept, correct_concept FROM attempts ORDER BY id DESC LIMIT 1").fetchone()
    assert row["chosen_concept"] is None and row["correct_concept"] is None
    assert tutor.conn.execute("SELECT COUNT(*) AS c FROM confusions").fetchone()["c"] == 0


# ------------------------------------------------------------------ other session paths
@pytest.mark.parametrize("qid", [FW, LOG, DIAGRAM])
def test_reveal_gives_feedback(tutor, qid):
    sid, _ = _session(tutor, qid)
    r = tutor.reveal(sid, qid)
    assert r["dont_know"] and not r["correct"]


@pytest.mark.parametrize("qid", [FW, LOG])
def test_deferred_save_finish_and_review(tutor, qid):
    sid, q = _session(tutor, qid, kind="mock")
    saved = tutor.submit_answer(sid, qid, response_for(tutor, sid, q, True), 3)
    assert saved["saved"] and "correct" not in saved
    tutor.finish_session(sid)
    review = tutor.session_review(sid)
    fb = review["items"][0]["feedback"]
    assert fb["correct"] and fb["score"] == 1.0
    assert ("tests" in fb) if qid == FW else ("log_lines" in fb)


def test_pbq_practice_includes_every_pbq_type(tutor):
    sid = tutor.start_pbq_practice(n=200)
    types = {tutor.b.questions_by_id[i["qid"]]["type"] for i in json.loads(tutor._session(sid)["items_json"])}
    assert {"pbq_match", "pbq_order", "pbq_firewall", "pbq_log"} <= types


# ------------------------------------------------------------------ validator
def test_validator_accepts_fixture_items(bundle):
    t = "4.5.firewall"
    assert not _errors(bundle, firewall_item("4.5-pbq10", "4.5", t))
    assert not _errors(bundle, log_item("4.5-pbq11", "4.5", t, ["a-tag", "b-tag"]))
    assert not _errors(bundle, diagram_item("4.5-pbq12", "4.5", t))


def test_validator_rejects_model_rules_that_fail_tests(bundle):
    q = firewall_item("4.5-pbq10", "4.5", "4.5.firewall")
    q["model_rules"][0]["action"] = "Deny"
    assert any("model_rules fail tests" in e for e in _errors(bundle, q))


def test_validator_enforces_least_privilege(bundle):
    q = firewall_item("4.5-pbq10", "4.5", "4.5.firewall")
    q["tests"] = [t for t in q["tests"] if t["description"] != "HTTPS to a LAN host"]
    assert any("destination could be 'Any'" in e for e in _errors(bundle, q))


def test_validator_log_rules(bundle):
    q = log_item("4.5-pbq11", "4.5", "4.5.firewall", ["a-tag", "b-tag"])
    bad = copy.deepcopy(q)
    del bad["fields"][0]["misconceptions"]["Replay"]
    assert any("misconception for every wrong option" in e for e in _errors(bundle, bad))
    bad = copy.deepcopy(q)
    bad["optional_lines"] = [2]
    assert any("optional_lines" in e for e in _errors(bundle, bad))
    bad = copy.deepcopy(q)
    bad["fields"][1]["options"][0] = "None of the above"
    assert _errors(bundle, bad)


def test_validator_diagram_rules(bundle):
    q = diagram_item("4.5-pbq12", "4.5", "4.5.firewall")
    bad = copy.deepcopy(q)
    bad["diagram"]["zones"][1]["name"] = "Perimeter"
    assert any("must also be a category" in e for e in _errors(bundle, bad))
    bad = copy.deepcopy(q)
    bad["pairs"][1]["item"] = bad["pairs"][0]["item"]
    assert any("duplicate item text" in e for e in _errors(bundle, bad))
    bad = copy.deepcopy(q)
    bad["pairs"][2]["accept"] = ["Screened subnet"]
    assert any("'accept'" in e for e in _errors(bundle, bad))


# The edge sits at row 1, col 2 and links to both the screened subnet and the LAN.
@pytest.mark.parametrize("screened_cell, lan_cell, hidden", [
    ((2, 2), (3, 2), True),   # edge to LAN runs straight down under the screened subnet
    ((2, 3), (3, 4), True),   # edge to LAN runs diagonally under the screened subnet
    ((1, 3), (2, 2), False),  # every link joins neighbouring cells
    ((1, 3), (2, 3), False),  # neighbouring diagonal
])
def test_validator_rejects_links_that_skip_a_cell(bundle, screened_cell, lan_cell, hidden):
    q = diagram_item("4.5-pbq12", "4.5", "4.5.firewall")
    zones = {z["name"]: z for z in q["diagram"]["zones"]}
    zones["Screened subnet"].update(row=screened_cell[0], col=screened_cell[1])
    zones["Internal LAN"].update(row=lan_cell[0], col=lan_cell[1])
    errors = _errors(bundle, q)
    assert any("must join neighbouring cells" in e for e in errors) is hidden, errors


def test_validator_link_check_survives_bad_zone(bundle):
    q = diagram_item("4.5-pbq12", "4.5", "4.5.firewall")
    q["diagram"]["zones"][2]["row"] = "two"
    errors = _errors(bundle, q)
    assert any("row and col from 1 to 6" in e for e in errors)
