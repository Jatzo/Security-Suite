# SPDX-License-Identifier: GPL-3.0-only
# Additional terms apply under GPLv3 section 7: see NOTICE.md.
"""Mastery estimation per official sub-objective (topic).

Levels are earned only from evidence (answers), never from reading a lesson alone; reading a
lesson can at most move a topic to "Introduced". The criteria are deliberately explicit so the
learner can see why a topic sits at a level. They are this application's own heuristics, not
CompTIA figures.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

LEVELS = ["Not started", "Introduced", "Developing", "Practising", "Proficient", "Exam ready"]

NOT_STARTED, INTRODUCED, DEVELOPING, PRACTISING, PROFICIENT, EXAM_READY = range(6)

RECENT_WINDOW = 8
STALE_DAYS = 21  # Proficient or above with no practice for this long is treated as Practising

CRITERIA = {
    INTRODUCED: "Lesson opened or at least one question answered.",
    DEVELOPING: "At least 2 questions answered and recent accuracy of 50% or more.",
    PRACTISING: "At least 3 questions answered, recent accuracy of 70% or more, including a correct "
                "answer at difficulty 2 or above.",
    PROFICIENT: "At least 4 questions answered, recent accuracy of 80% or more, correct answers on 2 or more "
                "different days, and a correct answer after a gap of 3 or more days (retention).",
    EXAM_READY: "At least 5 questions answered, recent accuracy of 85% or more, correct answers on 3 or more "
                "days spanning a week, a correct answer at difficulty 3 or under timed conditions, the last "
                "2 answers correct, and practice within the last 21 days.",
}


@dataclass(frozen=True)
class AttemptEvidence:
    """One answer, reduced to what mastery needs. `score` is 0..1 (partial credit for PBQs)."""
    day: date
    score: float
    correct: bool
    difficulty: int
    confidence: int | None = None  # 1 guess, 2 unsure, 3 sure
    timed: bool = False

    @property
    def effective(self) -> float:
        # A correct guess is weak evidence of knowledge.
        if self.correct and self.confidence == 1:
            return min(self.score, 0.5)
        return self.score

    @property
    def solid(self) -> bool:
        return self.correct and self.confidence != 1


@dataclass
class MasteryResult:
    level: int
    evidence: dict = field(default_factory=dict)

    @property
    def label(self) -> str:
        return LEVELS[self.level]


def compute_level(attempts: list[AttemptEvidence], lesson_seen: bool, today: date) -> MasteryResult:
    """Compute a topic's level from its full answer history (oldest first)."""
    n = len(attempts)
    if n == 0:
        return MasteryResult(INTRODUCED if lesson_seen else NOT_STARTED, {"attempts": 0})
    recent = attempts[-RECENT_WINDOW:]
    acc = sum(a.effective for a in recent) / len(recent)
    solid_days = sorted({a.day for a in attempts if a.solid})
    span = (solid_days[-1] - solid_days[0]).days if solid_days else 0
    d2_correct = any(a.solid and a.difficulty >= 2 for a in attempts)
    hard_or_timed = any(a.solid and (a.difficulty >= 3 or a.timed) for a in attempts)
    retention = _has_spaced_success(attempts)
    last2 = len(attempts) >= 2 and all(a.correct for a in attempts[-2:])
    days_since = (today - attempts[-1].day).days

    level = INTRODUCED
    if n >= 2 and acc >= 0.5:
        level = DEVELOPING
    if level == DEVELOPING and n >= 3 and acc >= 0.7 and d2_correct:
        level = PRACTISING
    if level == PRACTISING and n >= 4 and acc >= 0.8 and len(solid_days) >= 2 and retention:
        level = PROFICIENT
    if (level == PROFICIENT and n >= 5 and acc >= 0.85 and len(solid_days) >= 3 and span >= 7
            and hard_or_timed and last2 and days_since <= STALE_DAYS):
        level = EXAM_READY
    stale = level >= PROFICIENT and days_since > STALE_DAYS
    if stale:
        level = PRACTISING
    return MasteryResult(level, {
        "attempts": n,
        "recent_accuracy": round(acc, 3),
        "solid_days": len(solid_days),
        "span_days": span,
        "difficulty2_correct": d2_correct,
        "hard_or_timed_correct": hard_or_timed,
        "retention_success": retention,
        "last_two_correct": last2,
        "days_since_last": days_since,
        "stale": stale,
    })


def _has_spaced_success(attempts: list[AttemptEvidence]) -> bool:
    """True if some solid correct answer came 3+ days after the previous answer on the topic."""
    for prev, cur in zip(attempts, attempts[1:]):
        if cur.solid and (cur.day - prev.day).days >= 3:
            return True
    return False


def apply_lapse(new_level: int, old_level: int, last_correct: bool) -> int:
    """A wrong answer on a topic that was Practising or better always lowers it by at least one level."""
    if not last_correct and old_level >= PRACTISING:
        return min(new_level, old_level - 1)
    return new_level


def objective_level(topic_levels: list[int]) -> int:
    """Highest level L such that at least 75% of the objective's topics are at L or above."""
    if not topic_levels:
        return NOT_STARTED
    best = NOT_STARTED
    for lvl in range(1, len(LEVELS)):
        share = sum(1 for t in topic_levels if t >= lvl) / len(topic_levels)
        if share >= 0.75:
            best = lvl
    return best
