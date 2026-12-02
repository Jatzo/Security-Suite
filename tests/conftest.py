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


def _common(qid: str, oid: str, topic: str, qtype: str) -> dict:
    return {"id": qid, "objective_id": oid, "topics": [topic], "type": qtype, "style": "pbq", "difficulty": 2,
            "concept": f"concept-{topic.replace('.', '-')}", "explanation": "E.", "teaching_point": "T.",
            "reinforcement_example": "R."}


def firewall_item(qid: str, oid: str, topic: str) -> dict:
    web, admin, lan_host, outside = "172.16.10.10", "10.0.5.20", "10.0.1.9", "203.0.113.7"

    def test(desc, src, dst, proto, port, expect):
        return {"description": desc, "source": src, "destination": dst, "protocol": proto, "port": port,
                "expect": expect, "rationale": f"Rationale: {desc}."}
    return {**_common(qid, oid, topic, "pbq_firewall"),
            "stem": "Write rules so that the public can reach the shop and only the admin can manage it.",
            "networks": [{"name": "Web server", "cidr": f"{web}/32"}, {"name": "Internal LAN", "cidr": "10.0.0.0/16"},
                         {"name": "Admin workstation", "cidr": f"{admin}/32"}],
            "protocols": ["TCP", "UDP", "ICMP"], "ports": ["443", "22", "3389"], "rule_count": 3,
            "tests": [test("Customer HTTPS", outside, web, "TCP", 443, "Allow"),
                      test("Admin SSH", admin, web, "TCP", 22, "Allow"),
                      test("Other LAN host SSH", lan_host, web, "TCP", 22, "Deny"),
                      test("Ping from outside", outside, web, "ICMP", None, "Deny"),
                      test("HTTPS to a LAN host", outside, lan_host, "TCP", 443, "Deny"),
                      test("SSH from outside", outside, web, "TCP", 22, "Deny"),
                      test("QUIC to the web server", outside, web, "UDP", 443, "Deny"),
                      test("Admin SSH to a LAN host", admin, lan_host, "TCP", 22, "Deny"),
                      test("Admin SSH over UDP", admin, web, "UDP", 22, "Deny"),
                      test("Admin RDP", admin, web, "TCP", 3389, "Deny")],
            "model_rules": [{"source": "Any", "destination": "Web server", "protocol": "TCP", "port": "443", "action": "Allow"},
                            {"source": "Admin workstation", "destination": "Web server", "protocol": "TCP", "port": "22",
                             "action": "Allow"}]}


def log_item(qid: str, oid: str, topic: str, tags: list[str]) -> dict:
    return {**_common(qid, oid, topic, "pbq_log"),
            "stem": "Review the authentication log and identify the attack.", "log_source": "VPN gateway log",
            "log": ["09:00 login ok user=amy src=10.0.0.4", "09:01 login ok user=raj src=10.0.0.9",
                    "09:02 login fail user=amy src=198.51.100.3", "09:02 login fail user=raj src=198.51.100.3",
                    "09:02 login fail user=lee src=198.51.100.3", "09:03 login fail user=amy src=10.0.0.4",
                    "09:04 logout user=raj src=10.0.0.9"],
            "flag_lines": [2, 3, 4], "optional_lines": [5],
            "fields": [{"prompt": "Which attack is shown?", "options": ["Password spraying", "Brute force", "Replay"],
                        "answer": "Password spraying", "rationale": "One password tried across many accounts.",
                        "misconceptions": {"Brute force": "Brute force targets one account.",
                                           "Replay": "Replay reuses captured traffic."},
                        "concepts": {"Password spraying": tags[0], "Brute force": tags[1]}},
                       {"prompt": "Which address should be blocked?", "options": ["10.0.0.4", "198.51.100.3", "10.0.0.9"],
                        "answer": "198.51.100.3", "rationale": "Every failure came from it.",
                        "misconceptions": {"10.0.0.4": "A single typo is not an attack.",
                                           "10.0.0.9": "That user logged in normally."}}]}


def diagram_item(qid: str, oid: str, topic: str) -> dict:
    return {**_common(qid, oid, topic, "pbq_match"),
            "stem": "Place each control where it belongs on the network diagram.",
            "categories": ["Internet edge", "Screened subnet", "Internal LAN", "Not needed"],
            "pairs": [{"item": "Next-generation firewall", "answer": "Internet edge", "rationale": "Filters at the boundary."},
                      {"item": "Reverse proxy", "answer": "Screened subnet", "rationale": "Faces the public."},
                      {"item": "Jump server", "answer": "Screened subnet", "accept": ["Internal LAN"],
                       "rationale": "Either works when access to it is controlled."},
                      {"item": "Floppy disk", "answer": "Not needed", "rationale": "Irrelevant."}],
            "diagram": {"zones": [{"name": "Internet", "row": 1, "col": 1, "drop": False},
                                  {"name": "Internet edge", "row": 1, "col": 2},
                                  {"name": "Screened subnet", "row": 1, "col": 3},
                                  {"name": "Internal LAN", "row": 2, "col": 2}],
                        "links": [["Internet", "Internet edge"], ["Internet edge", "Screened subnet"],
                                  ["Internet edge", "Internal LAN"]]}}


def build_content(dest: Path) -> None:
    (dest / "lessons").mkdir(parents=True)
    (dest / "questions").mkdir()
    (dest / "guide").mkdir()
    shutil.copy(ROOT / "data" / "objectives.json", dest / "objectives.json")
    objectives = json.loads((dest / "objectives.json").read_text(encoding="utf-8"))
    (dest / "guide" / "pages.json").write_text(json.dumps({"source": {}, "pages": [
        {"page": 1, "printed_page": 1, "text": "Firewall rules and hashing basics."}]}), encoding="utf-8")
    (dest / "guide" / "sections.json").write_text(json.dumps({"sections": [], "accuracy_notes": []}), encoding="utf-8")
    # The app reads the acronym list from data/official/ (built locally by tutor/official.py), so the fixture goes there.
    (dest / "official").mkdir()
    (dest / "official" / "acronyms.json").write_text(json.dumps({"acronyms": [
        {"acronym": "AES", "expansion": "Advanced Encryption Standard"},
        {"acronym": "MFA", "expansion": "Multifactor Authentication"},
        {"acronym": "SIEM", "expansion": "Security Information and Event Management"}]}), encoding="utf-8")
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
            if oid == "4.5":
                tags = [f"concept-{topics[0].replace('.', '-')}", f"concept-{topics[1].replace('.', '-')}"]
                qs += [firewall_item("4.5-pbq03", oid, topics[0]), log_item("4.5-pbq04", oid, topics[0], tags),
                       diagram_item("4.5-pbq05", oid, topics[0])]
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
        return {"answers": {toks[i]: (p["answer"] if right else next(c for c in cats if c != p["answer"]
                                                                     and c not in p.get("accept", [])))
                            for i, p in enumerate(q["pairs"])}}
    if q["type"] == "pbq_firewall":
        rules = q["model_rules"] if right else [
            {"source": "Any", "destination": "Any", "protocol": "Any", "port": "Any", "action": "Allow"}]
        return {"rules": rules + [{}] * (q["rule_count"] - len(rules))}
    if q["type"] == "pbq_log":
        toks = item["field_tokens"]
        return {"lines": q["flag_lines"] if right else [],
                "fields": {toks[i]: (f["answer"] if right else next(o for o in f["options"] if o != f["answer"]))
                           for i, f in enumerate(q["fields"])}}
    toks = item["step_tokens"]
    return {"order": toks if right else list(reversed(toks))}
