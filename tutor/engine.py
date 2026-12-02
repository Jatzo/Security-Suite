# SPDX-License-Identifier: GPL-3.0-only
# Additional terms apply under GPLv3 section 7: see NOTICE.md.
"""Tutor service layer: sessions, answers, mastery, revision, planning, dashboard and analytics.

The engine is the only place that writes learning data. Answers to questions never leave the
server until the learner has responded (or explicitly asked to reveal the answer).
"""
from __future__ import annotations

import json
import random
import re
import secrets
import sqlite3
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from . import db as dbm
from . import mastery as mm
from . import pbq, planner, readiness, selector, srs
from .content import QUESTION_TYPES, ContentBundle
from .markdown import render

IMMEDIATE_KINDS = {"knowledge_check", "lesson_test", "practice", "review", "domain_quiz", "cumulative_quiz",
                   "daily_quiz", "remediation", "contrast", "pbq_practice"}
DEFERRED_KINDS = {"diagnostic", "mock"}
TIMED_KINDS = {"mock"}
SESSION_LABELS = {
    "diagnostic": "Diagnostic assessment",
    "knowledge_check": "Knowledge check",
    "lesson_test": "Lesson test",
    "practice": "Practice quiz",
    "review": "Spaced review",
    "domain_quiz": "Domain assessment",
    "cumulative_quiz": "Cumulative quiz",
    "daily_quiz": "End-of-day quiz",
    "remediation": "Weak-area remediation",
    "contrast": "Contrast drill",
    "pbq_practice": "Performance-based practice",
    "mock": "Mock exam",
}
# Enough to clear a normal day's reviews in one sitting (roughly 30 minutes); anything beyond comes
# back in the next session, most overdue first.
MAX_REVIEW_QUESTIONS = 30
# How many of the 10 end-of-day quiz questions go to topics that are due for review.
DAILY_QUIZ_REVIEW_QUESTIONS = 5
MANUAL_ACTIVITIES = {"recall", "exam_technique", "mock_review", "slideshows", "challenge"}
# A hand-written plan for the last days before the exam (data/final_days.json). It replaces what the generated plan
# had for those dates, and is ignored if the exam date it was written for has changed.
FINAL_DAYS_FILE = Path(__file__).resolve().parent.parent / "data" / "final_days.json"
PBQ_TYPES = {t for t in QUESTION_TYPES if t.startswith("pbq")}
# An attempt at a question never answered before. Repeats score about 20 points higher than first
# attempts, so scores that should predict the real exam count first attempts only.
FIRST_ATTEMPT = "NOT EXISTS (SELECT 1 FROM attempts p WHERE p.question_id = a.question_id AND p.id < a.id)"
# Heuristic: below this many first attempts a measure is too noisy (about plus or minus 9 points at 30)
# and readiness falls back to all attempts, saying so.
FIRST_ATTEMPT_MIN = 30
# Weak areas tab heuristic: an objective is weak when its first-attempt accuracy, pulled towards the
# line by WEAK_PRIOR_N imaginary answers at the line, falls below it. With under WEAK_MIN_N first
# answers it is listed as too thin to judge rather than weak or fine.
WEAK_LINE = 0.75
WEAK_PRIOR_N = 3
WEAK_MIN_N = 3
# Quick recall practice: the short, term-style questions CompTIA's public samples lean towards. A question
# counts when it is single answer, has no exhibit, and its stem and every option are short. Words inside
# brackets (acronym expansions) are not counted, so a bracketed expansion never makes a term look long.
RECALL_MAX_STEM_WORDS = 35
RECALL_MAX_OPTION_WORDS = 4
# Acronym study order: an acronym that appears in this many questions or more is "met often" (tier 1),
# in at least one is tier 2, and in none is tier 3.
ACRONYM_OFTEN = 3


class TutorError(Exception):
    """A request that cannot be completed; message is safe to show to the learner."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _match_ok(pair: dict, given: str | None) -> bool:
    return given == pair["answer"] or given in pair.get("accept", [])


class Tutor:
    def __init__(self, conn: sqlite3.Connection, bundle: ContentBundle,
                 clock: Callable[[], date] = date.today, seed: int | None = None):
        self.conn = conn
        self.b = bundle
        self.clock = clock
        self._seed = seed
        self.domain_weights = {d["id"]: d["weight"] for d in bundle.objectives["domains"]}
        self.objective_ids = [o for o in bundle.objectives_by_id]
        self.topic_domain = {t: v["domain_id"] for t, v in bundle.topics_by_id.items()}
        # Concept tags a contrast drill can find questions for (see start_contrast). A PBQ mistake only
        # records a confusion pair when one of its tags is in here, so a recommended drill can always start.
        self.drill_tags = {q["concept"] for q in bundle.practice_questions if q["type"] in ("single", "multi")} | {
            o["concept"] for q in bundle.practice_questions if q["type"] in ("single", "multi")
            for o in q["options"] if o["correct"] and o.get("concept")}

    # ------------------------------------------------------------------ helpers
    def today(self) -> date:
        return self.clock()

    def rng(self) -> random.Random:
        return random.Random(self._seed if self._seed is not None else secrets.randbits(64))

    def _q(self, qid: str) -> dict:
        q = self.b.questions_by_id.get(qid)
        if q is None:
            raise TutorError(f"Question {qid} is not in the question bank.", 404)
        return q

    def settings(self) -> dict[str, Any]:
        return dbm.get_settings(self.conn)

    def configured(self) -> bool:
        s = self.settings()
        return "exam_date" in s and "start_date" in s

    def exam_date(self) -> date | None:
        s = self.settings()
        return date.fromisoformat(s["exam_date"]) if "exam_date" in s else None

    # ------------------------------------------------------------------ settings and plan
    def update_settings(self, exam_date: str, minutes_per_day: int, rest_weekday: int | None,
                        start_date: str | None = None) -> dict:
        try:
            ed = date.fromisoformat(exam_date)
        except (TypeError, ValueError) as exc:
            raise TutorError("Exam date must be a valid date (YYYY-MM-DD).") from exc
        current = self.settings()
        sd_raw = start_date or current.get("start_date") or self.today().isoformat()
        try:
            sd = date.fromisoformat(sd_raw)
        except ValueError as exc:
            raise TutorError("Start date must be a valid date (YYYY-MM-DD).") from exc
        if ed <= sd:
            raise TutorError("The exam date must be after the start date.")
        if ed <= self.today():
            raise TutorError("The exam date must be in the future.")
        if (ed - sd).days > 365:
            raise TutorError("Please choose an exam date within a year of the start date.")
        try:
            minutes = int(minutes_per_day)
        except (TypeError, ValueError) as exc:
            raise TutorError("Minutes per day must be a number.") from exc
        if not 20 <= minutes <= 600:
            raise TutorError("Minutes per day must be between 20 and 600.")
        if rest_weekday is not None and rest_weekday not in range(7):
            raise TutorError("Rest day must be a weekday number from 0 (Monday) to 6 (Sunday), or none.")
        dbm.set_settings(self.conn, {"exam_date": ed.isoformat(), "start_date": sd.isoformat(),
                                     "minutes_per_day": minutes, "rest_weekday": rest_weekday})
        reason = "settings updated" if current else "initial plan"
        self.regenerate_plan(reason)
        return self.settings()

    def current_plan(self) -> dict | None:
        row = self.conn.execute("SELECT plan_json FROM plan_versions ORDER BY id DESC LIMIT 1").fetchone()
        return json.loads(row["plan_json"]) if row else None

    def _lesson_specs(self) -> list[planner.LessonSpec]:
        return [planner.LessonSpec(l["id"], l["title"], l["objective_id"], l["objective_id"].split(".")[0],
                                   int(l["estimated_minutes"]), len(l["topics"])) for l in self.b.lessons]

    def completed_lessons(self) -> set[str]:
        return {r["lesson_id"] for r in self.conn.execute(
            "SELECT lesson_id FROM lesson_progress WHERE status='completed'")}

    def diagnostic_done(self) -> bool:
        return self.conn.execute(
            "SELECT 1 FROM sessions WHERE kind='diagnostic' AND status='completed' LIMIT 1").fetchone() is not None

    def diagnostic_accuracy(self) -> dict[str, float]:
        rows = self.conn.execute(
            "SELECT objective_id, AVG(score) AS acc FROM attempts WHERE session_kind='diagnostic' "
            "GROUP BY objective_id").fetchall()
        return {r["objective_id"]: r["acc"] for r in rows}

    def regenerate_plan(self, reason: str) -> dict:
        s = self.settings()
        if "exam_date" not in s:
            raise TutorError("Set your exam date first.")
        plan = planner.build_plan(
            self._lesson_specs(), self.completed_lessons(), date.fromisoformat(s["start_date"]),
            date.fromisoformat(s["exam_date"]), int(s["minutes_per_day"]), s.get("rest_weekday"), self.today(),
            self.diagnostic_accuracy(), self.diagnostic_done(), self.current_plan(), reason,
            self._domain_quizzes_done())
        self.conn.execute("INSERT INTO plan_versions(created_at, reason, plan_json) VALUES (?, ?, ?)",
                          (dbm.utcnow(), reason, json.dumps(plan)))
        self.conn.commit()
        return plan

    def _domain_quizzes_done(self) -> set[str]:
        rows = self.conn.execute("SELECT config_json FROM sessions WHERE kind='domain_quiz' AND status='completed'")
        return {str(json.loads(r["config_json"]).get("domain")) for r in rows}

    def ensure_plan_current(self) -> dict | None:
        """Rebalance automatically when lessons from earlier days are unfinished (once per day)."""
        plan = self.current_plan()
        if plan is None or not self.configured():
            return plan
        today = self.today()
        if plan.get("generated_at") == today.isoformat():
            return plan
        done = self.completed_lessons()
        behind = [lid for d in plan["days"] if date.fromisoformat(d["date"]) < today and not d.get("past")
                  for lid in d["lessons"] if lid not in done]
        known = {l.id for l in self._lesson_specs()}
        planned = {lid for d in plan["days"] for lid in d["lessons"]}
        new_content = known - planned - done
        if behind or new_content:
            parts = []
            if behind:
                parts.append(f"{len(behind)} unfinished lesson(s) carried forward")
            if new_content:
                parts.append(f"{len(new_content)} new lesson(s) added")
            return self.regenerate_plan("rebalanced: " + ", ".join(parts))
        return plan

    def _with_final_days(self, plan: dict) -> dict:
        """Lay the hand-written final-days plan over the generated one. Read-only: nothing is stored."""
        try:
            data = json.loads(FINAL_DAYS_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return plan
        if not isinstance(data, dict) or data.get("exam_date") != plan.get("exam_date"):
            return plan
        days = list(plan["days"])
        by_date = {d["date"]: i for i, d in enumerate(days)}
        for entry in data.get("days", []):
            try:
                acts = [{"kind": str(a["kind"]), "label": str(a["label"]), "minutes": int(a.get("minutes", 0)),
                         "ref": a.get("ref")} for a in entry["activities"]]
                base = days[by_date[entry["date"]]] if entry["date"] in by_date else {
                    "day": days[-1]["day"] + 1, "date": entry["date"], "type": "final", "lessons": [], "warnings": []}
                merged = {**base, "title": str(entry["title"]), "activities": acts, "lessons": [],
                          "objectives": list(entry.get("objectives", [])), "warnings": list(entry.get("warnings", [])),
                          "completion_criteria": list(entry.get("completion_criteria", [])),
                          "est_minutes": sum(a["minutes"] for a in acts)}
            except (KeyError, TypeError, ValueError):
                continue
            if entry["date"] in by_date:
                days[by_date[entry["date"]]] = merged
            else:
                by_date[entry["date"]] = len(days)
                days.append(merged)
        days.sort(key=lambda d: d["date"])
        return {**plan, "days": days, "total_days": max(plan.get("total_days", 0), len(days))}

    def plan_with_status(self) -> dict | None:
        plan = self.ensure_plan_current()
        if plan is None:
            return None
        plan = self._with_final_days(plan)
        today = self.today()
        done_lessons = self.completed_lessons()
        # A session belongs to the study day of its last answer (same clock as everything else).
        sessions = self.conn.execute(
            "SELECT s.kind, s.completed_at, s.config_json, (SELECT MAX(a.answered_on) FROM attempts a "
            "WHERE a.session_id = s.id) AS answered_day FROM sessions s WHERE s.status='completed'").fetchall()
        by_day_kind: dict[tuple[str, str], int] = defaultdict(int)
        domain_quiz_done: set[str] = set()
        mocks_done = 0
        unseen_mock_days: set[str] = set()
        for s in sessions:
            day = s["answered_day"] or _local_day(s["completed_at"])
            by_day_kind[(day, s["kind"])] += 1
            if s["kind"] == "mock" and json.loads(s["config_json"] or "{}").get("unseen_only"):
                unseen_mock_days.add(day)
            if s["kind"] == "domain_quiz":
                domain_quiz_done.add(str(json.loads(s["config_json"]).get("domain")))
            if s["kind"] == "mock":
                mocks_done += 1
        due_now = len(self.due_topics(today))
        # Record "nothing due today" so the day keeps its completed review/contrast once it is in the past.
        if due_now == 0:
            self._mark_auto("review")
        if not any(p["pending"] for p in self.confusion_pairs()):
            self._mark_auto("contrast")
        manual = {(r["day"], r["activity"]) for r in self.conn.execute(
            "SELECT day, activity FROM study_log WHERE activity LIKE 'manual:%' OR activity LIKE 'auto:%'")}
        lessons_by_day: list[tuple[str, list[str]]] = [(d["date"], d["lessons"]) for d in plan["days"]]
        mock_counter = 0
        out_days = []
        for d in plan["days"]:
            dd = d["date"]
            acts = []
            for a in d["activities"]:
                k = a["kind"]
                if k == "lesson":
                    ok = a["ref"] in done_lessons
                elif k == "diagnostic":
                    ok = self.diagnostic_done()
                elif k == "review":
                    ok = by_day_kind[(dd, "review")] > 0 or (dd, "auto:review") in manual
                elif k == "contrast":
                    ok = by_day_kind[(dd, "contrast")] > 0 or (dd, "auto:contrast") in manual
                elif k == "catch_up":
                    ok = all(lid in done_lessons for day_date, ids in lessons_by_day if day_date <= dd for lid in ids)
                elif k == "domain_quiz":
                    ok = str(a["ref"]) in domain_quiz_done
                elif k == "mock":
                    mock_counter += 1
                    ok = mocks_done >= mock_counter
                elif k == "unseen_mock":
                    ok = dd in unseen_mock_days
                elif k in MANUAL_ACTIVITIES:
                    ok = (dd, f"manual:{k}") in manual
                else:
                    ok = by_day_kind[(dd, k)] > 0
                acts.append({**a, "done": bool(ok)})
            dates_done = sum(1 for a in acts if a["done"])
            if date.fromisoformat(dd) > today:
                status = "upcoming"
            elif dates_done == len(acts):
                status = "complete"
            elif dates_done:
                status = "partial"
            else:
                status = "missed" if date.fromisoformat(dd) < today else "not_started"
            out_days.append({**d, "activities": acts, "status": status, "is_today": dd == today.isoformat()})
        return {**plan, "days": out_days}

    def today_day(self) -> dict | None:
        plan = self.plan_with_status()
        if not plan:
            return None
        t = self.today().isoformat()
        return next((d for d in plan["days"] if d["date"] == t), None)

    def _mark_auto(self, activity: str) -> None:
        day = self.today().isoformat()
        exists = self.conn.execute("SELECT 1 FROM study_log WHERE day=? AND activity=?",
                                   (day, f"auto:{activity}")).fetchone()
        if not exists:
            self.conn.execute("INSERT INTO study_log(day, activity, ref, seconds, created_at) VALUES (?, ?, NULL, 0, ?)",
                              (day, f"auto:{activity}", dbm.utcnow()))
            self.conn.commit()

    def mark_manual(self, activity: str) -> None:
        if not isinstance(activity, str) or activity not in MANUAL_ACTIVITIES or activity == "mock_review":
            raise TutorError("Only reading-based activities can be marked done by hand.")
        self.conn.execute("INSERT INTO study_log(day, activity, ref, seconds, created_at) VALUES (?, ?, NULL, 0, ?)",
                          (self.today().isoformat(), f"manual:{activity}", dbm.utcnow()))
        self.conn.commit()

    # ------------------------------------------------------------------ mastery
    def topic_levels(self) -> dict[str, int]:
        levels = {t: 0 for t in self.b.topics_by_id}
        for r in self.conn.execute("SELECT topic_id, level FROM topic_state"):
            if r["topic_id"] in levels:
                levels[r["topic_id"]] = r["level"]
        # Staleness is applied at read time as well as at answer time.
        last = {r["topic_id"]: r["d"] for r in self.conn.execute(
            "SELECT t.topic_id, MAX(a.answered_on) AS d FROM attempt_topics t JOIN attempts a ON a.id=t.attempt_id "
            "GROUP BY t.topic_id")}
        today = self.today()
        for t, lvl in levels.items():
            if lvl >= mm.PROFICIENT and t in last and (today - date.fromisoformat(last[t])).days > mm.STALE_DAYS:
                levels[t] = mm.PRACTISING
        return levels

    def _topic_evidence(self, topic_id: str) -> list[mm.AttemptEvidence]:
        rows = self.conn.execute(
            "SELECT a.answered_on, a.score, a.correct, a.difficulty, a.confidence, a.timed FROM attempts a "
            "JOIN attempt_topics t ON t.attempt_id=a.id WHERE t.topic_id=? ORDER BY a.id", (topic_id,)).fetchall()
        return [mm.AttemptEvidence(date.fromisoformat(r["answered_on"]), r["score"], bool(r["correct"]),
                                   r["difficulty"], r["confidence"], bool(r["timed"])) for r in rows]

    def _topic_row(self, topic_id: str) -> sqlite3.Row | None:
        return self.conn.execute("SELECT * FROM topic_state WHERE topic_id=?", (topic_id,)).fetchone()

    def _ensure_topic(self, topic_id: str) -> sqlite3.Row:
        self.conn.execute("INSERT OR IGNORE INTO topic_state(topic_id, updated_at) VALUES (?, ?)",
                          (topic_id, dbm.utcnow()))
        return self._topic_row(topic_id)

    def mark_lesson_seen(self, topics: list[str]) -> None:
        for t in topics:
            row = self._ensure_topic(t)
            if not row["lesson_seen"]:
                lvl = max(row["level"], mm.INTRODUCED)
                self.conn.execute("UPDATE topic_state SET lesson_seen=1, level=?, updated_at=? WHERE topic_id=?",
                                  (lvl, dbm.utcnow(), t))
        self.conn.commit()

    def _update_topic_after_answer(self, topic_id: str, correct: bool, confidence: int | None, score: float,
                                   day: date, schedule_review: bool = True) -> dict:
        """Recompute the topic's mastery from all its answers and, unless told not to, move its review
        schedule on. The diagnostic passes schedule_review=False: its answers are evidence about what the
        learner already knows, but a topic should not come up for review before it has been taught."""
        row = self._ensure_topic(topic_id)
        old_level = row["level"]
        result = mm.compute_level(self._topic_evidence(topic_id), bool(row["lesson_seen"]), day)
        new_level = mm.apply_lapse(result.level, old_level, correct)
        state = srs.SrsState(
            interval=row["srs_interval"], ease=row["srs_ease"], reps=row["srs_reps"],
            due=date.fromisoformat(row["srs_due"]) if row["srs_due"] else None,
            last_update=date.fromisoformat(row["srs_last_update"]) if row["srs_last_update"] else None,
            lapses=row["lapses"])
        if schedule_review:
            new_state = srs.update(state, srs.quality(correct, confidence, score), day, self.exam_date())
        else:
            new_state = state
        self.conn.execute(
            "UPDATE topic_state SET level=?, srs_interval=?, srs_ease=?, srs_reps=?, srs_due=?, srs_last_update=?, "
            "lapses=?, updated_at=? WHERE topic_id=?",
            (new_level, new_state.interval, new_state.ease, new_state.reps,
             new_state.due.isoformat() if new_state.due else None,
             new_state.last_update.isoformat() if new_state.last_update else None, new_state.lapses, dbm.utcnow(),
             topic_id))
        return {"topic_id": topic_id, "topic_name": self.b.topics_by_id[topic_id]["name"],
                "old_level": old_level, "new_level": new_level, "old_label": mm.LEVELS[old_level],
                "new_label": mm.LEVELS[new_level], "next_review": new_state.due.isoformat() if new_state.due else None}

    def due_topics(self, on: date | None = None) -> list[dict]:
        on = on or self.today()
        rows = self.conn.execute(
            "SELECT topic_id, srs_due, level FROM topic_state WHERE srs_due IS NOT NULL AND srs_due <= ? "
            "ORDER BY srs_due, level", (on.isoformat(),)).fetchall()
        return [{"topic_id": r["topic_id"], "due": r["srs_due"], "level": r["level"],
                 "overdue_days": (on - date.fromisoformat(r["srs_due"])).days} for r in rows
                if r["topic_id"] in self.b.topics_by_id]

    def upcoming_reviews(self, days: int = 7) -> list[dict]:
        today = self.today()
        out = []
        for i in range(days):
            d = today + timedelta(days=i)
            n = self.conn.execute("SELECT COUNT(*) AS c FROM topic_state WHERE srs_due = ?",
                                  (d.isoformat(),)).fetchone()["c"]
            if i == 0:
                n = len(self.due_topics(today))
            out.append({"date": d.isoformat(), "count": n})
        return out

    def objective_levels(self, levels: dict[str, int] | None = None) -> dict[str, int]:
        levels = levels or self.topic_levels()
        out = {}
        for oid, o in self.b.objectives_by_id.items():
            out[oid] = mm.objective_level([levels[t["id"]] for t in o["topics"]])
        return out

    # ------------------------------------------------------------------ question history
    def question_history(self) -> dict[str, selector.QuestionHistory]:
        rows = self.conn.execute(
            "SELECT question_id, COUNT(*) AS n, MAX(id) AS last_id FROM attempts GROUP BY question_id").fetchall()
        out = {}
        for r in rows:
            last = self.conn.execute("SELECT answered_on, correct FROM attempts WHERE id=?",
                                     (r["last_id"],)).fetchone()
            out[r["question_id"]] = selector.QuestionHistory(r["n"], date.fromisoformat(last["answered_on"]),
                                                             bool(last["correct"]))
        return out

    def _answered_ids(self) -> set[str]:
        return {r["question_id"] for r in self.conn.execute("SELECT DISTINCT question_id FROM attempts")}

    def concept_history(self) -> dict[str, int]:
        """Times each concept has been answered, across every question that tests it."""
        out: dict[str, int] = {}
        for qid, h in self.question_history().items():
            q = self.b.questions_by_id.get(qid)
            if q:
                out[q["concept"]] = out.get(q["concept"], 0) + h.times
        return out

    # ------------------------------------------------------------------ sessions
    def _active_session(self) -> sqlite3.Row | None:
        return self.conn.execute("SELECT * FROM sessions WHERE status='active' ORDER BY id DESC LIMIT 1").fetchone()

    def _make_item(self, qid: str, rng: random.Random, follow_up_of: str | None = None) -> dict:
        q = self._q(qid)
        item: dict[str, Any] = {"qid": qid, "answered": False, "attempt_id": None, "flagged": False,
                                "follow_up_of": follow_up_of, "response": None}
        if q["type"] in ("single", "multi"):
            keys = [o["key"] for o in q["options"]]
            rng.shuffle(keys)
            item["order"] = keys
        elif q["type"] == "pbq_order":
            tokens = [secrets.token_hex(4) for _ in q["steps"]]
            item["step_tokens"] = tokens  # tokens[i] identifies original step i
            shown = list(range(len(q["steps"])))
            while len(shown) > 1 and shown == sorted(shown):
                rng.shuffle(shown)
            item["step_order"] = shown
        elif q["type"] == "pbq_match":
            # Opaque tokens and a shuffled category list, so neither the bank position of an item nor
            # the order of categories can hint at the answer.
            item["pair_tokens"] = [secrets.token_hex(4) for _ in q["pairs"]]
            shown = list(range(len(q["pairs"])))
            rng.shuffle(shown)
            item["pair_order"] = shown
            cats = list(q["categories"])
            rng.shuffle(cats)
            item["category_order"] = cats
        elif q["type"] == "pbq_log":
            item["field_tokens"] = [secrets.token_hex(4) for _ in q["fields"]]
            orders = []
            for f in q["fields"]:
                opts = list(f["options"])
                rng.shuffle(opts)
                orders.append(opts)
            item["field_option_order"] = orders
        return item

    def create_session(self, kind: str, qids: list[str], title: str | None = None, lesson_id: str | None = None,
                       config: dict | None = None, time_limit_sec: int | None = None) -> int:
        if not qids:
            raise TutorError("No suitable questions are available for this session yet.", 409)
        active = self._active_session()
        if active is not None and self._expired(active):
            self.finish_session(active["id"], reason="time expired")
            active = self._active_session()
        if active is not None:
            # Starting something new abandons nothing silently: unfinished learning sessions are closed with
            # their answered questions kept; unfinished timed or diagnostic sessions block new sessions.
            if active["kind"] in DEFERRED_KINDS:
                raise TutorError(f"You have an unfinished {SESSION_LABELS[active['kind']].lower()}. "
                                 "Finish or abandon it first.", 409)
            self._close_session(active["id"], status="abandoned")
        rng = self.rng()
        items = [self._make_item(q, rng) for q in qids]
        now = datetime.now(timezone.utc)
        deadline = (now + timedelta(seconds=time_limit_sec)).strftime("%Y-%m-%dT%H:%M:%SZ") if time_limit_sec else None
        cur = self.conn.execute(
            "INSERT INTO sessions(kind, status, created_at, lesson_id, title, config_json, items_json, position, "
            "time_limit_sec, deadline_at) VALUES (?, 'active', ?, ?, ?, ?, ?, 0, ?, ?)",
            (kind, dbm.utcnow(), lesson_id, title or SESSION_LABELS.get(kind, kind), json.dumps(config or {}),
             json.dumps(items), time_limit_sec, deadline))
        self.conn.commit()
        return int(cur.lastrowid)

    def _session(self, sid: int) -> sqlite3.Row:
        row = self.conn.execute("SELECT * FROM sessions WHERE id=?", (sid,)).fetchone()
        if row is None:
            raise TutorError("Session not found.", 404)
        return row

    def _save_items(self, sid: int, items: list[dict], position: int | None = None) -> None:
        if position is None:
            self.conn.execute("UPDATE sessions SET items_json=? WHERE id=?", (json.dumps(items), sid))
        else:
            self.conn.execute("UPDATE sessions SET items_json=?, position=? WHERE id=?",
                              (json.dumps(items), position, sid))
        self.conn.commit()

    def _expired(self, s: sqlite3.Row) -> bool:
        if not s["deadline_at"]:
            return False
        deadline = datetime.strptime(s["deadline_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        return datetime.now(timezone.utc) >= deadline

    def public_question(self, q: dict, item: dict) -> dict:
        """Question as shown to the learner: no correctness flags, rationales or explanations.

        The objective, topic names and difficulty are left out too. A topic name such as "Password
        attacks" narrows the options in a way the real exam never does; they arrive with the feedback.
        """
        out: dict[str, Any] = {"id": q["id"], "type": q["type"], "stem_html": render(q["stem"])}
        if q["type"] in ("single", "multi"):
            by_key = {o["key"]: o for o in q["options"]}
            out["options"] = [{"key": k, "html": render(by_key[k]["text"])} for k in item["order"]]
            out["select"] = q.get("select", 1)
        elif q["type"] == "pbq_match":
            out["categories"] = item["category_order"]
            out["pairs"] = [{"token": item["pair_tokens"][i], "html": render(q["pairs"][i]["item"])}
                            for i in item["pair_order"]]
            if q.get("exhibit"):
                out["exhibit_html"] = render(q["exhibit"])
            if q.get("diagram"):
                d = q["diagram"]
                out["diagram"] = {"zones": [{"name": z["name"], "row": z["row"], "col": z["col"],
                                             "drop": z.get("drop", True)} for z in d["zones"]],
                                  "links": d.get("links", [])}
        elif q["type"] == "pbq_order":
            out["steps"] = [{"token": item["step_tokens"][i], "html": render(q["steps"][i]["text"])}
                            for i in item["step_order"]]
            if q.get("exhibit"):
                out["exhibit_html"] = render(q["exhibit"])
        elif q["type"] == "pbq_firewall":
            out["networks"] = sorted(({"name": n["name"], "cidr": n["cidr"]} for n in q["networks"]),
                                     key=lambda n: n["name"])
            out["choices"] = pbq.firewall_choices(q)
            out["rule_count"] = q["rule_count"]
        elif q["type"] == "pbq_log":
            # Log lines are sent as plain text; the client escapes them and never renders them as markup.
            out["log_source"] = q.get("log_source", "")
            out["log_lines"] = list(q["log"])
            out["fields"] = [{"token": item["field_tokens"][i], "prompt": f["prompt"],
                              "options": item["field_option_order"][i]} for i, f in enumerate(q["fields"])]
        if q.get("exhibit") and q["type"] not in ("pbq_match", "pbq_order"):
            out["exhibit_html"] = render(q["exhibit"])
        return out

    def session_state(self, sid: int) -> dict:
        s = self._session(sid)
        if s["status"] == "active" and self._expired(s):
            self.finish_session(sid, reason="time expired")
            s = self._session(sid)
        items = json.loads(s["items_json"])
        kind = s["kind"]
        base = {
            "id": s["id"], "kind": kind, "label": SESSION_LABELS.get(kind, kind), "title": s["title"],
            "status": s["status"], "lesson_id": s["lesson_id"], "feedback": "deferred" if kind in DEFERRED_KINDS
            else "immediate", "total": len(items), "answered": sum(1 for i in items if i["answered"]),
            "position": s["position"],
            # Contrast config names which concept is "correct", so it is never sent to the client.
            "config": {} if kind == "contrast" else json.loads(s["config_json"]),
            "deadline_at": s["deadline_at"], "time_limit_sec": s["time_limit_sec"],
            "server_now": dbm.utcnow(),
        }
        if s["status"] != "active":
            base["result"] = json.loads(s["result_json"]) if s["result_json"] else None
            return base
        pos = min(s["position"], len(items) - 1)
        item = items[pos]
        q = self._q(item["qid"])
        base["current"] = {"index": pos, "question": self.public_question(q, item), "flagged": item["flagged"],
                           "is_follow_up": bool(item.get("follow_up_of")),
                           "saved_response": item["response"] if kind in DEFERRED_KINDS else None,
                           "answered": bool(item["answered"]) if kind in IMMEDIATE_KINDS else False}
        if kind in IMMEDIATE_KINDS and item["answered"]:
            # Restores the feedback after a reload so the learner can continue to the next question.
            fb, _ = self._item_feedback(item)
            fb.update({"mastery": [], "follow_up_added": pos + 1 < len(items) and
                       items[pos + 1].get("follow_up_of") == item["qid"], "is_last": pos + 1 >= len(items)})
            base["current"]["feedback"] = fb
        if kind in DEFERRED_KINDS:
            base["navigator"] = [{"index": i, "answered": it["response"] is not None, "flagged": it["flagged"]}
                                 for i, it in enumerate(items)]
        if kind == "contrast":
            any_answered = any(i["answered"] for i in items)
            base["contrast"] = self._contrast_panel(json.loads(s["config_json"]), reveal=any_answered)
        return base

    # ------------------------------------------------------------------ answering
    def evaluate(self, q: dict, item: dict, response: dict) -> tuple[bool, float, dict]:
        """Return (correct, score 0..1, detail). Raises TutorError for malformed responses."""
        if not isinstance(response, dict):
            raise TutorError("Malformed answer.")
        t = q["type"]
        if t == "single":
            choice = response.get("choice")
            keys = {o["key"] for o in q["options"]}
            if not isinstance(choice, str) or choice not in keys:
                raise TutorError("Choose one of the options.")
            correct_key = next(o["key"] for o in q["options"] if o["correct"])
            ok = choice == correct_key
            return ok, 1.0 if ok else 0.0, {"chosen": [choice], "correct": [correct_key]}
        if t == "multi":
            choices = response.get("choices")
            keys = {o["key"] for o in q["options"]}
            if (not isinstance(choices, list) or not choices or not all(isinstance(c, str) for c in choices)
                    or not set(choices) <= keys or len(set(choices)) != len(choices)):
                raise TutorError("Choose the required number of options.")
            if len(choices) != q["select"]:
                raise TutorError(f"Select exactly {q['select']} options.")
            right = {o["key"] for o in q["options"] if o["correct"]}
            hits = len(set(choices) & right)
            ok = set(choices) == right
            return ok, hits / len(right), {"chosen": sorted(choices), "correct": sorted(right)}
        if t == "pbq_match":
            answers = response.get("answers")
            if not isinstance(answers, dict):
                raise TutorError("Match every item.")
            tokens = item["pair_tokens"]
            per = []
            for i, p in enumerate(q["pairs"]):
                given = answers.get(tokens[i])
                if not isinstance(given, str) or given not in q["categories"]:
                    raise TutorError("Match every item to a category before submitting.")
                per.append({"index": i, "given": given, "answer": p["answer"], "ok": _match_ok(p, given)})
            score = sum(1 for p in per if p["ok"]) / len(per)
            return score == 1.0, score, {"pairs": per}
        if t == "pbq_order":
            order = response.get("order")
            tokens = item["step_tokens"]
            if (not isinstance(order, list) or not all(isinstance(x, str) for x in order)
                    or sorted(order) != sorted(tokens)):
                raise TutorError("Place every step in order before submitting.")
            positions = [tokens.index(tok) for tok in order]
            ok_pos = sum(1 for i, p in enumerate(positions) if p == i)
            score = ok_pos / len(positions)
            return positions == sorted(positions), score, {"given_order": positions}
        if t == "pbq_firewall":
            rules = pbq.normalise_rules(q, response.get("rules"))
            if rules is None:
                raise TutorError("Complete each rule row you use (every column) and leave unused rows blank.")
            if not rules:
                # Every item needs at least one Allow, so no rules can never be right; refuse it rather than
                # give the deny-everything default half marks for an untouched table.
                raise TutorError("Enter at least one rule.")
            results = pbq.firewall_results(q, rules)
            score = pbq.firewall_score(q, rules)
            return all(r["ok"] for r in results), score, {"rules": rules, "tests": results}
        if t == "pbq_log":
            lines, answers = response.get("lines"), response.get("fields")
            n = len(q["log"])
            if (not isinstance(lines, list) or not all(isinstance(x, int) and not isinstance(x, bool) for x in lines)
                    or any(not 0 <= x < n for x in lines) or len(set(lines)) != len(lines)):
                raise TutorError("Flag the log lines by clicking them.")
            if not isinstance(answers, dict):
                raise TutorError("Answer every question below the log.")
            per = []
            for i, f in enumerate(q["fields"]):
                given = answers.get(item["field_tokens"][i])
                if not isinstance(given, str) or given not in f["options"]:
                    raise TutorError("Answer every question below the log before submitting.")
                per.append({"index": i, "given": given, "answer": f["answer"], "ok": given == f["answer"]})
            flag, optional = set(q["flag_lines"]), set(q.get("optional_lines", []))
            line_score = pbq.log_line_score(flag, optional, set(lines))
            score = (line_score + sum(1 for p in per if p["ok"])) / (1 + len(per))
            ok = set(lines) - optional == flag and all(p["ok"] for p in per)
            return ok, score, {"lines": sorted(lines), "line_score": round(line_score, 3), "fields": per}
        raise TutorError("Unsupported question type.")

    def submit_answer(self, sid: int, qid: str, response: dict | None, confidence: int | None = None,
                      time_taken_sec: int | None = None, dont_know: bool = False) -> dict:
        s = self._session(sid)
        if s["status"] != "active":
            raise TutorError("This session has already finished.", 409)
        if self._expired(s):
            self.finish_session(sid, reason="time expired")
            raise TutorError("Time is up. The mock exam has been submitted.", 409)
        items = json.loads(s["items_json"])
        pos = min(s["position"], len(items) - 1)
        item = items[pos]
        if item["qid"] != qid:
            raise TutorError("That question is not the current question in this session.", 409)
        if confidence is not None and confidence not in (1, 2, 3):
            raise TutorError("Confidence must be 1 (guess), 2 (unsure) or 3 (sure).")
        q = self._q(qid)
        if dont_know and s["kind"] == "mock":
            raise TutorError("In a mock exam, answer or skip the question instead.")
        kind = s["kind"]
        if kind in DEFERRED_KINDS:
            if dont_know:
                item["response"] = {"dont_know": True}
            else:
                self.evaluate(q, item, response)  # validate shape only; result is not revealed
                item["response"] = {"value": response, "confidence": confidence,
                                    "time_taken_sec": _clamp_time(time_taken_sec)}
            item["answered"] = True
            new_pos = pos + 1 if pos + 1 < len(items) else pos
            self._save_items(sid, items, new_pos)
            return {"saved": True, "position": new_pos, "answered": sum(1 for i in items if i["answered"]),
                    "total": len(items)}
        if item["answered"]:
            raise TutorError("This question has already been answered.", 409)
        if dont_know:
            correct, score, detail = False, 0.0, {"dont_know": True}
            if q["type"] in ("single", "multi"):
                detail["correct"] = sorted(o["key"] for o in q["options"] if o["correct"])
                detail["chosen"] = []
        else:
            correct, score, detail = self.evaluate(q, item, response)
        attempt_id, mastery_changes = self._record_attempt(s, q, response or {}, correct, score, confidence,
                                                           time_taken_sec, dont_know, timed=False, detail=detail)
        item["answered"] = True
        item["attempt_id"] = attempt_id
        follow = None
        if not correct and not item.get("follow_up_of"):
            exclude = {i["qid"] for i in items}
            follow = selector.follow_up(q, self.b.practice_questions, self.question_history(), exclude, self.rng())
            if follow:
                items.insert(pos + 1, self._make_item(follow, self.rng(), follow_up_of=qid))
        self._save_items(sid, items)
        feedback = self.feedback(q, item, detail, correct, score)
        feedback.update({"mastery": mastery_changes, "follow_up_added": bool(follow), "attempt_id": attempt_id,
                         "is_last": pos + 1 >= len(items)})
        return feedback

    def advance(self, sid: int) -> dict:
        s = self._session(sid)
        items = json.loads(s["items_json"])
        pos = s["position"]
        if s["kind"] in IMMEDIATE_KINDS and not items[min(pos, len(items) - 1)]["answered"]:
            raise TutorError("Answer the current question first.", 409)
        if pos + 1 >= len(items):
            return self.finish_session(sid)
        self.conn.execute("UPDATE sessions SET position=? WHERE id=?", (pos + 1, sid))
        self.conn.commit()
        return self.session_state(sid)

    def goto(self, sid: int, index: int) -> dict:
        s = self._session(sid)
        if s["kind"] not in DEFERRED_KINDS:
            raise TutorError("Free navigation is only available in the diagnostic and mock exams.")
        items = json.loads(s["items_json"])
        if not 0 <= index < len(items):
            raise TutorError("No such question.")
        self.conn.execute("UPDATE sessions SET position=? WHERE id=?", (index, sid))
        self.conn.commit()
        return self.session_state(sid)

    def toggle_flag(self, sid: int, index: int) -> dict:
        s = self._session(sid)
        items = json.loads(s["items_json"])
        if not 0 <= index < len(items):
            raise TutorError("No such question.")
        items[index]["flagged"] = not items[index]["flagged"]
        self._save_items(sid, items)
        return {"flagged": items[index]["flagged"]}

    def _record_attempt(self, s: sqlite3.Row, q: dict, response: dict, correct: bool, score: float,
                        confidence: int | None, time_taken_sec: int | None, dont_know: bool, timed: bool,
                        detail: dict) -> tuple[int, list[dict]]:
        today = self.today()
        chosen_concept, correct_concept, misconception = None, None, None
        if q["type"] in ("single", "multi") and not dont_know:
            by_key = {o["key"]: o for o in q["options"]}
            wrong = [by_key[k] for k in detail.get("chosen", []) if not by_key[k]["correct"]]
            right = [o for o in q["options"] if o["correct"]]
            if wrong:
                chosen_concept = wrong[0].get("concept")
                misconception = wrong[0].get("misconception")
                missed = [o for o in right if o["key"] not in detail.get("chosen", [])] or right
                correct_concept = missed[0].get("concept") or q["concept"]
        elif q["type"] == "pbq_match" and not dont_know:
            bad = [p for p in detail.get("pairs", []) if not p["ok"]]
            if bad:
                tags = q.get("concepts", {})
                chosen_concept = tags.get(bad[0]["given"], _slug(bad[0]["given"]))
                correct_concept = tags.get(bad[0]["answer"], _slug(bad[0]["answer"]))
                misconception = f"Matched an item to '{bad[0]['given']}' instead of '{bad[0]['answer']}'."
        elif q["type"] == "pbq_log" and not dont_know:
            bad = [p for p in detail.get("fields", []) if not p["ok"]]
            if bad:
                f = q["fields"][bad[0]["index"]]
                tags = f.get("concepts", {})
                chosen_concept = tags.get(bad[0]["given"], _slug(bad[0]["given"]))
                correct_concept = tags.get(bad[0]["answer"], _slug(bad[0]["answer"]))
                misconception = f["misconceptions"].get(bad[0]["given"])
        if not {chosen_concept, correct_concept} & self.drill_tags:
            # A pair no contrast drill could serve questions for would be recommended but never start.
            chosen_concept = correct_concept = None
        cur = self.conn.execute(
            "INSERT INTO attempts(session_id, session_kind, question_id, objective_id, topics_json, answered_at, "
            "answered_on, response_json, correct, score, confidence, time_taken_sec, difficulty, qtype, style, timed, "
            "chosen_concept, correct_concept, misconception, dont_know) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, "
            "?, ?, ?, ?, ?, ?)",
            (s["id"], s["kind"], q["id"], q["objective_id"], json.dumps(q["topics"]), dbm.utcnow(), today.isoformat(),
             json.dumps(response), int(correct), score, confidence, _clamp_time(time_taken_sec), q["difficulty"],
             q["type"], q["style"], int(timed), chosen_concept, correct_concept, misconception, int(dont_know)))
        attempt_id = int(cur.lastrowid)
        for t in q["topics"]:
            self.conn.execute("INSERT INTO attempt_topics(attempt_id, topic_id) VALUES (?, ?)", (attempt_id, t))
        if chosen_concept and correct_concept and chosen_concept != correct_concept:
            self.conn.execute(
                "INSERT INTO confusions(chosen_concept, correct_concept, count, last_at) VALUES (?, ?, 1, ?) "
                "ON CONFLICT(chosen_concept, correct_concept) DO UPDATE SET count=count+1, last_at=excluded.last_at",
                (chosen_concept, correct_concept, dbm.utcnow()))
        schedule = s["kind"] != "diagnostic"
        changes = [self._update_topic_after_answer(t, correct, confidence, score, today, schedule)
                   for t in q["topics"]]
        secs = _clamp_time(time_taken_sec)
        if secs:
            self.conn.execute("INSERT INTO study_log(day, activity, ref, seconds, created_at) VALUES (?, 'question', ?, ?, ?)",
                              (today.isoformat(), q["id"], secs, dbm.utcnow()))
        # No commit here: the caller commits the attempt together with the session item update.
        return attempt_id, changes

    def feedback(self, q: dict, item: dict, detail: dict, correct: bool, score: float) -> dict:
        """Full remediation feedback, only ever produced after an answer (or explicit reveal)."""
        fb: dict[str, Any] = {
            "question_id": q["id"], "correct": correct, "score": round(score, 3), "type": q["type"],
            "explanation_html": render(q["explanation"]), "teaching_point": q["teaching_point"],
            "reinforcement_html": render(q["reinforcement_example"]), "dont_know": bool(detail.get("dont_know")),
            "refs": q.get("refs", []), "objective_id": q["objective_id"],
            "objective_title": self.b.objectives_by_id[q["objective_id"]]["title"],
            "topic_names": [self.b.topics_by_id[t]["name"] for t in q["topics"]], "difficulty": q["difficulty"],
        }
        if q["type"] in ("single", "multi"):
            chosen = set(detail.get("chosen", []))
            order = item.get("order") or [o["key"] for o in q["options"]]
            by_key = {o["key"]: o for o in q["options"]}
            fb["options"] = [{
                "key": k, "html": render(by_key[k]["text"]), "correct": by_key[k]["correct"], "chosen": k in chosen,
                "rationale_html": render(by_key[k]["rationale"]),
                "misconception": by_key[k].get("misconception") if not by_key[k]["correct"] else None,
            } for k in order]
            wrong_chosen = [by_key[k] for k in chosen if not by_key[k]["correct"]]
            fb["misconception"] = wrong_chosen[0].get("misconception") if wrong_chosen else None
        elif q["type"] == "pbq_match":
            given = {p["index"]: p["given"] for p in detail.get("pairs", [])}
            fb["pairs"] = [{"html": render(q["pairs"][i]["item"]), "answer": q["pairs"][i]["answer"],
                            "also_accepted": q["pairs"][i].get("accept", []),
                            "given": given.get(i), "ok": _match_ok(q["pairs"][i], given.get(i)),
                            "rationale_html": render(q["pairs"][i]["rationale"])} for i in item["pair_order"]]
        elif q["type"] == "pbq_order":
            given = detail.get("given_order", [])
            fb["steps"] = [{"position": i + 1, "html": render(st["text"]), "rationale_html": render(st["rationale"]),
                            "you_placed": (given.index(i) + 1) if i in given else None}
                           for i, st in enumerate(q["steps"])]
        elif q["type"] == "pbq_firewall":
            got = {r["index"]: r for r in detail.get("tests", [])}
            fb["tests"] = [{"description": t["description"], "source": t["source"], "destination": t["destination"],
                            "protocol": t["protocol"], "port": t.get("port"), "expect": t["expect"],
                            "got": got[i]["got"] if i in got else None, "rule": got[i]["rule"] if i in got else None,
                            "ok": got[i]["ok"] if i in got else False, "rationale_html": render(t["rationale"])}
                           for i, t in enumerate(q["tests"])]
            fb["model_rules"] = q["model_rules"]
            fb["your_rules"] = detail.get("rules")
        elif q["type"] == "pbq_log":
            chosen = set(detail.get("lines", []))
            flag, optional = set(q["flag_lines"]), set(q.get("optional_lines", []))
            fb["log_lines"] = [{"text": line, "attack": i in flag, "optional": i in optional, "flagged": i in chosen}
                               for i, line in enumerate(q["log"])]
            given = {p["index"]: p["given"] for p in detail.get("fields", [])}
            fb["fields"] = [{"prompt": f["prompt"], "answer": f["answer"], "given": given.get(i),
                             "ok": given.get(i) == f["answer"], "rationale_html": render(f["rationale"]),
                             "misconception": f["misconceptions"].get(given.get(i)) if given.get(i) != f["answer"]
                             else None} for i, f in enumerate(q["fields"])]
            wrong = [f for f in fb["fields"] if f["misconception"]]
            fb["misconception"] = wrong[0]["misconception"] if wrong else None
        return fb

    def reveal(self, sid: int, qid: str) -> dict:
        """Explicit request to see the answer: recorded as not known, then full feedback is shown."""
        s = self._session(sid)
        if s["kind"] in DEFERRED_KINDS:
            raise TutorError("Answers are shown after the assessment is submitted.")
        return self.submit_answer(sid, qid, None, None, None, dont_know=True)

    def challenge_answer(self, sid: int, qid: str, reason: str) -> dict:
        """Record that the learner disputes an answer key, so it gets checked rather than learned.

        Only allowed once the answer has been shown, so a challenge can never be used to probe a mock.
        Stored in the events table, which needs no schema change and is already exported.
        """
        s = self._session(sid)
        item = next((i for i in json.loads(s["items_json"]) if i["qid"] == qid), None)
        if item is None:
            raise TutorError("That question is not part of this session.", 404)
        if s["status"] == "active" and (s["kind"] in DEFERRED_KINDS or not item.get("attempt_id")):
            raise TutorError("Answer the question and see the feedback first, then challenge it.", 409)
        reason = (reason or "").strip()
        if not 5 <= len(reason) <= 2000:
            raise TutorError("Say in a sentence or two why the answer looks wrong (up to 2,000 characters).")
        dbm.log_event(self.conn, "answer_challenge", {"question_id": qid, "session_id": sid, "reason": reason})
        return {"ok": True}

    def finish_session(self, sid: int, reason: str = "finished") -> dict:
        s = self._session(sid)
        if s["status"] != "active":
            return self.session_state(sid)
        items = json.loads(s["items_json"])
        kind = s["kind"]
        answered = sum(1 for i in items if i["answered"])
        if answered == 0:
            # Nothing was answered, so nothing is recorded and nothing counts as completed.
            return self._close_session(sid, status="abandoned", items=items, reason=reason)
        if kind in ("knowledge_check", "lesson_test") and answered < len(items):
            # Lesson checks only count when every question has been answered.
            return self._close_session(sid, status="abandoned", items=items, reason=reason)
        unanswered: list[dict] = []
        if kind in DEFERRED_KINDS:
            timed = kind in TIMED_KINDS
            for item in items:
                q = self._q(item["qid"])
                resp = item.get("response")
                if resp is None:
                    # Scored as wrong in the result, but not recorded as evidence about knowledge:
                    # an unseen or skipped question says nothing about mastery.
                    unanswered.append({"objective_id": q["objective_id"], "qtype": q["type"]})
                    item["unanswered"] = True
                    continue
                if resp.get("dont_know"):
                    correct, score, detail = False, 0.0, {"dont_know": True}
                    dk, value, conf, tt = True, {}, None, None
                else:
                    value = resp["value"]
                    correct, score, detail = self.evaluate(q, item, value)
                    dk, conf, tt = False, resp.get("confidence"), resp.get("time_taken_sec")
                aid, _ = self._record_attempt(s, q, value, correct, score, conf, tt, dk, timed, detail)
                item["attempt_id"] = aid
                item["answered"] = True
        return self._close_session(sid, status="completed", items=items, reason=reason, unanswered=unanswered)

    def _close_session(self, sid: int, status: str, items: list[dict] | None = None, reason: str = "",
                       unanswered: list[dict] | None = None) -> dict:
        s = self._session(sid)
        items = items if items is not None else json.loads(s["items_json"])
        attempt_ids = [i["attempt_id"] for i in items if i.get("attempt_id")]
        rows = []
        if attempt_ids:
            rows = self.conn.execute("SELECT * FROM attempts WHERE id IN (SELECT value FROM json_each(?)) ORDER BY id",
                                     (json.dumps(attempt_ids),)).fetchall()
        result = self._summarise(rows, s, reason, unanswered or [])
        self.conn.execute(
            "UPDATE sessions SET status=?, completed_at=?, items_json=?, score=?, total=?, result_json=? WHERE id=?",
            (status, dbm.utcnow(), json.dumps(items), result["score"], result["total"], json.dumps(result), sid))
        self.conn.commit()
        if status == "completed":
            self._after_session(s, result)
        return self.session_state(sid)

    def _summarise(self, rows: list[sqlite3.Row], s: sqlite3.Row, reason: str,
                   unanswered: list[dict] | None = None) -> dict:
        entries = [(r["objective_id"], r["qtype"], r["score"], r["correct"]) for r in rows]
        entries += [(u["objective_id"], u["qtype"], 0.0, 0) for u in (unanswered or [])]
        total = len(entries)
        score = sum(e[2] for e in entries)
        correct = sum(e[3] for e in entries)
        by_domain: dict[str, list[float]] = defaultdict(list)
        by_obj: dict[str, list[float]] = defaultdict(list)
        by_type: dict[str, list[float]] = defaultdict(list)
        for oid, qtype, sc, _ in entries:
            by_domain[oid.split(".")[0]].append(sc)
            by_obj[oid].append(sc)
            by_type[qtype].append(sc)
        started = datetime.strptime(s["created_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        elapsed = int((datetime.now(timezone.utc) - started).total_seconds())
        return {
            "score": round(score, 3), "total": total, "correct": correct, "unanswered": len(unanswered or []),
            "percent": round(100 * score / total, 1) if total else 0.0,
            "by_domain": {d: {"percent": round(100 * sum(v) / len(v), 1), "n": len(v)} for d, v in sorted(by_domain.items())},
            "by_objective": {o: {"percent": round(100 * sum(v) / len(v), 1), "n": len(v)}
                             for o, v in sorted(by_obj.items(), key=lambda x: tuple(map(int, x[0].split("."))))},
            "by_type": {t: {"percent": round(100 * sum(v) / len(v), 1), "n": len(v)} for t, v in by_type.items()},
            "elapsed_sec": elapsed, "time_limit_sec": s["time_limit_sec"], "ended": reason,
            "note": readiness.DISCLAIMER if s["kind"] in ("mock", "diagnostic") else None,
        }

    def _after_session(self, s: sqlite3.Row, result: dict) -> None:
        kind = s["kind"]
        if kind == "diagnostic" and self.configured():
            self.regenerate_plan("diagnostic results applied")
        if kind == "contrast":
            cfg = json.loads(s["config_json"])
            self.conn.execute("UPDATE confusions SET last_drill_at=? WHERE chosen_concept=? AND correct_concept=?",
                              (dbm.utcnow(), cfg.get("chosen"), cfg.get("correct")))
            self.conn.commit()
        if s["lesson_id"] and kind in ("knowledge_check", "lesson_test"):
            if kind == "knowledge_check":
                self.conn.execute("UPDATE lesson_progress SET check_session_id=? WHERE lesson_id=?",
                                  (s["id"], s["lesson_id"]))
            else:
                self.conn.execute("UPDATE lesson_progress SET test_session_id=? WHERE lesson_id=?",
                                  (s["id"], s["lesson_id"]))
            self.conn.commit()
            self._maybe_complete_lesson(s["lesson_id"])
        dbm.log_event(self.conn, "session_completed", {"session_id": s["id"], "kind": kind, "title": s["title"],
                                                       "percent": result["percent"], "total": result["total"]})

    def _item_feedback(self, item: dict) -> tuple[dict, sqlite3.Row | None]:
        """Rebuild the feedback for an answered (or unanswered, after finishing) item."""
        q = self._q(item["qid"])
        a = self.conn.execute("SELECT * FROM attempts WHERE id=?", (item["attempt_id"],)).fetchone() \
            if item.get("attempt_id") else None
        if a is None:
            return self.feedback(q, item, {"unanswered": True, "chosen": []}, False, 0.0), None
        if a["dont_know"]:
            detail: dict = {"dont_know": True, "chosen": []}
        else:
            _, _, detail = self.evaluate(q, item, json.loads(a["response_json"]))
        return self.feedback(q, item, detail, bool(a["correct"]), a["score"]), a

    def session_review(self, sid: int) -> dict:
        s = self._session(sid)
        if s["status"] == "active":
            raise TutorError("The review is available once the session is finished.", 409)
        items = json.loads(s["items_json"])
        out = []
        for i, item in enumerate(items):
            if not item.get("attempt_id") and not item.get("unanswered"):
                continue
            fb, a = self._item_feedback(item)
            fb["unanswered"] = a is None
            out.append({"index": i, "question": self.public_question(self._q(item["qid"]), item), "feedback": fb,
                        "flagged": item.get("flagged", False), "confidence": a["confidence"] if a else None})
        reviewed = self.conn.execute("SELECT 1 FROM study_log WHERE activity='manual:mock_review' AND ref=?",
                                     (str(sid),)).fetchone() is not None
        first = self.first_seen_attempt_ids(sid)
        for entry in out:
            entry["first_seen"] = items[entry["index"]].get("attempt_id") in first
        return {"session": self.session_state(sid), "items": out, "reviewed": reviewed,
                "first_seen": self.first_seen_score(sid)}

    def first_seen_attempt_ids(self, sid: int) -> set[int]:
        """Attempts in this session at questions the learner had never answered before."""
        return {r["id"] for r in self.conn.execute(
            f"SELECT a.id FROM attempts a WHERE a.session_id=? AND {FIRST_ATTEMPT}", (sid,))}

    def first_seen_score(self, sid: int) -> dict:
        """Score on first-seen questions only, worked out from attempts so it covers past sessions too.

        Questions seen only in an abandoned mock or diagnostic still count as first-seen, because those
        sessions record no attempts.
        """
        r = self.conn.execute(
            f"SELECT COUNT(*) AS n, COALESCE(SUM(a.correct), 0) AS c, COALESCE(SUM(a.score), 0) AS s "
            f"FROM attempts a WHERE a.session_id=? AND {FIRST_ATTEMPT}", (sid,)).fetchone()
        return {"n": r["n"], "correct": r["c"], "percent": round(r["s"] / r["n"] * 100, 1) if r["n"] else None}

    def mark_mock_reviewed(self, sid: int) -> None:
        s = self._session(sid)
        if s["kind"] != "mock" or s["status"] != "completed":
            raise TutorError("Only a completed mock exam can be marked as reviewed.")
        self.conn.execute("INSERT INTO study_log(day, activity, ref, seconds, created_at) VALUES (?, ?, ?, 0, ?)",
                          (self.today().isoformat(), "manual:mock_review", str(sid), dbm.utcnow()))
        self.conn.commit()

    def abandon(self, sid: int) -> dict:
        s = self._session(sid)
        if s["status"] != "active":
            return self.session_state(sid)
        if s["kind"] in DEFERRED_KINDS:
            # Nothing is recorded for an abandoned diagnostic or mock; answers were never revealed.
            self.conn.execute("UPDATE sessions SET status='abandoned', completed_at=? WHERE id=?", (dbm.utcnow(), sid))
            self.conn.commit()
            return self.session_state(sid)
        return self._close_session(sid, status="abandoned")

    # ------------------------------------------------------------------ session builders
    def start_diagnostic(self) -> int:
        if not self.configured():
            raise TutorError("Set your exam date and study time first.", 409)
        qids = selector.diagnostic_set(self.b.practice_questions, self.objective_ids, self.rng())
        return self.create_session("diagnostic", qids, "Diagnostic assessment")

    def challenge_set(self) -> dict:
        """The challenge questions as the learner first sees them: no answers, no objective, shuffled options.
        Nothing is read from or written to the progress database."""
        rng = self.rng()
        out = []
        for q in self.b.challenge_questions:
            keys = [o["key"] for o in q["options"]]
            rng.shuffle(keys)
            out.append(self.public_question(q, {"order": keys}))
        rng.shuffle(out)
        return {"total": len(out), "questions": out}

    def challenge_check(self, qid: str, choices: Any) -> dict:
        """Mark one challenge answer and explain it. Stateless: nothing is stored and no score is affected."""
        q = next((c for c in self.b.challenge_questions if c["id"] == qid), None)
        if q is None:
            raise TutorError("No such challenge question.", 404)
        if not isinstance(choices, list) or not all(isinstance(c, str) for c in choices):
            raise TutorError("Choose an answer first.")
        keys = {o["key"] for o in q["options"]}
        chosen = sorted(set(choices))
        need = q.get("select", 1)
        if not chosen or not set(chosen) <= keys or len(chosen) != need:
            raise TutorError(f"Choose exactly {need} answer{'s' if need != 1 else ''}.")
        right = sorted(o["key"] for o in q["options"] if o["correct"])
        return {"correct": chosen == right, "chosen": chosen, "correct_keys": right,
                "options": [{"key": o["key"], "correct": o["correct"], "rationale_html": render(o["rationale"])}
                            for o in q["options"]],
                "explanation_html": render(q["explanation"]), "teaching_point": q["teaching_point"],
                "objective_id": q["objective_id"],
                "objective_title": self.b.objectives_by_id[q["objective_id"]]["title"]}

    def start_mock(self, length: str = "full", unseen_only: bool = False) -> int:
        total, minutes = (90, 90) if length == "full" else (45, 45)
        pbq_count = 4 if length == "full" else 2
        pool = self.b.questions
        if unseen_only:
            # Only questions never answered in any session. Refuse rather than quietly fall back to repeats.
            seen = self._answered_ids()
            pool = [q for q in pool if q["id"] not in seen]
        qids = selector.mock_set(pool, self.question_history(), self.today(), self.rng(), total,
                                 pbq_count=pbq_count, concept_history=self.concept_history())
        if unseen_only:
            pbqs = sum(1 for qid in qids if self.b.questions_by_id[qid]["type"].startswith("pbq"))
            if len(qids) < total or pbqs < pbq_count:
                raise TutorError(f"Not enough unseen questions for a {length} mock: found {len(qids)} of {total}, "
                                 f"with {pbqs} of {pbq_count} performance-based questions. "
                                 "Start the ordinary mock instead.", 409)
        return self.create_session("mock", qids, f"Mock exam ({'full' if length == 'full' else 'half'} length)",
                                   config={"length": length, "unseen_only": unseen_only}, time_limit_sec=minutes * 60)

    def _pick(self, n: int, **kw: Any) -> list[str]:
        return selector.choose(self.b.practice_questions, self.question_history(), self.topic_levels(), self.today(), n,
                               self.rng(), concept_history=self.concept_history(), **kw)

    def start_practice(self, objectives: list[str] | None = None, domains: list[str] | None = None,
                       topics: list[str] | None = None, n: int = 10, difficulty: int | None = None,
                       unseen_only: bool = False, quick_recall: bool = False) -> int:
        n = max(3, min(int(n), 40))
        for o in objectives or []:
            if o not in self.b.objectives_by_id:
                raise TutorError(f"Unknown objective {o}.")
        # Questions never answered before; a session may be shorter than n when fewer are left.
        seen = self._answered_ids() if unseen_only else None
        if quick_recall:
            seen = (seen or set()) | {q["id"] for q in self.b.practice_questions if not self._is_quick_recall(q)}
        qids = self._pick(n, objectives=set(objectives) if objectives else None,
                          domains=set(domains) if domains else None, topics=set(topics) if topics else None,
                          types={"single", "multi"}, desired_difficulty=difficulty, exclude=seen)
        if (unseen_only or quick_recall) and not qids:
            raise TutorError("No questions of that kind are left there." if quick_recall
                             else "No unseen questions are left there.", 409)
        if objectives:
            label = "Practice: " + ", ".join(objectives)
        elif domains:
            label = "Practice: Domain " + ", ".join(domains)
        else:
            label = "Practice: mixed"
        if unseen_only:
            label += " (unseen questions)"
        if quick_recall:
            label += " (quick recall)"
        return self.create_session("practice", qids, label, config={"objectives": objectives, "domains": domains})

    @staticmethod
    def _is_quick_recall(q: dict) -> bool:
        """Short term-style question: single answer, no exhibit, short stem, short options."""
        def words(text: str) -> int:
            return len(re.sub(r"\([^)]*\)", " ", text).split())
        return (q["type"] == "single" and "```" not in q["stem"] and words(q["stem"]) <= RECALL_MAX_STEM_WORDS
                and all(words(o["text"]) <= RECALL_MAX_OPTION_WORDS for o in q["options"]))

    def acronym_study(self) -> dict:
        """The official acronym list in the order worth learning it: those met most in questions first.
        Counts questions (stem and options, bracketed expansions ignored) and carries no answers."""
        used: dict[str, int] = {}
        for q in self.b.questions_by_id.values():
            if q.get("retired"):
                continue
            found: set[str] = set()
            for text in [q["stem"]] + [o["text"] for o in q.get("options", [])]:
                found.update(re.findall(r"\b[A-Z][A-Z0-9]{1,}\b", re.sub(r"\([^)]*\)", " ", text)))
            for a in found:
                used[a] = used.get(a, 0) + 1
        rows = []
        for a in self.b.acronyms:
            n = used.get(a["acronym"], 0)
            rows.append({"acronym": a["acronym"], "expansion": " ".join(a["expansion"].split()), "questions": n,
                         "tier": 1 if n >= ACRONYM_OFTEN else 2 if n else 3})
        rows.sort(key=lambda r: (r["tier"], -r["questions"], r["acronym"]))
        # official_ready is false until the official list has been downloaded (tutor/official.py); the page then
        # shows how to fetch it, and the acronym quiz never starts with an empty list.
        return {"rows": rows, "tiers": {t: sum(1 for r in rows if r["tier"] == t) for t in (1, 2, 3)},
                "official_ready": bool(rows)}

    def unseen_summary(self) -> dict:
        """How many practice questions have never been answered, per objective. Counts only: no ids,
        stems or answers. Mock-only questions are held back for mocks and are not counted."""
        seen = self._answered_ids()
        per: dict[str, list[int]] = {}
        pbq = [0, 0]
        for q in self.b.practice_questions:
            if q["type"] in ("single", "multi"):
                c = per.setdefault(q["objective_id"], [0, 0])
                c[0] += 1
                c[1] += q["id"] not in seen
            elif q["type"] in PBQ_TYPES:
                pbq[0] += 1
                pbq[1] += q["id"] not in seen
        rows = []
        for d in self.b.objectives["domains"]:
            for o in d["objectives"]:
                total, unseen = per.get(o["id"], [0, 0])
                rows.append({"id": o["id"], "title": o["title"], "domain_id": d["id"], "total": total,
                             "unseen": unseen})
        return {"objectives": rows, "total": sum(r["total"] for r in rows),
                "unseen": sum(r["unseen"] for r in rows), "pbq": {"total": pbq[0], "unseen": pbq[1]}}

    def start_review(self, n: int | None = None) -> int:
        """One question per due topic, most overdue first. The session is sized to what is due (up to
        MAX_REVIEW_QUESTIONS) so a normal day's reviews are cleared in one sitting and no backlog builds."""
        due = self.due_topics()
        if not due:
            raise TutorError("Nothing is due for review today. Try weak-area practice instead.", 409)
        n = n or min(len(due), MAX_REVIEW_QUESTIONS)
        due.sort(key=lambda d: (-d["overdue_days"], d["level"]))
        history = self.question_history()
        levels = self.topic_levels()
        concepts = self.concept_history()
        chosen: list[str] = []
        rng = self.rng()
        for d in due:
            if len(chosen) >= n:
                break
            pick = selector.choose(self.b.practice_questions, history, levels, self.today(), 1, rng, topics={d["topic_id"]},
                                   exclude=set(chosen), types={"single", "multi"}, concept_history=concepts)
            chosen.extend(pick)
        return self.create_session("review", chosen, f"Spaced review ({len(due)} topic(s) due)",
                                   config={"due_topics": [d["topic_id"] for d in due]})

    def start_domain_quiz(self, domain: str) -> int:
        if domain not in self.domain_weights:
            raise TutorError("Unknown domain.")
        qids = self._pick(20, domains={domain}, types={"single", "multi"})
        return self.create_session("domain_quiz", qids, f"Domain {domain} assessment", config={"domain": domain})

    def _introduced_topics(self) -> set[str]:
        return {t for t, l in self.topic_levels().items() if l >= mm.INTRODUCED}

    def start_cumulative(self, n: int = 20) -> int:
        intro = self._introduced_topics()
        if not intro:
            raise TutorError("Complete at least one lesson first.", 409)
        weights = {t: self.domain_weights[self.topic_domain[t]] / 28 for t in intro}
        qids = self._pick(n, topics=intro, types={"single", "multi"}, topic_weights=weights)
        return self.create_session("cumulative_quiz", qids, f"Cumulative quiz ({len(qids)} questions)")

    def start_daily_quiz(self) -> int:
        today = self.today().isoformat()
        today_lessons = [r["lesson_id"] for r in self.conn.execute(
            "SELECT DISTINCT ref AS lesson_id FROM study_log WHERE activity='lesson' AND day=?", (today,))]
        today_lessons += [r["lesson_id"] for r in self.conn.execute("SELECT lesson_id, started_at FROM lesson_progress")
                          if r["started_at"] and _local_day(r["started_at"]) == today]
        recent_topics = {t for lid in today_lessons if lid in self.b.lessons_by_id
                         for t in self.b.lessons_by_id[lid]["topics"]}
        intro = self._introduced_topics()
        if not intro:
            raise TutorError("Complete at least one lesson first.", 409)
        # Due topics first, so the quiz also does review work, then today's lessons, then everything else.
        review: list[str] = []
        for d in sorted(self.due_topics(), key=lambda d: (-d["overdue_days"], d["level"])):
            if len(review) >= DAILY_QUIZ_REVIEW_QUESTIONS:
                break
            review += self._pick(1, topics={d["topic_id"]}, exclude=set(review), types={"single", "multi"})
        first = self._pick(max(0, 7 - len(review)), topics=recent_topics or intro, exclude=set(review),
                           types={"single", "multi"})
        rest = self._pick(10 - len(review) - len(first), topics=(intro - recent_topics) or intro,
                          exclude=set(review + first), types={"single", "multi"})
        return self.create_session("daily_quiz", review + first + rest, "End-of-day quiz")

    def start_remediation(self, n: int = 15) -> int:
        levels = self.topic_levels()
        intro = {t for t, l in levels.items() if l >= mm.INTRODUCED} or set(levels)
        conf_topics = self._confusion_topics()
        overdue = {d["topic_id"] for d in self.due_topics()}
        tw = {t: self.domain_weights[self.topic_domain[t]] for t in levels}
        weights = selector.weakness_weights({t: levels[t] for t in intro}, tw, conf_topics, overdue)
        top = sorted(weights, key=weights.get, reverse=True)[:max(5, n // 2)]
        qids = self._pick(n, topics=set(top), types={"single", "multi"}, topic_weights=weights)
        return self.create_session("remediation", qids, "Weak-area remediation", config={"topics": top})

    def start_pbq_practice(self, n: int = 4) -> int:
        qids = self._pick(n, types=PBQ_TYPES)
        return self.create_session("pbq_practice", qids, "Performance-based practice")

    def start_lesson_session(self, lesson_id: str, kind: str) -> int:
        lesson = self.b.lessons_by_id.get(lesson_id)
        if lesson is None:
            raise TutorError("Unknown lesson.", 404)
        if kind not in ("knowledge_check", "lesson_test"):
            raise TutorError("Unknown lesson activity.")
        self._ensure_lesson_row(lesson_id)
        topics = set(lesson["topics"])
        if kind == "knowledge_check":
            qids = self._pick(5, topics=topics, types={"single", "multi"}, desired_difficulty=1)
            if len(qids) < 5:
                qids += self._pick(5 - len(qids), topics=topics, exclude=set(qids))
        else:
            used = self._lesson_question_ids(lesson_id)
            qids = self._pick(6, topics=topics, exclude=used, desired_difficulty=3)
            if len(qids) < 4:
                qids += self._pick(6 - len(qids), topics=topics, exclude=set(qids))
        title = f"{'Knowledge check' if kind == 'knowledge_check' else 'Lesson test'}: {lesson['title']}"
        return self.create_session(kind, qids, title, lesson_id=lesson_id)

    def _lesson_question_ids(self, lesson_id: str) -> set[str]:
        rows = self.conn.execute("SELECT items_json FROM sessions WHERE lesson_id=?", (lesson_id,)).fetchall()
        return {i["qid"] for r in rows for i in json.loads(r["items_json"])}

    # ------------------------------------------------------------------ contrast drills
    def confusion_pairs(self, min_count: int = 2) -> list[dict]:
        rows = self.conn.execute("SELECT * FROM confusions WHERE count >= ? ORDER BY count DESC, last_at DESC",
                                 (min_count,)).fetchall()
        out = []
        for r in rows:
            pending = r["last_drill_at"] is None or r["last_at"] > r["last_drill_at"]
            out.append({"chosen": r["chosen_concept"], "correct": r["correct_concept"], "count": r["count"],
                        "pending": pending, "chosen_label": self._concept_label(r["chosen_concept"]),
                        "correct_label": self._concept_label(r["correct_concept"])})
        return out

    def _concept_label(self, tag: str) -> str:
        for q in self.b.practice_questions:
            for o in q.get("options", []):
                if o.get("concept") == tag:
                    return re.sub(r"\s+", " ", o["text"])[:80]
        return tag.replace("-", " ")

    def _confusion_topics(self) -> set[str]:
        tags = {p["chosen"] for p in self.confusion_pairs()} | {p["correct"] for p in self.confusion_pairs()}
        return {t for q in self.b.practice_questions if q["concept"] in tags for t in q["topics"]}

    def start_contrast(self, chosen: str | None = None, correct: str | None = None,
                       tags: list[str] | None = None) -> int:
        pairs = [p for p in self.confusion_pairs() if p["pending"]] or self.confusion_pairs()
        if chosen and correct:
            pairs = [p for p in pairs if p["chosen"] == chosen and p["correct"] == correct]
        elif tags:
            if not (isinstance(tags, list) and all(isinstance(t, str) for t in tags)):
                raise TutorError("Tags must be a list of concept names.")
            # Order-free match, so a caller can name a pair without saying which side was the mistake.
            pairs = [p for p in self.confusion_pairs() if {p["chosen"], p["correct"]} == set(tags)]
        if not pairs:
            raise TutorError("No repeated confusions recorded yet.", 409)
        pair = pairs[0]
        tags = {pair["chosen"], pair["correct"]}
        cands = [q for q in self.b.practice_questions if q["type"] in ("single", "multi") and
                 (q["concept"] in tags or any(o.get("concept") in tags and o["correct"] for o in q["options"]))]
        history = self.question_history()
        cands.sort(key=lambda q: (q["id"] in history, history[q["id"]].last_day if q["id"] in history else date.min))
        qids = [q["id"] for q in cands[:6]]
        neutral = " vs ".join(sorted(t.replace("-", " ") for t in tags))
        return self.create_session("contrast", qids, f"Contrast drill: {neutral}",
                                   config={"chosen": pair["chosen"], "correct": pair["correct"]})

    def _contrast_panel(self, cfg: dict, reveal: bool = False) -> dict:
        """Neutral description of the two concepts being contrasted. It never says which one was the
        learner's mistake or which is correct, and lesson distinctions appear only after the first answer."""
        tags = {cfg.get("chosen"), cfg.get("correct")} - {None}
        distinctions = []
        if reveal:
            for l in self.b.lessons:
                for k in l["key_distinctions"]:
                    if tags & set(k.get("tags", [])):
                        distinctions.append({"concepts": k["concepts"], "html": render(k["distinction"]),
                                             "lesson": l["id"]})
        return {"concepts": sorted(t.replace("-", " ") for t in tags), "distinctions": distinctions[:4]}

    # ------------------------------------------------------------------ lessons
    def _ensure_lesson_row(self, lesson_id: str) -> sqlite3.Row:
        self.conn.execute("INSERT OR IGNORE INTO lesson_progress(lesson_id, status, started_at) "
                          "VALUES (?, 'in_progress', ?)", (lesson_id, dbm.utcnow()))
        self.conn.execute("UPDATE lesson_progress SET status='in_progress', started_at=COALESCE(started_at, ?) "
                          "WHERE lesson_id=? AND status='not_started'", (dbm.utcnow(), lesson_id))
        self.conn.commit()
        return self.conn.execute("SELECT * FROM lesson_progress WHERE lesson_id=?", (lesson_id,)).fetchone()

    def open_lesson(self, lesson_id: str) -> dict:
        lesson = self.b.lessons_by_id.get(lesson_id)
        if lesson is None:
            raise TutorError("Unknown lesson.", 404)
        row = self._ensure_lesson_row(lesson_id)
        self.mark_lesson_seen(lesson["topics"])
        return self.lesson_view(lesson_id, row)

    def lesson_view(self, lesson_id: str, row: sqlite3.Row | None = None) -> dict:
        lesson = self.b.lessons_by_id[lesson_id]
        row = row or self.conn.execute("SELECT * FROM lesson_progress WHERE lesson_id=?", (lesson_id,)).fetchone()
        levels = self.topic_levels()
        obj = self.b.objectives_by_id[lesson["objective_id"]]
        sessions = {}
        for col in ("check_session_id", "test_session_id"):
            if row and row[col]:
                srow = self._session(row[col])
                sessions[col] = {"id": srow["id"], "result": json.loads(srow["result_json"]) if srow["result_json"] else None}
        mistakes = self._lesson_mistakes(lesson_id)
        due = {r["topic_id"]: r["srs_due"] for r in self.conn.execute("SELECT topic_id, srs_due FROM topic_state")}
        notes = [dict(r) for r in self.conn.execute(
            "SELECT * FROM notes WHERE lesson_id=? ORDER BY id", (lesson_id,))]
        guide_sections = self.b.guide_sections.get("sections", [])
        return {
            "id": lesson["id"], "title": lesson["title"], "objective_id": lesson["objective_id"],
            "objective_title": obj["title"], "domain_id": obj["domain_id"], "domain_name": obj["domain_name"],
            "estimated_minutes": lesson["estimated_minutes"],
            "learning_objectives": lesson["learning_objectives"],
            "topics": [{"id": t, "name": self.b.topics_by_id[t]["name"], "level": levels[t],
                        "label": mm.LEVELS[levels[t]], "next_review": due.get(t),
                        "official_items": _flatten_items(self.b.topics_by_id[t]["items"]) or
                        self.b.topics_by_id[t]["official_bullets"]} for t in lesson["topics"]],
            "sections": [{"heading": s["heading"], "html": render(s["body"])} for s in lesson["sections"]],
            "exam_relevance_html": render(lesson["exam_relevance"]),
            "misconceptions": [{"misconception": m["misconception"], "correction": m["correction"]}
                               for m in lesson["misconceptions"]],
            "summary_html": render(lesson["summary"]),
            "key_terms": lesson["key_terms"],
            "key_distinctions": [{"concepts": k["concepts"], "html": render(k["distinction"])}
                                 for k in lesson["key_distinctions"]],
            "explain_prompts": [{"index": i, "prompt": p["prompt"]} for i, p in enumerate(lesson["explain_prompts"])],
            "guide_refs": lesson["guide_refs"],
            "guide_accuracy_notes": [n for n in self.b.guide_sections.get("accuracy_notes", [])
                                     if set(n["pages"]) & {p for g in lesson["guide_refs"] for p in g["pages"]}],
            "guide_sections": [s for s in guide_sections if set(s["topics"]) & set(lesson["topics"])],
            "supplementary_sources": lesson["supplementary_sources"],
            "progress": {
                "status": row["status"] if row else "not_started",
                "sections_seen": json.loads(row["sections_seen"]) if row else [],
                "time_spent_sec": row["time_spent_sec"] if row else 0,
                "knowledge_check": sessions.get("check_session_id"),
                "lesson_test": sessions.get("test_session_id"),
                "completed_at": row["completed_at"] if row else None,
            },
            "mistakes": mistakes,
            "notes": notes,
            "completion_rule": "A lesson is complete when every section has been read and both the knowledge "
                               "check and the short test have been finished. Completing a lesson does not by itself "
                               "raise mastery; only your answers do.",
        }

    def _lesson_mistakes(self, lesson_id: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT a.* FROM attempts a JOIN sessions s ON s.id=a.session_id WHERE s.lesson_id=? AND a.correct=0 "
            "ORDER BY a.id", (lesson_id,)).fetchall()
        out = []
        for r in rows:
            q = self.b.questions_by_id.get(r["question_id"])
            if not q:
                continue
            out.append({"question_id": r["question_id"], "teaching_point": q["teaching_point"],
                        "misconception": r["misconception"], "dont_know": bool(r["dont_know"])})
        return out

    def record_section(self, lesson_id: str, index: int, seconds: int) -> dict:
        lesson = self.b.lessons_by_id.get(lesson_id)
        if lesson is None:
            raise TutorError("Unknown lesson.", 404)
        if not 0 <= index < len(lesson["sections"]):
            raise TutorError("No such section.")
        row = self._ensure_lesson_row(lesson_id)
        seen = set(json.loads(row["sections_seen"]))
        seen.add(index)
        secs = _clamp_time(seconds) or 0
        self.conn.execute("UPDATE lesson_progress SET sections_seen=?, time_spent_sec=time_spent_sec+? WHERE lesson_id=?",
                          (json.dumps(sorted(seen)), secs, lesson_id))
        if secs:
            self.conn.execute("INSERT INTO study_log(day, activity, ref, seconds, created_at) VALUES (?, 'lesson', ?, ?, ?)",
                              (self.today().isoformat(), lesson_id, secs, dbm.utcnow()))
        self.conn.commit()
        self._maybe_complete_lesson(lesson_id)
        return {"sections_seen": sorted(seen)}

    def _maybe_complete_lesson(self, lesson_id: str) -> bool:
        lesson = self.b.lessons_by_id[lesson_id]
        row = self.conn.execute("SELECT * FROM lesson_progress WHERE lesson_id=?", (lesson_id,)).fetchone()
        if row is None or row["status"] == "completed":
            return bool(row and row["status"] == "completed")
        seen = set(json.loads(row["sections_seen"]))
        if len(seen) >= len(lesson["sections"]) and row["check_session_id"] and row["test_session_id"]:
            self.conn.execute("UPDATE lesson_progress SET status='completed', completed_at=? WHERE lesson_id=?",
                              (dbm.utcnow(), lesson_id))
            self.conn.commit()
            dbm.log_event(self.conn, "lesson_completed", {"lesson_id": lesson_id})
            return True
        return False

    def explain_prompt(self, lesson_id: str, index: int, answer: str, self_rating: int | None = None) -> dict:
        lesson = self.b.lessons_by_id.get(lesson_id)
        if lesson is None or not 0 <= index < len(lesson["explain_prompts"]):
            raise TutorError("Unknown prompt.", 404)
        if not isinstance(answer, str):
            raise TutorError("Your explanation must be text.")
        answer = answer.strip()
        if len(answer) < 10:
            raise TutorError("Write at least a sentence in your own words first.")
        if len(answer) > 5000:
            raise TutorError("Please keep your explanation under 5,000 characters.")
        if self_rating is not None and self_rating not in (1, 2, 3):
            raise TutorError("Self-rating must be 1, 2 or 3.")
        p = lesson["explain_prompts"][index]
        now = dbm.utcnow()
        self.conn.execute(
            "INSERT INTO notes(kind, lesson_id, topic_id, prompt, body, self_rating, created_at, updated_at) "
            "VALUES ('explanation', ?, NULL, ?, ?, ?, ?, ?)", (lesson_id, p["prompt"], answer, self_rating, now, now))
        self.conn.commit()
        return {"model_answer_html": render(p["model_answer"]), "saved": True}

    # ------------------------------------------------------------------ notes
    def add_note(self, body: str, lesson_id: str | None = None, topic_id: str | None = None) -> dict:
        if not isinstance(body, str) or (lesson_id is not None and not isinstance(lesson_id, str))                 or (topic_id is not None and not isinstance(topic_id, str)):
            raise TutorError("A note must be text.")
        body = body.strip()
        if not body:
            raise TutorError("A note cannot be empty.")
        if len(body) > 10000:
            raise TutorError("Notes are limited to 10,000 characters.")
        if lesson_id and lesson_id not in self.b.lessons_by_id:
            raise TutorError("Unknown lesson.")
        if topic_id and topic_id not in self.b.topics_by_id:
            raise TutorError("Unknown topic.")
        now = dbm.utcnow()
        cur = self.conn.execute("INSERT INTO notes(kind, lesson_id, topic_id, body, created_at, updated_at) "
                                "VALUES ('note', ?, ?, ?, ?, ?)", (lesson_id, topic_id, body, now, now))
        self.conn.commit()
        return {"id": cur.lastrowid}

    def delete_note(self, note_id: int) -> None:
        self.conn.execute("DELETE FROM notes WHERE id=? AND kind='note'", (note_id,))
        self.conn.commit()

    def search(self, query: str) -> dict:
        q = (query or "").strip().lower()
        terms = []
        for l in self.b.lessons:
            for k in l["key_terms"]:
                terms.append({"term": k["term"], "definition": k["definition"], "lesson_id": l["id"],
                              "objective_id": l["objective_id"], "origin": "lesson"})
        acr = [{"term": a["acronym"], "definition": a["expansion"], "origin": "official acronym list"}
               for a in self.b.acronyms]
        glossary = [{**g, "origin": g.get("origin", "glossary")} for g in self.b.glossary]
        notes = [dict(r) for r in self.conn.execute("SELECT * FROM notes ORDER BY updated_at DESC")]
        if q:
            def hit(*fields: Any) -> bool:
                return any(q in str(f).lower() for f in fields if f)
            terms = [t for t in terms if hit(t["term"], t["definition"])]
            acr = [a for a in acr if hit(a["term"], a["definition"])]
            glossary = [g for g in glossary if hit(g.get("term"), g.get("definition"))]
            notes = [n for n in notes if hit(n["body"], n["prompt"])]
            sections = []
            for l in self.b.lessons:
                for s in l["sections"]:
                    if q in s["heading"].lower() or q in s["body"].lower():
                        sections.append({"lesson_id": l["id"], "lesson_title": l["title"], "heading": s["heading"]})
            pages = [{"page": p["page"], "snippet": _snippet(p["text"], q)} for p in self.b.guide_pages
                     if q in p["text"].lower()]
        else:
            sections, pages = [], []
        terms.sort(key=lambda t: t["term"].lower())
        return {"terms": terms[:300], "acronyms": acr[:400], "glossary": glossary, "notes": notes[:200],
                "lesson_sections": sections[:50], "guide_pages": pages[:30]}

    # ------------------------------------------------------------------ dashboard and analytics
    def next_activity(self) -> dict:
        if not self.configured():
            return {"kind": "setup", "label": "Set your exam date and study time", "reason": "Needed to build your plan."}
        active = self._active_session()
        if active is not None:
            return {"kind": "resume_session", "session_id": active["id"], "label": f"Resume: {active['title']}",
                    "reason": "You have an unfinished session."}
        if not self.diagnostic_done():
            return {"kind": "diagnostic", "label": "Take the diagnostic assessment",
                    "reason": "It establishes your baseline and personalises the plan. It is diagnostic, "
                              "not a measure of exam readiness."}
        inprog = self.conn.execute("SELECT lesson_id FROM lesson_progress WHERE status='in_progress' "
                                   "ORDER BY started_at DESC LIMIT 1").fetchone()
        due = self.due_topics()
        overdue = [d for d in due if d["overdue_days"] > 0]
        # One review round comes first each day; after that, today's lessons take priority and any
        # remaining reviews are offered once the planned work is done.
        if (overdue or len(due) >= 5) and not self._reviewed_today():
            return {"kind": "review", "label": f"Spaced review ({len(due)} topic(s) due)",
                    "reason": "Reviewing on schedule protects what you have already learned."}
        if inprog and inprog["lesson_id"] in self.b.lessons_by_id:
            l = self.b.lessons_by_id[inprog["lesson_id"]]
            return {"kind": "lesson", "lesson_id": l["id"], "label": f"Continue lesson {l['id']}: {l['title']}",
                    "reason": "You started this lesson but have not finished it."}
        day = self.today_day()
        if day:
            for a in day["activities"]:
                if a["done"]:
                    continue
                k = a["kind"]
                if k == "review" and due:
                    return {"kind": "review", "label": f"Spaced review ({len(due)} topic(s) due)",
                            "reason": "Part of today's plan."}
                if k == "lesson":
                    l = self.b.lessons_by_id.get(a["ref"])
                    if l:
                        return {"kind": "lesson", "lesson_id": l["id"], "label": f"Start lesson {l['id']}: {l['title']}",
                                "reason": f"Day {day['day']} of your plan."}
                if k in ("domain_quiz", "cumulative_quiz", "daily_quiz", "mock", "remediation", "pbq_practice",
                         "contrast", "unseen_mock", "slideshows", "challenge"):
                    return {"kind": k, "ref": a["ref"], "label": a["label"], "reason": f"Day {day['day']} of your plan."}
        pending = [p for p in self.confusion_pairs() if p["pending"]]
        if pending:
            p = pending[0]
            neutral = " vs ".join(sorted([p["chosen"].replace("-", " "), p["correct"].replace("-", " ")]))
            return {"kind": "contrast", "label": f"Contrast drill: {neutral}",
                    "reason": f"You have confused these {p['count']} times."}
        if due:
            return {"kind": "review", "label": f"Another review round ({len(due)} topic(s) still due)",
                    "reason": "Today's planned work is done; clearing reviews keeps the schedule on track."}
        nxt = next((l for l in self.b.lessons if l["id"] not in self.completed_lessons()), None)
        if nxt:
            return {"kind": "lesson", "lesson_id": nxt["id"], "label": f"Get ahead: lesson {nxt['id']}: {nxt['title']}",
                    "reason": "Today's planned work is complete."}
        return {"kind": "remediation", "label": "Weak-area remediation", "reason": "Strengthen your weakest objectives."}

    def _reviewed_today(self) -> bool:
        return self.conn.execute(
            "SELECT 1 FROM sessions s WHERE s.kind='review' AND s.status='completed' AND EXISTS "
            "(SELECT 1 FROM attempts a WHERE a.session_id = s.id AND a.answered_on = ?)",
            (self.today().isoformat(),)).fetchone() is not None

    def last_session_summary(self) -> dict | None:
        today = self.today().isoformat()
        # Sessions are dated by their answers, on the same clock as the rest of the engine.
        rows = self.conn.execute(
            "SELECT s.*, (SELECT MAX(a.answered_on) FROM attempts a WHERE a.session_id = s.id) AS answered_day "
            "FROM sessions s WHERE s.status='completed' ORDER BY s.id DESC LIMIT 20").fetchall()
        if not rows:
            return None

        def day_of(r: sqlite3.Row) -> str:
            return r["answered_day"] or _local_day(r["completed_at"])

        last_day = day_of(rows[0])
        same_day = [r for r in rows if day_of(r) == last_day]
        lessons = [r["lesson_id"] for r in self.conn.execute(
            "SELECT lesson_id, completed_at FROM lesson_progress WHERE status='completed'")
            if r["completed_at"] and _local_day(r["completed_at"]) == last_day]
        mistakes = self.conn.execute(
            "SELECT COUNT(*) AS c FROM attempts WHERE answered_on=? AND correct=0", (last_day,)).fetchone()["c"]
        answered = self.conn.execute("SELECT COUNT(*) AS c FROM attempts WHERE answered_on=?", (last_day,)).fetchone()["c"]
        return {"day": last_day, "is_today": last_day == today,
                "sessions": [{"id": r["id"], "title": r["title"], "kind": r["kind"],
                              "percent": json.loads(r["result_json"])["percent"] if r["result_json"] else None}
                             for r in same_day],
                "lessons_completed": lessons, "questions_answered": answered, "mistakes": mistakes}

    def study_minutes(self) -> dict:
        today = self.today()
        week_start = (today - timedelta(days=6)).isoformat()
        t = self.conn.execute("SELECT COALESCE(SUM(seconds),0) AS s FROM study_log WHERE day=?",
                              (today.isoformat(),)).fetchone()["s"]
        w = self.conn.execute("SELECT COALESCE(SUM(seconds),0) AS s FROM study_log WHERE day>=?",
                              (week_start,)).fetchone()["s"]
        total = self.conn.execute("SELECT COALESCE(SUM(seconds),0) AS s FROM study_log").fetchone()["s"]
        return {"today": round(t / 60), "last7": round(w / 60), "total": round(total / 60)}

    def domain_accuracy(self, recent: int = 60, first_only: bool = False) -> dict[str, float | None]:
        out: dict[str, float | None] = {}
        need = FIRST_ATTEMPT_MIN if first_only else 5
        for d in self.domain_weights:
            rows = self.conn.execute(
                "SELECT score FROM attempts a WHERE objective_id LIKE ? AND session_kind != 'diagnostic' "
                + (f"AND {FIRST_ATTEMPT} " if first_only else "") + "ORDER BY id DESC LIMIT ?",
                (f"{d}.%", recent)).fetchall()
            out[d] = (sum(r["score"] for r in rows) / len(rows)) if len(rows) >= need else None
        return out

    def readiness(self) -> dict:
        """Readiness from first attempts wherever there are enough of them, since repeats inflate scores.

        Each measure that has to fall back to all attempts is named, so the estimate says where its
        evidence is mostly repeated questions.
        """
        levels = self.topic_levels()
        repeat_heavy: list[str] = []
        domain_acc = self.domain_accuracy(first_only=True)
        fallback = self.domain_accuracy()
        for d, acc in domain_acc.items():
            if acc is None and fallback[d] is not None:
                domain_acc[d] = fallback[d]
                repeat_heavy.append(f"Domain {d} accuracy")
        hard = self.conn.execute(f"SELECT score FROM attempts a WHERE difficulty=3 AND session_kind!='diagnostic' "
                                 f"AND {FIRST_ATTEMPT} ORDER BY id DESC LIMIT 60").fetchall()
        if len(hard) < FIRST_ATTEMPT_MIN:
            hard = self.conn.execute("SELECT score FROM attempts WHERE difficulty=3 AND session_kind!='diagnostic' "
                                     "ORDER BY id DESC LIMIT 60").fetchall()
            if len(hard) >= 10:
                repeat_heavy.append("hard-question accuracy")
        mocks = self.conn.execute("SELECT id, result_json FROM sessions WHERE kind='mock' AND status='completed' "
                                  "AND json_extract(config_json, '$.length')='full' ORDER BY id").fetchall()
        mock_scores = []
        for m in mocks:
            first = self.first_seen_score(m["id"])
            if first["n"] >= FIRST_ATTEMPT_MIN:
                mock_scores.append(first["percent"] / 100)
            else:
                mock_scores.append(json.loads(m["result_json"])["percent"] / 100)
                repeat_heavy.append(f"mock {m['id']}")
        total = self.conn.execute("SELECT COUNT(*) AS c FROM attempts").fetchone()["c"]
        inp = readiness.ReadinessInput(
            total_attempts=total, domain_accuracy=domain_acc, domain_weights=self.domain_weights,
            topic_levels=levels, topic_domain=self.topic_domain, objective_levels=self.objective_levels(levels),
            hard_accuracy=(sum(r["score"] for r in hard) / len(hard)) if len(hard) >= 10 else None,
            retention_accuracy=self.retention_accuracy(), mock_scores=mock_scores, repeat_heavy=repeat_heavy)
        return readiness.estimate(inp)

    def retention_accuracy(self) -> float | None:
        rows = self.conn.execute(
            "SELECT t.topic_id, a.answered_on, a.score FROM attempts a JOIN attempt_topics t ON t.attempt_id=a.id "
            "ORDER BY t.topic_id, a.id").fetchall()
        prev: dict[str, str] = {}
        scores = []
        for r in rows:
            p = prev.get(r["topic_id"])
            if p and (date.fromisoformat(r["answered_on"]) - date.fromisoformat(p)).days >= 3:
                scores.append(r["score"])
            prev[r["topic_id"]] = r["answered_on"]
        return sum(scores) / len(scores) if len(scores) >= 10 else None

    def dashboard(self) -> dict:
        plan = self.plan_with_status() if self.configured() else None
        levels = self.topic_levels()
        obj_levels = self.objective_levels(levels)
        s = self.settings()
        today = self.today()
        course = None
        if plan:
            start = date.fromisoformat(plan["start_date"])
            exam = date.fromisoformat(plan["exam_date"])
            course = {"day": (today - start).days + 1, "total_days": plan["total_days"],
                      "days_to_exam": (exam - today).days, "exam_date": plan["exam_date"],
                      "warnings": plan["warnings"], "reason": plan["reason"]}
        domains = []
        for d in self.b.objectives["domains"]:
            tl = [levels[t["id"]] for o in d["objectives"] for t in o["topics"]]
            domains.append({"id": d["id"], "name": d["name"], "weight": d["weight"],
                            "mastery_pct": round(100 * sum(tl) / (len(tl) * mm.EXAM_READY), 1),
                            "practising_or_better": sum(1 for x in tl if x >= mm.PRACTISING), "topics": len(tl)})
        weakest = self.weakest_topics(levels)
        recent = [{"id": r["id"], "title": r["title"], "kind": r["kind"], "completed_at": r["completed_at"],
                   "percent": json.loads(r["result_json"])["percent"] if r["result_json"] else None,
                   "total": r["total"]}
                  for r in self.conn.execute("SELECT * FROM sessions WHERE status='completed' AND kind!='mock' "
                                             "ORDER BY id DESC LIMIT 6")]
        mocks = [{"id": r["id"], "title": r["title"], "completed_at": r["completed_at"],
                  "result": json.loads(r["result_json"]) if r["result_json"] else None,
                  "first_seen": self.first_seen_score(r["id"])}
                 for r in self.conn.execute("SELECT * FROM sessions WHERE status='completed' AND kind='mock' ORDER BY id")]
        lessons_total = len(self.b.lessons)
        done = len(self.completed_lessons() & set(self.b.lessons_by_id))
        return {
            "configured": self.configured(), "settings": s, "course": course,
            "today": self.today_day() if plan else None,
            "next": self.next_activity(),
            "progress": {"lessons_completed": done, "lessons_total": lessons_total,
                         "topics_total": len(levels),
                         "topics_practising": sum(1 for v in levels.values() if v >= mm.PRACTISING),
                         "objectives_practising": sum(1 for v in obj_levels.values() if v >= mm.PRACTISING),
                         "objectives_total": len(obj_levels)},
            "domains": domains, "weakest": weakest, "reviews": self.upcoming_reviews(7),
            "recent_sessions": recent, "mocks": mocks, "confusions": self.confusion_pairs()[:5],
            "last_session": self.last_session_summary(), "study_minutes": self.study_minutes(),
            "readiness": self.readiness(), "levels": mm.LEVELS,
        }

    def weakest_topics(self, levels: dict[str, int] | None = None, n: int = 8) -> list[dict]:
        levels = levels or self.topic_levels()
        acc = {r["topic_id"]: (r["acc"], r["n"]) for r in self.conn.execute(
            "SELECT t.topic_id, AVG(a.score) AS acc, COUNT(*) AS n FROM attempts a JOIN attempt_topics t "
            "ON t.attempt_id=a.id GROUP BY t.topic_id")}
        cands = []
        for t, lvl in levels.items():
            if t not in acc:
                continue
            a, cnt = acc[t]
            w = self.domain_weights[self.topic_domain[t]]
            cands.append((lvl, a, -w, t, cnt))
        cands.sort()
        return [{"topic_id": t, "name": self.b.topics_by_id[t]["name"], "objective_id": self.b.topics_by_id[t]["objective_id"],
                 "level": lvl, "label": mm.LEVELS[lvl], "accuracy": round(a, 3), "attempts": cnt}
                for lvl, a, _, t, cnt in cands[:n] if lvl < mm.PROFICIENT]

    @staticmethod
    def _merged_pairs(pairs: list[dict], limit: int = 3) -> list[dict]:
        """Confusion pairs without direction: A-for-B and B-for-A are one pair, so the tab never says
        which side was the learner's mistake. Most frequent first."""
        merged: dict[tuple, int] = {}
        for p in pairs:
            key = tuple(sorted((p["chosen"], p["correct"])))
            merged[key] = merged.get(key, 0) + p["count"]
        top = sorted(merged.items(), key=lambda kv: -kv[1])[:limit]
        return [{"count": c, "tags": list(k)} for k, c in top]

    def weak_areas(self) -> dict:
        """Every official objective ranked by first-attempt accuracy, weakest first. Read-only, and it
        carries counts and names only: no answers, rationales or question ids."""
        levels = self.topic_levels()
        by_obj = {r["objective_id"]: (r["n"], r["total"]) for r in self.conn.execute(
            f"SELECT a.objective_id, COUNT(*) AS n, SUM(a.score) AS total FROM attempts a "
            f"WHERE {FIRST_ATTEMPT} GROUP BY a.objective_id")}
        by_topic = {r["topic_id"]: (r["n"], r["total"]) for r in self.conn.execute(
            f"SELECT t.topic_id, COUNT(*) AS n, SUM(a.score) AS total FROM attempts a JOIN attempt_topics t "
            f"ON t.attempt_id=a.id WHERE {FIRST_ATTEMPT} GROUP BY t.topic_id")}
        lapses = {r["topic_id"]: r["lapses"] for r in self.conn.execute("SELECT topic_id, lapses FROM topic_state")}
        pairs = self.confusion_pairs()
        pair_tags = {t for p in pairs for t in (p["chosen"], p["correct"])}
        tag_objectives: dict[str, set[str]] = {}
        for q in self.b.questions_by_id.values():
            if q["concept"] in pair_tags:
                tag_objectives.setdefault(q["concept"], set()).add(q["objective_id"])
        mock = None
        for r in self.conn.execute("SELECT id, completed_at, config_json, result_json FROM sessions "
                                   "WHERE kind='mock' AND status='completed' ORDER BY id DESC"):
            if json.loads(r["config_json"] or "{}").get("length") == "full" and r["result_json"]:
                mock = {"completed_at": r["completed_at"],
                        "by_objective": json.loads(r["result_json"]).get("by_objective", {})}
                break
        rows = []
        for d in self.b.objectives["domains"]:
            for o in d["objectives"]:
                n, total = by_obj.get(o["id"], (0, 0.0))
                shrunk = ((total or 0.0) + WEAK_PRIOR_N * WEAK_LINE) / (n + WEAK_PRIOR_N)
                topics = []
                for t in o["topics"]:
                    tn, tt = by_topic.get(t["id"], (0, 0.0))
                    acc = tt / tn if tn else None
                    if tn and (levels[t["id"]] < mm.PRACTISING or (acc is not None and acc < WEAK_LINE)):
                        topics.append({"id": t["id"], "name": t["name"], "attempts": tn,
                                       "accuracy": round(acc, 3), "label": mm.LEVELS[levels[t["id"]]],
                                       "lapses": lapses.get(t["id"], 0)})
                topics.sort(key=lambda x: x["accuracy"])
                state = ("not_started" if n == 0 else "thin" if n < WEAK_MIN_N
                         else "weak" if shrunk < WEAK_LINE else "ok")
                m = (mock or {}).get("by_objective", {}).get(o["id"])
                rows.append({
                    "id": o["id"], "title": o["title"], "domain_id": d["id"], "state": state,
                    "first_attempts": n, "accuracy": round(total / n, 3) if n else None,
                    "score": round(shrunk, 3),
                    "lapses": sum(lapses.get(t["id"], 0) for t in o["topics"]),
                    "weak_topics": topics,
                    "lessons": [l["id"] for l in self.b.lessons if l["objective_id"] == o["id"]],
                    "mock": {"percent": m["percent"], "n": m["n"]} if m else None,
                    "confusions": self._merged_pairs([p for p in pairs if o["id"] in tag_objectives.get(
                        p["chosen"], set()) | tag_objectives.get(p["correct"], set())])})
        weight = {d["id"]: d["weight"] for d in self.b.objectives["domains"]}
        rows.sort(key=lambda r: ({"weak": 0, "ok": 1, "thin": 2, "not_started": 3}[r["state"]],
                                 r["score"] if r["state"] == "weak" else 0, -weight[r["domain_id"]],
                                 tuple(map(int, r["id"].split(".")))))
        pbq = [{"qtype": r["qtype"], "first_attempts": r["n"], "accuracy": round(r["acc"], 3)}
               for r in self.conn.execute(
                   f"SELECT a.qtype, COUNT(*) AS n, AVG(a.score) AS acc FROM attempts a "
                   f"WHERE a.qtype LIKE 'pbq%' AND {FIRST_ATTEMPT} GROUP BY a.qtype ORDER BY a.qtype")]
        return {"objectives": rows, "pbq": pbq, "weak_line": WEAK_LINE, "prior_n": WEAK_PRIOR_N, "min_n": WEAK_MIN_N,
                "mock_date": (mock or {}).get("completed_at")}

    def analytics(self) -> dict:
        levels = self.topic_levels()
        obj_levels = self.objective_levels(levels)
        per_topic = {r["topic_id"]: dict(r) for r in self.conn.execute(
            "SELECT t.topic_id, COUNT(*) AS n, AVG(a.score) AS acc, MAX(a.answered_on) AS last FROM attempts a "
            "JOIN attempt_topics t ON t.attempt_id=a.id GROUP BY t.topic_id")}
        # First tries only: a repeat is partly remembered, so it flatters a topic that a mastery label may call ready.
        first_topic = {r["topic_id"]: dict(r) for r in self.conn.execute(
            "SELECT t.topic_id, COUNT(*) AS n, AVG(a.score) AS acc FROM attempts a "
            f"JOIN attempt_topics t ON t.attempt_id=a.id WHERE {FIRST_ATTEMPT} GROUP BY t.topic_id")}
        first_obj = {r["objective_id"]: dict(r) for r in self.conn.execute(
            f"SELECT a.objective_id, COUNT(*) AS n, AVG(a.score) AS acc FROM attempts a WHERE {FIRST_ATTEMPT} "
            "GROUP BY a.objective_id")}
        state = {r["topic_id"]: dict(r) for r in self.conn.execute("SELECT * FROM topic_state")}
        objectives = []
        for d in self.b.objectives["domains"]:
            for o in d["objectives"]:
                accs = self.conn.execute("SELECT COUNT(*) AS n, AVG(score) AS acc FROM attempts WHERE objective_id=?",
                                         (o["id"],)).fetchone()
                objectives.append({
                    "id": o["id"], "title": o["title"], "domain_id": d["id"], "level": obj_levels[o["id"]],
                    "label": mm.LEVELS[obj_levels[o["id"]]], "attempts": accs["n"],
                    "accuracy": round(accs["acc"], 3) if accs["acc"] is not None else None,
                    "first_try": _first_try(first_obj.get(o["id"])),
                    "topics": [{"id": t["id"], "name": t["name"], "level": levels[t["id"]],
                                "label": mm.LEVELS[levels[t["id"]]],
                                "attempts": per_topic.get(t["id"], {}).get("n", 0),
                                "accuracy": round(per_topic[t["id"]]["acc"], 3) if t["id"] in per_topic else None,
                                "first_try": _first_try(first_topic.get(t["id"])),
                                "last": per_topic.get(t["id"], {}).get("last"),
                                "next_review": state.get(t["id"], {}).get("srs_due"),
                                "lapses": state.get(t["id"], {}).get("lapses", 0)} for t in o["topics"]],
                })
        by_type = [dict(r) for r in self.conn.execute(
            "SELECT qtype, style, COUNT(*) AS n, AVG(score) AS acc FROM attempts GROUP BY qtype, style ORDER BY qtype, style")]
        by_diff = [dict(r) for r in self.conn.execute(
            "SELECT difficulty, COUNT(*) AS n, AVG(score) AS acc FROM attempts GROUP BY difficulty ORDER BY difficulty")]
        by_conf = [dict(r) for r in self.conn.execute(
            "SELECT confidence, COUNT(*) AS n, AVG(score) AS acc FROM attempts WHERE confidence IS NOT NULL "
            "GROUP BY confidence ORDER BY confidence")]
        history = [{"id": r["id"], "kind": r["kind"], "title": r["title"], "completed_at": r["completed_at"],
                    "percent": json.loads(r["result_json"])["percent"] if r["result_json"] else None,
                    "total": r["total"]}
                   for r in self.conn.execute("SELECT * FROM sessions WHERE status='completed' ORDER BY id")]
        daily = [dict(r) for r in self.conn.execute(
            "SELECT answered_on AS day, COUNT(*) AS n, AVG(score) AS acc FROM attempts GROUP BY answered_on ORDER BY answered_on")]
        mistakes = [dict(r) for r in self.conn.execute(
            "SELECT question_id, objective_id, misconception, answered_on, confidence FROM attempts WHERE correct=0 "
            "ORDER BY id DESC LIMIT 50")]
        for m in mistakes:
            q = self.b.questions_by_id.get(m["question_id"])
            m["teaching_point"] = q["teaching_point"] if q else None
        return {"objectives": objectives, "by_type": by_type, "by_difficulty": by_diff, "by_confidence": by_conf,
                "history": history, "daily": daily, "mistakes": mistakes, "confusions": self.confusion_pairs(1),
                "readiness": self.readiness(), "levels": mm.LEVELS, "criteria": mm.CRITERIA,
                "domain_accuracy": self.domain_accuracy()}


def _first_try(row: dict | None) -> dict:
    """Accuracy and count over questions answered for the first time; accuracy is None with no first tries."""
    if not row or not row["n"]:
        return {"accuracy": None, "n": 0}
    return {"accuracy": round(row["acc"], 3), "n": row["n"]}


def _local_day(utc_iso: str | None) -> str:
    if not utc_iso:
        return ""
    dt = datetime.strptime(utc_iso, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    return dt.astimezone().date().isoformat()


def _clamp_time(sec: Any) -> int | None:
    try:
        v = int(sec)
    except (TypeError, ValueError, OverflowError):
        return None
    return max(0, min(v, 3600))


def _flatten_items(items: list) -> list[str]:
    out = []
    for it in items:
        if isinstance(it, str):
            out.append(it)
        else:
            kids = ", ".join(it.get("children", []))
            out.append(f"{it['name']} ({kids})" if kids else it["name"])
    return out


def _snippet(text: str, q: str, width: int = 90) -> str:
    i = text.lower().find(q)
    if i < 0:
        return text[:width]
    start = max(0, i - width // 2)
    return ("..." if start else "") + re.sub(r"\s+", " ", text[start:start + width]) + "..."

