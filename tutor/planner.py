# SPDX-License-Identifier: GPL-3.0-only
# Additional terms apply under GPLv3 section 7: see NOTICE.md.
"""Day-by-day study plan generation and rebalancing.

Structure for a 30-day course (scaled for other lengths):
- Teaching phase: diagnostic on day 1, then every lesson exactly once, spread by estimated
  effort (scaled by diagnostic results). One lighter review/catch-up day per week. Domain
  assessments follow the last lesson of each domain; weekly cumulative quizzes on light days.
- Final phase (last 8 days): three timed mock exams, weak-area remediation, PBQ practice,
  cumulative recall and exam technique, with a light final day.

Rebalancing keeps past days as history and redistributes every incomplete lesson over the
remaining days. Lessons are never silently dropped: if they cannot fit, the plan says so and
reports the daily minutes required.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

REVIEW_MINUTES = 15
# Review time is estimated from the review ladder: a topic taught on day t comes back on days t+1, t+3,
# t+7 and about t+16 while it is answered correctly. Each review question takes roughly 1.2 minutes.
REVIEW_OFFSETS = (1, 3, 7, 16)
REVIEW_MINUTES_PER_TOPIC = 1.2
REVIEW_MINUTES_MIN, REVIEW_MINUTES_MAX = 5, 36
DAILY_QUIZ_MINUTES = 10
DIAGNOSTIC_MINUTES = 40
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


@dataclass(frozen=True)
class LessonSpec:
    id: str
    title: str
    objective_id: str
    domain_id: str
    minutes: int
    topics: int = 1


def final_phase_length(total_days: int) -> int:
    if total_days >= 24:
        return 8
    if total_days >= 14:
        return max(5, round(total_days * 0.27))
    if total_days >= 7:
        return 3
    return 1 if total_days >= 2 else 0


def _final_templates(length: int) -> list[dict[str, Any]]:
    """Templates for the final phase, earliest first."""
    full = [
        {"title": "Mock exam 1 and review", "activities": [
            ("review", "Spaced review of due topics", REVIEW_MINUTES, None),
            ("mock", "Full-length timed mock exam 1 (90 questions, 90 minutes)", 90, "full"),
            ("mock_review", "Review every incorrect and flagged answer from mock 1", 30, None)]},
        {"title": "Weak-area remediation", "activities": [
            ("review", "Spaced review of due topics", REVIEW_MINUTES, None),
            ("remediation", "Targeted practice on your weakest objectives", 60, None),
            ("contrast", "Contrast drills for concepts you confuse", 20, None)]},
        {"title": "Remediation and performance-based practice", "activities": [
            ("review", "Spaced review of due topics", REVIEW_MINUTES, None),
            ("remediation", "Targeted practice on your weakest objectives", 45, None),
            ("pbq_practice", "Performance-based question practice", 40, None)]},
        {"title": "Mock exam 2 and review", "activities": [
            ("review", "Spaced review of due topics", REVIEW_MINUTES, None),
            ("mock", "Full-length timed mock exam 2 (90 questions, 90 minutes)", 90, "full"),
            ("mock_review", "Review every incorrect and flagged answer from mock 2", 30, None)]},
        {"title": "Scenario practice and remediation", "activities": [
            ("review", "Spaced review of due topics", REVIEW_MINUTES, None),
            ("remediation", "Scenario-based practice on weak objectives", 60, None),
            ("cumulative_quiz", "Cumulative mixed quiz (25 questions)", 30, None)]},
        {"title": "Mock exam 3 and review", "activities": [
            ("review", "Spaced review of due topics", REVIEW_MINUTES, None),
            ("mock", "Full-length timed mock exam 3 (90 questions, 90 minutes)", 90, "full"),
            ("mock_review", "Review every incorrect and flagged answer from mock 3", 30, None)]},
        {"title": "Final remediation and cumulative recall", "activities": [
            ("review", "Spaced review of due topics", REVIEW_MINUTES, None),
            ("remediation", "Final pass on any objective still below Practising", 50, None),
            ("recall", "Rapid recall: acronyms, ports and key distinctions", 30, None)]},
        {"title": "Light review and exam technique", "activities": [
            ("review", "Light spaced review only", REVIEW_MINUTES, None),
            ("exam_technique", "Exam technique: timing, flagging, PBQ strategy, reading BEST/FIRST/NOT", 20, None)]},
    ]
    if length >= len(full):
        return full
    if length <= 0:
        return []
    # Keep mock 1, mock 2 and the final light day; then add remediation days from the middle.
    keep_order = [0, 7, 3, 1, 6, 4, 5, 2]
    chosen = sorted(keep_order[:length])
    return [full[i] for i in chosen]


def build_plan(
    lessons: list[LessonSpec],
    completed: set[str],
    start_date: date,
    exam_date: date,
    minutes_per_day: int,
    rest_weekday: int | None,
    today: date,
    diag_accuracy: dict[str, float] | None = None,
    diagnostic_done: bool = False,
    previous: dict[str, Any] | None = None,
    reason: str = "initial",
    domain_quizzes_done: set[str] | None = None,
) -> dict[str, Any]:
    warnings: list[str] = []
    total_days = (exam_date - start_date).days
    if total_days < 1:
        raise ValueError("The exam date must be after the start date.")
    if today >= exam_date:
        warnings.append("The exam date has passed or is today. Update the exam date to generate a new plan.")
    first_new_day = max(today, start_date)

    history = []
    if previous:
        for d in previous.get("days", []):
            if date.fromisoformat(d["date"]) < first_new_day:
                history.append({**d, "past": True})
    history_lessons = {lid for d in history for lid in d["lessons"]}

    f_len = final_phase_length(total_days)
    final_start = exam_date - timedelta(days=f_len)
    all_dates = [start_date + timedelta(days=i) for i in range(total_days)]
    new_dates = [d for d in all_dates if d >= first_new_day]
    teach_dates = [d for d in new_dates if d < final_start]
    final_dates = [d for d in new_dates if d >= final_start]

    def is_light(d: date) -> bool:
        return rest_weekday is not None and d.weekday() == rest_weekday

    learn_dates = [d for d in teach_dates if not is_light(d)]
    if teach_dates and not learn_dates:
        learn_dates = teach_dates[:]  # every remaining teaching day is a rest weekday; use them anyway

    remaining = [l for l in lessons if l.id not in completed]
    # Lessons scheduled on past days but not completed are carried forward (never dropped).
    diag_accuracy = diag_accuracy or {}

    def cost(l: LessonSpec) -> float:
        acc = diag_accuracy.get(l.objective_id)
        factor = 1.0
        if acc is not None:
            factor = 0.85 if acc >= 0.8 else (1.2 if acc <= 0.4 else 1.0)
        return l.minutes * factor

    assignments: dict[date, list[LessonSpec]] = {d: [] for d in learn_dates}
    overflow: list[LessonSpec] = []
    if remaining and learn_dates:
        # Spread lessons in proportion to each day's free capacity (the diagnostic day has less).
        def capacity(d: date) -> float:
            free = minutes_per_day - REVIEW_MINUTES - DAILY_QUIZ_MINUTES
            if not diagnostic_done and d == first_new_day:
                free -= DIAGNOSTIC_MINUTES
            return float(max(free, 15))

        caps = [capacity(d) for d in learn_dates]
        total_cap = sum(caps)
        bounds = []
        run = 0.0
        for c in caps:
            run += c
            bounds.append(run / total_cap)
        total_cost = sum(cost(l) for l in remaining)
        acc_cost = 0.0
        for l in remaining:
            mid = (acc_cost + cost(l) / 2) / total_cost
            idx = next((i for i, b in enumerate(bounds) if mid <= b), len(learn_dates) - 1)
            assignments[learn_dates[idx]].append(l)
            acc_cost += cost(l)
    elif remaining:
        overflow = remaining[:]

    # Remaining lessons that could not be placed in a teaching phase go into the final-phase days.
    final_templates = _final_templates(len(final_dates))
    final_lessons: dict[date, list[LessonSpec]] = {d: [] for d in final_dates}
    if overflow:
        targets = [d for d, t in zip(final_dates, final_templates) if not any(a[0] == "mock" for a in t["activities"])]
        targets = targets[:-1] or final_dates[:1] or []
        if not targets:
            warnings.append(f"{len(overflow)} lessons cannot be scheduled before the exam date. Move the exam date.")
        for i, l in enumerate(overflow):
            if targets:
                final_lessons[targets[i % len(targets)]].append(l)
        if targets:
            warnings.append("Some lessons had to move into the final revision phase, which reduces mock-exam "
                            "and remediation time. Consider more study time per day or a later exam date.")

    domain_last_day: dict[str, date] = {}
    for d in learn_dates:
        for l in assignments[d]:
            domain_last_day[l.domain_id] = d
    domain_quiz_day: dict[date, list[str]] = {}
    later = [d for d in teach_dates]
    for dom, last in domain_last_day.items():
        nxt = next((d for d in later if d > last), last)
        domain_quiz_day.setdefault(nxt, []).append(dom)
    # A domain whose lessons are all finished but whose assessment has not been taken still gets one.
    done_quizzes = domain_quizzes_done or set()
    all_domains = sorted({l.domain_id for l in lessons})
    remaining_domains = {l.domain_id for l in remaining}
    first_slot = teach_dates[0] if teach_dates else None
    for dom in all_domains:
        if dom in done_quizzes or dom in remaining_domains or dom in domain_last_day:
            continue
        if first_slot is not None and not previous:
            continue  # initial plan: every domain still has lessons
        if first_slot is not None:
            domain_quiz_day.setdefault(first_slot, []).append(dom)

    spec_by_id = {l.id: l for l in lessons}
    taught_on: dict[date, int] = {}
    for h in history:
        taught_on[date.fromisoformat(h["date"])] = sum(spec_by_id[i].topics for i in h["lessons"] if i in spec_by_id)
    for d, specs in list(assignments.items()) + list(final_lessons.items()):
        taught_on[d] = taught_on.get(d, 0) + sum(l.topics for l in specs)

    def expected_reviews(d: date) -> int:
        return sum(taught_on.get(d - timedelta(days=o), 0) for o in REVIEW_OFFSETS)

    days: list[dict[str, Any]] = list(history)
    required_peak = 0
    for d in new_dates:
        n = (d - start_date).days + 1
        acts: list[dict[str, Any]] = []
        lesson_ids: list[str] = []
        criteria: list[str] = []
        if d >= final_start and final_templates:
            tpl = final_templates[final_dates.index(d)]
            kind = "final"
            title = tpl["title"]
            for k, label, mins, ref in tpl["activities"]:
                acts.append({"kind": k, "label": label, "minutes": mins, "ref": ref})
            extra = final_lessons.get(d, [])
            for l in extra:
                acts.insert(0, {"kind": "lesson", "label": f"Catch-up lesson {l.id}: {l.title}",
                                "minutes": round(cost(l)), "ref": l.id})
                lesson_ids.append(l.id)
            if any(a["kind"] == "mock" for a in acts):
                criteria.append("Complete the timed mock exam and review every incorrect answer")
            if any(a["kind"] in ("remediation", "pbq_practice", "cumulative_quiz") for a in acts):
                criteria.append("Complete the targeted practice session")
        else:
            light = is_light(d) and d not in assignments
            kind = "light" if light else "learn"
            if not diagnostic_done and d == first_new_day:
                acts.append({"kind": "diagnostic", "label": "Diagnostic assessment (35 questions, untimed)",
                             "minutes": DIAGNOSTIC_MINUTES, "ref": None})
                criteria.append("Complete the diagnostic assessment")
            acts.append({"kind": "review", "label": "Spaced review of due topics", "minutes": REVIEW_MINUTES,
                         "ref": None})
            criteria.append("Clear all reviews due today")
            for l in assignments.get(d, []):
                acts.append({"kind": "lesson", "label": f"Lesson {l.id}: {l.title}", "minutes": round(cost(l)),
                             "ref": l.id})
                lesson_ids.append(l.id)
            if lesson_ids:
                criteria.append("Complete each lesson including its knowledge check and short test")
            for dom in domain_quiz_day.get(d, []):
                acts.append({"kind": "domain_quiz", "label": f"Domain {dom} assessment (20 questions)",
                             "minutes": 25, "ref": dom})
                criteria.append(f"Complete the Domain {dom} assessment")
            if light:
                title = "Lighter day: review, catch-up and cumulative quiz"
                acts.append({"kind": "cumulative_quiz", "label": "Cumulative mixed quiz (20 questions)",
                             "minutes": 25, "ref": None})
                acts.append({"kind": "catch_up", "label": "Catch up on anything unfinished", "minutes": 20,
                             "ref": None})
                criteria.append("Complete the cumulative quiz")
            else:
                title = ", ".join(sorted({l.objective_id for l in assignments.get(d, [])},
                                         key=lambda x: tuple(map(int, x.split("."))))) or "Review and practice"
                if lesson_ids:
                    title = "Objectives " + title
                acts.append({"kind": "daily_quiz", "label": "End-of-day mixed quiz (10 questions)",
                             "minutes": DAILY_QUIZ_MINUTES, "ref": None})
                criteria.append("Finish the end-of-day quiz")
        for a in acts:
            if a["kind"] == "review":
                due = expected_reviews(d)
                a["minutes"] = max(REVIEW_MINUTES_MIN, min(REVIEW_MINUTES_MAX, round(due * REVIEW_MINUTES_PER_TOPIC)))
                if due:
                    a["label"] = f"{a['label']} (about {due} topic(s))"
        est = sum(a["minutes"] for a in acts)
        required_peak = max(required_peak, est)
        day_warnings = []
        if est > minutes_per_day + 10:
            day_warnings.append(f"Planned work is about {est} minutes, above your {minutes_per_day}-minute target.")
        objectives = sorted({l.objective_id for l in assignments.get(d, []) + final_lessons.get(d, [])},
                            key=lambda x: tuple(map(int, x.split("."))))
        days.append({
            "day": n,
            "date": d.isoformat(),
            "weekday": WEEKDAYS[d.weekday()],
            "type": kind,
            "title": title,
            "lessons": lesson_ids,
            "objectives": objectives,
            "domains": sorted({o.split(".")[0] for o in objectives}),
            "activities": acts,
            "est_minutes": est,
            "completion_criteria": criteria,
            "warnings": day_warnings,
            "past": False,
        })

    scheduled = history_lessons | {lid for d in days for lid in d["lessons"]}
    missing = [l.id for l in lessons if l.id not in scheduled and l.id not in completed]
    if missing:
        warnings.append(f"Unscheduled lessons: {', '.join(missing)}")
    teach_loads = [d["est_minutes"] for d in days if not d.get("past") and d["type"] == "learn"]
    avg_teach = round(sum(teach_loads) / len(teach_loads)) if teach_loads else 0
    if required_peak > minutes_per_day + 10:
        warnings.append(f"Teaching days average about {avg_teach} minutes (busiest {required_peak}) against your "
                        f"target of {minutes_per_day}. Lighter days and the final phase are within target. "
                        "Consider a little more daily time, a later exam date, or let the diagnostic shorten "
                        "objectives you already know.")
    return {
        "generated_at": today.isoformat(),
        "reason": reason,
        "start_date": start_date.isoformat(),
        "exam_date": exam_date.isoformat(),
        "minutes_per_day": minutes_per_day,
        "rest_weekday": rest_weekday,
        "total_days": total_days,
        "final_phase_start_day": (final_start - start_date).days + 1,
        "days": days,
        "warnings": warnings,
        "required_minutes_peak": required_peak,
    }
