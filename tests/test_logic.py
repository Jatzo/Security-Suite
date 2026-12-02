# SPDX-License-Identifier: GPL-3.0-only
# Additional terms apply under GPLv3 section 7: see NOTICE.md.
"""Pure learning-logic tests: mastery, spaced repetition, planning, selection, rendering, validation."""
from __future__ import annotations

import random
from datetime import date, timedelta

from tutor import mastery as mm
from tutor import planner, selector, srs
from tutor.content import ValidationReport, topic_index, load_objectives, validate_question
from tutor.markdown import render

D0 = date(2026, 10, 9)


def ev(day_offset: int, correct: bool, difficulty: int = 2, confidence: int | None = 3, timed: bool = False):
    return mm.AttemptEvidence(D0 + timedelta(days=day_offset), 1.0 if correct else 0.0, correct, difficulty,
                              confidence, timed)


# ------------------------------------------------------------------ mastery
def test_reading_a_lesson_only_introduces():
    assert mm.compute_level([], lesson_seen=True, today=D0).level == mm.INTRODUCED
    assert mm.compute_level([], lesson_seen=False, today=D0).level == mm.NOT_STARTED


def test_one_correct_answer_is_not_mastery():
    r = mm.compute_level([ev(0, True)], True, D0)
    assert r.level == mm.INTRODUCED


def test_progression_requires_spaced_evidence():
    same_day = [ev(0, True, 2), ev(0, True, 3), ev(0, True, 2), ev(0, True, 3), ev(0, True, 3)]
    assert mm.compute_level(same_day, True, D0).level == mm.PRACTISING  # no retention evidence yet
    spaced = [ev(0, True, 2), ev(0, True, 2), ev(1, True, 2), ev(4, True, 3)]
    assert mm.compute_level(spaced, True, D0 + timedelta(days=4)).level == mm.PROFICIENT
    ready = spaced + [ev(9, True, 3, timed=True)]
    assert mm.compute_level(ready, True, D0 + timedelta(days=9)).level == mm.EXAM_READY


def test_guesses_count_less():
    guessed = [ev(0, True, 2, confidence=1) for _ in range(4)]
    assert mm.compute_level(guessed, True, D0).level <= mm.DEVELOPING


def test_wrong_answer_lowers_previous_mastery():
    assert mm.apply_lapse(new_level=mm.PROFICIENT, old_level=mm.EXAM_READY, last_correct=False) == mm.PROFICIENT
    assert mm.apply_lapse(new_level=mm.EXAM_READY, old_level=mm.EXAM_READY, last_correct=False) == mm.PROFICIENT
    assert mm.apply_lapse(new_level=mm.DEVELOPING, old_level=mm.DEVELOPING, last_correct=False) == mm.DEVELOPING


def test_stale_topics_drop_back():
    spaced = [ev(0, True, 2), ev(0, True, 2), ev(1, True, 2), ev(4, True, 3)]
    r = mm.compute_level(spaced, True, D0 + timedelta(days=40))
    assert r.level == mm.PRACTISING and r.evidence["stale"]


def test_objective_level_needs_most_topics():
    assert mm.objective_level([5, 5, 5, 0]) == mm.EXAM_READY
    assert mm.objective_level([5, 5, 0, 0]) == mm.NOT_STARTED
    assert mm.objective_level([3, 3, 3, 1]) == mm.PRACTISING


# ------------------------------------------------------------------ spaced repetition
def test_srs_ladder_and_reset():
    s = srs.SrsState()
    days = []
    today = D0
    for _ in range(4):
        s = srs.update(s, 3, today)
        days.append((s.due - today).days)
        today = s.due
    assert days[:3] == [1, 3, 7]
    assert days[3] > 7
    s2 = srs.update(s, 0, today)
    assert (s2.due - today).days == 1 and s2.reps == 0 and s2.lapses == 1 and s2.ease < s.ease


def test_srs_one_advance_per_day_but_wrong_always_resets():
    s = srs.update(srs.SrsState(), 3, D0)
    again = srs.update(s, 3, D0)
    assert again == s
    wrong = srs.update(s, 0, D0)
    assert wrong.due == D0 + timedelta(days=1)


def test_a_review_that_would_fall_after_the_cut_off_is_not_scheduled():
    s = srs.SrsState(interval=30, reps=5, ease=2.5)
    s = srs.update(s, 3, D0, exam_date=D0 + timedelta(days=10))
    assert s.due is None


def test_short_reviews_before_the_cut_off_are_unchanged():
    s = srs.update(srs.SrsState(), 3, D0, exam_date=D0 + timedelta(days=10))
    assert s.due == D0 + timedelta(days=1)
    wrong = srs.update(s, 0, D0 + timedelta(days=1), exam_date=D0 + timedelta(days=10))
    assert wrong.due == D0 + timedelta(days=2)


def test_nothing_is_scheduled_in_the_last_two_days():
    s = srs.update(srs.SrsState(), 0, D0 + timedelta(days=8), exam_date=D0 + timedelta(days=10))
    assert s.due is None


def test_quality_mapping():
    assert srs.quality(False, 3) == 0
    assert srs.quality(True, 1) == 1
    assert srs.quality(True, None) == 2
    assert srs.quality(True, 3) == 3
    assert srs.quality(True, 3, score=0.5) == 1


# ------------------------------------------------------------------ planner
def _specs(n=40):
    out = []
    for i in range(n):
        dom = str(1 + i * 5 // n)
        out.append(planner.LessonSpec(f"L{dom}.{i}", f"Lesson {i}", f"{dom}.{i % 9 + 1}", dom, 40))
    return out


def test_plan_schedules_every_lesson_once_with_final_phase():
    specs = _specs()
    plan = planner.build_plan(specs, set(), D0, D0 + timedelta(days=30), 120, 6, D0)
    scheduled = [l for d in plan["days"] for l in d["lessons"]]
    assert sorted(scheduled) == sorted(s.id for s in specs)
    assert len(plan["days"]) == 30
    mocks = [a for d in plan["days"] for a in d["activities"] if a["kind"] == "mock"]
    assert len(mocks) == 3
    assert plan["days"][0]["activities"][0]["kind"] == "diagnostic"
    final = [d for d in plan["days"] if d["type"] == "final"]
    assert all(not d["lessons"] for d in final)
    assert any(a["kind"] == "domain_quiz" for d in plan["days"] for a in d["activities"])


def test_rest_day_has_no_new_lessons():
    plan = planner.build_plan(_specs(), set(), D0, D0 + timedelta(days=30), 120, 6, D0)
    for d in plan["days"]:
        if d["type"] == "light":
            assert not d["lessons"] and date.fromisoformat(d["date"]).weekday() == 6


def test_rebalance_carries_unfinished_lessons_forward():
    specs = _specs()
    first = planner.build_plan(specs, set(), D0, D0 + timedelta(days=30), 120, 6, D0)
    later = D0 + timedelta(days=5)
    done = {lid for d in first["days"][:2] for lid in d["lessons"]}
    second = planner.build_plan(specs, done, D0, D0 + timedelta(days=30), 120, 6, later, previous=first,
                                diagnostic_done=True, reason="rebalanced")
    future = {l for d in second["days"] if not d.get("past") for l in d["lessons"]}
    assert future == {s.id for s in specs} - done
    assert all(date.fromisoformat(d["date"]) >= later for d in second["days"] if not d.get("past"))
    assert not any(a["kind"] == "diagnostic" for d in second["days"] if not d.get("past") for a in d["activities"])


def test_overloaded_plan_warns_instead_of_dropping():
    plan = planner.build_plan(_specs(80), set(), D0, D0 + timedelta(days=14), 30, None, D0)
    assert plan["warnings"]
    assert len({l for d in plan["days"] for l in d["lessons"]}) == 80


def test_short_course_still_schedules_everything():
    plan = planner.build_plan(_specs(10), set(), D0, D0 + timedelta(days=3), 120, None, D0)
    assert len({l for d in plan["days"] for l in d["lessons"]}) == 10


# ------------------------------------------------------------------ selector
def _qs():
    out = []
    for i in range(30):
        out.append({"id": f"1.1-{i:03d}", "objective_id": "1.1", "topics": ["1.1.types" if i % 2 else "1.1.categories"],
                    "type": "single", "difficulty": 1 + i % 3, "concept": f"c{i % 5}"})
    return out


def test_selector_prefers_unseen_and_spreads_topics():
    qs = _qs()
    hist = {q["id"]: selector.QuestionHistory(1, D0, True) for q in qs[:20]}
    picked = selector.choose(qs, hist, {}, D0, 6, random.Random(1))
    assert len(picked) == 6
    assert all(int(p[-3:]) >= 20 for p in picked)
    by_topic = {next(q for q in qs if q["id"] == p)["topics"][0] for p in picked}
    assert len(by_topic) == 2


def test_selector_never_repeats_a_concept_while_others_remain():
    qs = _qs()
    picked = selector.choose(qs, {}, {}, D0, 5, random.Random(3))
    concepts = [next(q for q in qs if q["id"] == p)["concept"] for p in picked]
    assert len(set(concepts)) == 5


def test_selector_repeats_a_concept_only_when_the_pool_runs_short():
    qs = _qs()
    picked = selector.choose(qs, {}, {}, D0, 8, random.Random(3))
    assert len(picked) == 8


def test_selector_prefers_concepts_the_learner_has_not_met():
    qs = _qs()
    met = {"c0": 6, "c1": 6, "c2": 6, "c3": 6}
    picked = selector.choose(qs, {}, {}, D0, 1, random.Random(4), concept_history=met)
    assert next(q for q in qs if q["id"] == picked[0])["concept"] == "c4"


def _mock_pool():
    return [{"id": f"{d}.1-{i:03d}", "objective_id": f"{d}.1", "topics": [f"{d}.1.t"], "type": "single",
             "difficulty": 2, "concept": f"{d}c{i % 4}"} for d in "12345" for i in range(8)]


def test_mock_set_spreads_concepts_within_one_mock():
    qs = _mock_pool()
    picked = selector.mock_set(qs, {}, D0, random.Random(5), total=10, pbq_count=0)
    by_id = {q["id"]: q for q in qs}
    concepts = [by_id[p]["concept"] for p in picked]
    assert len(picked) == 10 and len(set(concepts)) == 10


def test_mock_set_prefers_concepts_not_yet_answered():
    qs = _mock_pool()
    met = {"4c0": 6, "4c1": 6, "4c2": 6}
    picked = selector.mock_set(qs, {}, D0, random.Random(6), total=10, pbq_count=0, concept_history=met)
    by_id = {q["id"]: q for q in qs}
    assert "4c3" in {by_id[p]["concept"] for p in picked}


def _pbq_pool(extra_types=("pbq_order", "pbq_log", "pbq_firewall")):
    """Twelve matching PBQs across five domains plus one of each other type, on different domains."""
    pool = [{"id": f"{d}.1-pbq{i:02d}", "objective_id": f"{d}.1", "topics": [f"{d}.1.t"], "type": "pbq_match",
             "difficulty": 2, "concept": f"m{d}{i}"} for d in "12345" for i in range(3)][:12]
    for n, t in enumerate(extra_types):
        d = "1234"[n]
        pool.append({"id": f"{d}.1-pbq9{n}", "objective_id": f"{d}.1", "topics": [f"{d}.1.t"], "type": t,
                     "difficulty": 2, "concept": f"x{n}"})
    return pool


def _mock_pbq_types(pool, seed, count):
    picked = selector.mock_set(pool, {}, D0, random.Random(seed), total=10, pbq_count=count)
    by_id = {q["id"]: q for q in pool}
    return [by_id[p]["type"] for p in picked[:count]], [by_id[p]["objective_id"][0] for p in picked[:count]]


def test_mock_set_mixes_pbq_types_and_keeps_to_one_matching_task():
    pool = _pbq_pool()
    for seed in range(20):
        types, doms = _mock_pbq_types(pool, seed, 4)
        assert len(set(types)) == 4 and types.count("pbq_match") <= 1


def test_mock_set_short_mock_gets_two_different_pbq_types():
    pool = _pbq_pool()
    for seed in range(20):
        types, _ = _mock_pbq_types(pool, seed, 2)
        assert len(set(types)) == 2


def test_mock_set_falls_back_when_only_matching_tasks_exist():
    pool = _pbq_pool(extra_types=())
    types, _ = _mock_pbq_types(pool, 1, 4)
    assert types == ["pbq_match"] * 4


def test_mock_set_limits_matching_when_few_other_types_exist():
    pool = _pbq_pool(extra_types=("pbq_log",))
    types, _ = _mock_pbq_types(pool, 3, 4)
    assert types.count("pbq_log") == 1 and types.count("pbq_match") == 3


def test_realism_warns_when_matching_tasks_dominate_the_pbqs():
    from tutor import realism
    heavy = [{"type": "pbq_match"}] * 3 + [{"type": "pbq_log"}]
    balanced = [{"type": "pbq_match"}] * 2 + [{"type": "pbq_log"}] * 2
    assert realism.pbq_mix(heavy) and not realism.pbq_mix(balanced) and not realism.pbq_mix([])


def test_follow_up_is_a_different_question_on_same_principle():
    qs = _qs()
    q = qs[0]
    f = selector.follow_up(q, qs, {}, {q["id"]}, random.Random(2))
    fq = next(x for x in qs if x["id"] == f)
    assert f != q["id"] and fq["concept"] == q["concept"]


# ------------------------------------------------------------------ markdown
def test_markdown_escapes_html():
    out = render('<script>alert(1)</script> **bold** `x<y`')
    assert "<script>" not in out and "&lt;script&gt;" in out
    assert "<strong>bold</strong>" in out and "<code>x&lt;y</code>" in out


def test_markdown_tables_and_code():
    out = render("| A | B |\n|---|---|\n| 1 | 2 |\n\n```\nallow tcp any any 22\n```\n\n> **Exam tip:** x")
    assert "<table>" in out and "<td>1</td>" in out
    assert "<pre><code>allow tcp any any 22</code></pre>" in out
    assert "<blockquote>" in out


# ------------------------------------------------------------------ validation rules
def _valid_q():
    return {
        "id": "1.1-001", "objective_id": "1.1", "topics": ["1.1.types"], "type": "single", "style": "scenario",
        "difficulty": 2, "concept": "compensating-control",
        "stem": "A hospital cannot encrypt a legacy system and isolates it instead. Which control type is this?",
        "options": [
            {"key": "A", "text": "Corrective", "correct": False, "rationale": "r", "misconception": "m"},
            {"key": "B", "text": "Compensating", "correct": True, "rationale": "r"},
            {"key": "C", "text": "Directive", "correct": False, "rationale": "r", "misconception": "m"},
            {"key": "D", "text": "Deterrent", "correct": False, "rationale": "r", "misconception": "m"},
        ],
        "explanation": "e", "teaching_point": "t", "reinforcement_example": "x",
    }


def _errors(q):
    rep = ValidationReport()
    validate_question(q, topic_index(load_objectives()), rep, "q")
    return rep.errors


def test_validator_accepts_good_question():
    assert _errors(_valid_q()) == []


def test_validator_rejects_em_dash_and_two_correct_answers():
    q = _valid_q()
    q["explanation"] = "This \u2014 that"
    q["options"][0]["correct"] = True
    errs = " ".join(_errors(q))
    assert "em dash" in errs and "exactly one correct" in errs


def test_validator_rejects_letter_references_and_all_of_the_above():
    q = _valid_q()
    q["options"][0]["text"] = "Both B and C"
    q["options"][2]["text"] = "All of the above"
    errs = " ".join(_errors(q))
    assert "refers to another option" in errs and "all of the above" in errs


def test_validator_rejects_official_claims_and_unknown_topics():
    q = _valid_q()
    q["stem"] = "This is a real exam question about controls and their types in practice."
    q["topics"] = ["9.9.nope"]
    errs = " ".join(_errors(q))
    assert "official or real exam" in errs and "unknown topic" in errs


# ------------------------------------------------------------------ realism checks
def _mcq(stem: str, right: str, wrong: list[str]) -> dict:
    opts = [{"key": "ABCD"[i], "text": t, "correct": i == 0} for i, t in enumerate([right] + wrong)]
    return {"type": "single", "stem": stem, "options": opts}


def test_clue_echo_flags_a_stem_word_found_only_in_the_correct_option():
    from tutor import realism
    q = _mcq("An attacker reused a stolen NTLM hash to log in to three servers. Which attack is this?",
             "Pass-the-hash", ["Password spraying", "Golden ticket", "Kerberoasting"])
    assert realism.clue_echo(q) == {"hash"}


def test_clue_echo_ignores_words_shared_by_several_options_and_common_subject_words():
    from tutor import realism
    q = _mcq("Which encryption control BEST protects data on a stolen laptop?",
             "Full-disk encryption", ["File-level encryption", "Data masking", "Network access control"])
    assert realism.clue_echo(q) == set()


def test_validator_rejects_malformed_pool_flags():
    assert _errors({**_valid_q(), "mock_only": True}) == []
    assert any("'retired' must be true or false" in e for e in _errors({**_valid_q(), "retired": "yes"}))
    assert any("cannot also be mock_only" in e for e in _errors({**_valid_q(), "retired": True, "mock_only": True}))
