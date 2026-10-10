# SPDX-License-Identifier: GPL-3.0-only
# Additional terms apply under GPLv3 section 7: see NOTICE.md.
"""Spaced repetition scheduling per topic.

Ladder for successive successful reviews: 1 day, 3 days, 7 days, then the previous interval
multiplied by an ease factor (about 2.3, adjusted by performance). A wrong answer resets the topic
to a review the next day and lowers its ease. Reviews are only scheduled up to two days before the
exam: a topic whose next review would fall later gets none, because the final phase re-tests the whole
syllabus through mocks and cumulative quizzes.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, timedelta

LADDER = [1, 3, 7]
EASE_DEFAULT = 2.3
EASE_MIN = 1.3
EASE_MAX = 3.0


@dataclass(frozen=True)
class SrsState:
    interval: float = 0.0
    ease: float = EASE_DEFAULT
    reps: int = 0
    due: date | None = None
    last_update: date | None = None
    lapses: int = 0


def quality(correct: bool, confidence: int | None, score: float = 1.0) -> int:
    """0 = wrong, 1 = right but guessed (or partial PBQ), 2 = right and unsure/unknown, 3 = right and sure."""
    if not correct:
        return 0
    if confidence == 1 or score < 1.0:
        return 1
    if confidence == 3:
        return 3
    return 2


def update(state: SrsState, q: int, today: date, exam_date: date | None = None) -> SrsState:
    """Return the new state after an answer of quality q on `today`."""
    if q == 0:
        new = replace(
            state,
            interval=1,
            ease=max(EASE_MIN, state.ease - 0.2),
            reps=0,
            lapses=state.lapses + (1 if state.reps > 0 else 0),
            due=today + timedelta(days=1),
            last_update=today,
        )
        return _cap(new, today, exam_date)
    if state.last_update == today and state.due is not None:
        # Only the first successful review each day advances the schedule.
        return state
    if q == 1:
        interval = max(1.0, state.interval or 1.0)
        new = replace(state, interval=interval, due=today + timedelta(days=round(interval)), last_update=today)
        return _cap(new, today, exam_date)
    reps = state.reps + 1
    if reps <= len(LADDER):
        interval = float(LADDER[reps - 1])
    else:
        interval = round(max(state.interval, LADDER[-1]) * state.ease)
    ease = min(EASE_MAX, state.ease + 0.05) if q == 3 else state.ease
    new = replace(state, interval=interval, ease=ease, reps=reps, due=today + timedelta(days=int(interval)),
                  last_update=today)
    return _cap(new, today, exam_date)


def _cap(state: SrsState, today: date, exam_date: date | None) -> SrsState:
    if exam_date is None or state.due is None:
        return state
    latest = exam_date - timedelta(days=2)
    if latest <= today:
        # Within two days of the exam nothing new is scheduled: those days are for light recall and
        # rest, not for clearing a pile of reviews that the cut-off would otherwise create.
        return replace(state, due=None)
    if state.due > latest:
        # A topic whose next review falls after the cut-off has been answered well repeatedly, so it gets
        # no separate review: the final phase re-tests the whole syllabus through mocks, cumulative quizzes
        # and remediation. Forcing these reviews in before the cut-off piled them all onto the last days.
        return replace(state, due=None)
    return state
