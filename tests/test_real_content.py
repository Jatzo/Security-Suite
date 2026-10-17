# SPDX-License-Identifier: GPL-3.0-only
# Additional terms apply under GPLv3 section 7: see NOTICE.md.
"""Checks on the real course data: official objective structure, the supplied guide, and the
authored lessons and question bank."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from tutor import official
from tutor.content import coverage_matrix, load_all, load_objectives

ROOT = Path(__file__).resolve().parent.parent
OFFICIAL_WEIGHTS = {"1": 12, "2": 22, "3": 18, "4": 28, "5": 20}
OFFICIAL_OBJECTIVE_COUNTS = {"1": 4, "2": 5, "3": 4, "4": 9, "5": 6}


@pytest.fixture(scope="module")
def real():
    return load_all()


def test_official_domains_weights_and_objectives():
    obj = load_objectives()
    assert {d["id"]: d["weight"] for d in obj["domains"]} == OFFICIAL_WEIGHTS
    assert {d["id"]: len(d["objectives"]) for d in obj["domains"]} == OFFICIAL_OBJECTIVE_COUNTS
    names = [d["name"] for d in obj["domains"]]
    assert names == ["General Security Concepts", "Threats, Vulnerabilities, and Mitigations", "Security Architecture",
                     "Security Operations", "Security Program Management and Oversight"]


def test_the_repository_ships_no_official_item_text():
    raw = json.loads((ROOT / "data" / "objectives.json").read_text(encoding="utf-8"))
    for d in raw["domains"]:
        for o in d["objectives"]:
            for t in o["topics"]:
                assert "items" not in t, t["id"]
                assert all(isinstance(r["b"], int) and all(isinstance(i, int) for i in r["p"]) for r in t["item_refs"])
    ignored = {"official", ".pytest_tmp", ".pytest_cache", "progress", ".uitest", "__pycache__", ".git"}
    shipped = {p.name for p in ROOT.rglob("*") if p.is_file() and not ignored & set(p.relative_to(ROOT).parts)}
    assert not any(n.lower().endswith(".pdf") for n in shipped)
    assert "pages.json" not in shipped and "acronyms.json" not in shipped


def test_official_items_rebuild_from_the_downloaded_pdf():
    pdf = official.pdf_path()
    if not pdf.exists():
        pytest.skip("official objectives PDF not downloaded; run scripts/fetch_official.py")
    objectives = json.loads((ROOT / "data" / "objectives.json").read_text(encoding="utf-8"))
    items, problems = official.build_items(objectives, pdf)
    assert problems == []
    assert len(items) == 134
    assert items["1.1.types"] == ["Preventive", "Deterrent", "Detective", "Corrective", "Compensating", "Directive"]


def test_official_acronyms_build_from_the_downloaded_pdf():
    if not official.pdf_path().exists():
        pytest.skip("official objectives PDF not downloaded; run scripts/fetch_official.py")
    lookup = {a["acronym"]: a["expansion"] for a in official.build_acronyms(official.pdf_path())}
    assert len(lookup) > 300
    assert lookup["SOAR"].startswith("Security Orchestration")
    assert lookup["XSS"] == "Cross-site Scripting"


def test_real_content_has_no_validation_errors(real):
    assert real.report.errors == [], real.report.errors[:20]


def test_every_topic_has_a_lesson_and_questions(real):
    rows = coverage_matrix(real)
    gaps = [r["topic_id"] for r in rows if r["status"] != "covered"]
    assert gaps == [], f"uncovered sub-objectives: {gaps}"


def test_every_objective_has_enough_questions_for_mocks(real):
    counts = {}
    for q in real.questions:
        counts[q["objective_id"]] = counts.get(q["objective_id"], 0) + 1
    assert set(counts) == set(real.objectives_by_id)
    assert min(counts.values()) >= 8
    assert sum(1 for q in real.questions if q["type"].startswith("pbq")) >= 10


def test_question_bank_is_mostly_scenario_based(real):
    scen = sum(1 for q in real.questions if q["style"] in ("scenario", "best", "first", "negative", "pbq"))
    assert scen / len(real.questions) >= 0.6


def test_guide_section_topics_exist(real):
    for s in real.guide_sections["sections"]:
        for t in s["topics"]:
            assert t in real.topics_by_id


@pytest.fixture(scope="module")
def drill_tags(real):
    import sqlite3

    from tutor.engine import Tutor
    return Tutor(sqlite3.connect(":memory:"), real).drill_tags  # __init__ only reads the bundle


def _concept_maps(real):
    """(question, allowed answers, concepts map) for every PBQ map in the bank."""
    for q in real.questions:
        if q["type"] == "pbq_match" and "concepts" in q:
            yield q, q["categories"], q["concepts"]
        if q["type"] == "pbq_log":
            for f in q["fields"]:
                if "concepts" in f:
                    yield q, f["options"], f["concepts"]


def test_pbq_concept_maps_point_at_drillable_tags_in_the_same_objective(real, drill_tags):
    maps = list(_concept_maps(real))
    assert len(maps) >= 40
    tag_objectives: dict[str, set[str]] = {}
    for q in real.questions:
        if q["type"] in ("single", "multi"):
            tags = {q["concept"]} | {o["concept"] for o in q["options"] if o["correct"] and o.get("concept")}
            for t in tags:
                tag_objectives.setdefault(t, set()).add(q["objective_id"])
    for q, allowed, concepts in maps:
        assert set(concepts) <= set(allowed), q["id"]
        assert len(set(concepts.values())) == len(concepts), f"{q['id']} maps two answers to one tag"
        for answer, tag in concepts.items():
            assert tag in drill_tags, f"{q['id']}: {answer} -> {tag} has no questions a drill could use"
            assert q["objective_id"] in tag_objectives[tag], f"{q['id']}: {tag} is not taught in this objective"


def test_wrong_match_on_a_mapped_pbq_starts_a_two_sided_drill(real, tmp_path):
    from tutor import db as dbm
    from tutor.engine import Tutor

    conn, _ = dbm.open_database(tmp_path / "progress.db")
    tutor = Tutor(conn, real, seed=3)
    q = real.questions_by_id["1.1-pbq01"]
    first = q["pairs"][0]
    wrong = next(c for c in q["concepts"] if c != first["answer"] and c not in first.get("accept", []))
    for _ in range(2):
        sid = tutor.create_session("pbq_practice", [q["id"]])
        toks = json.loads(tutor._session(sid)["items_json"])[0]["pair_tokens"]
        answers = {toks[i]: p["answer"] for i, p in enumerate(q["pairs"])}
        answers[toks[0]] = wrong
        tutor.submit_answer(sid, q["id"], {"answers": answers}, 2)
        tutor.finish_session(sid)
    pair = tutor.confusion_pairs()[0]
    assert (pair["chosen"], pair["correct"]) == (q["concepts"][wrong], q["concepts"][first["answer"]])
    cid = tutor.start_contrast()
    drill = [real.questions_by_id[i["qid"]] for i in json.loads(tutor._session(cid)["items_json"])]
    served = {d["concept"] for d in drill} | {o["concept"] for d in drill for o in d["options"] if o["correct"]}
    assert {pair["chosen"], pair["correct"]} <= served, served
    conn.close()


def test_guide_section_topics_exist(real):
    for s in real.guide_sections["sections"]:
        for t in s["topics"]:
            assert t in real.topics_by_id
