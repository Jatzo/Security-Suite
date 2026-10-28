# SPDX-License-Identifier: GPL-3.0-only
# Additional terms apply under GPLv3 section 7: see NOTICE.md.
"""Evidence-based readiness estimate.

This is NOT a prediction of a CompTIA scaled score and never a guarantee. It summarises the
evidence the learner has produced: coverage of objectives, accuracy per domain, accuracy on hard
questions, retention on spaced reviews and timed mock performance. Thresholds are this
application's conservative heuristics.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .mastery import LEVELS, PRACTISING

DISCLAIMER = ("Practice percentages are not CompTIA scaled scores (the real exam reports 100 to 900 with 750 "
              "required). No practice result guarantees a pass. This estimate uses this application's own "
              "conservative thresholds.")

BANDS = [
    ("insufficient", "Not enough evidence yet"),
    ("not_ready", "Not ready yet"),
    ("building", "Building towards readiness"),
    ("approaching", "Approaching readiness"),
    ("strong", "Strong evidence of readiness"),
]


@dataclass
class ReadinessInput:
    total_attempts: int
    domain_accuracy: dict[str, float | None]  # recent non-diagnostic accuracy per domain
    domain_weights: dict[str, int]
    topic_levels: dict[str, int]
    topic_domain: dict[str, str]
    objective_levels: dict[str, int]
    hard_accuracy: float | None  # difficulty-3 accuracy (recent)
    retention_accuracy: float | None  # accuracy on answers given 3+ days after the previous attempt
    mock_scores: list[float]  # percentages, oldest first, full-length timed mocks only
    mock_domain_scores: list[dict[str, float]] = field(default_factory=list)
    # Measures that had too few first attempts and fell back to all attempts, repeats included.
    repeat_heavy: list[str] = field(default_factory=list)


def estimate(inp: ReadinessInput) -> dict:
    n_topics = len(inp.topic_levels) or 1
    weighted_cov = 0.0
    weight_total = 0.0
    for t, lvl in inp.topic_levels.items():
        w = inp.domain_weights.get(inp.topic_domain.get(t, ""), 15)
        weight_total += w
        if lvl >= PRACTISING:
            weighted_cov += w
    coverage = weighted_cov / weight_total if weight_total else 0.0
    weak_objectives = sorted([o for o, l in inp.objective_levels.items() if l < PRACTISING],
                             key=lambda x: tuple(map(int, x.split("."))))
    known_domains = {d: a for d, a in inp.domain_accuracy.items() if a is not None}
    min_domain = min(known_domains.values()) if len(known_domains) == len(inp.domain_weights) else None
    latest_mocks = inp.mock_scores[-2:]

    reasons: list[str] = []
    band = "insufficient"
    if inp.total_attempts < 150 or not inp.mock_scores:
        reasons.append(f"{inp.total_attempts} question(s) answered so far; at least 150 answers and one full "
                       "timed mock are needed before an estimate is meaningful.")
    else:
        band = "not_ready"
        if (min_domain is not None and min_domain >= 0.70 and coverage >= 0.70 and inp.mock_scores[-1] >= 0.72):
            band = "building"
        if (min_domain is not None and min_domain >= 0.75 and coverage >= 0.85 and inp.mock_scores[-1] >= 0.80
                and (inp.retention_accuracy or 0) >= 0.75):
            band = "approaching"
        if (len(latest_mocks) == 2 and min(latest_mocks) >= 0.85 and min_domain is not None and min_domain >= 0.80
                and coverage >= 0.90 and (inp.retention_accuracy or 0) >= 0.80
                and (inp.hard_accuracy or 0) >= 0.70 and not weak_objectives):
            band = "strong"
        if min_domain is not None and min_domain < 0.70:
            weakest = min(known_domains, key=known_domains.get)
            reasons.append(f"Domain {weakest} accuracy is {known_domains[weakest]:.0%}, below 70%.")
        if coverage < 0.85:
            reasons.append(f"{coverage:.0%} of the syllabus (weighted by domain) is at Practising or better.")
        if inp.mock_scores and inp.mock_scores[-1] < 0.85:
            reasons.append(f"Latest full mock: {inp.mock_scores[-1]:.0%} (practice percentage).")
        if inp.retention_accuracy is not None and inp.retention_accuracy < 0.80:
            reasons.append(f"Retention on spaced reviews is {inp.retention_accuracy:.0%}.")
    if inp.repeat_heavy:
        reasons.append("Mostly repeated questions, so likely higher than on new ones: "
                       + ", ".join(inp.repeat_heavy) + ".")
    if weak_objectives:
        reasons.append(f"{len(weak_objectives)} objectives remain below Practising: {', '.join(weak_objectives[:12])}"
                       + ("..." if len(weak_objectives) > 12 else ""))
    label = dict(BANDS)[band]
    return {
        "band": band,
        "label": label,
        "coverage_practising": round(coverage, 3),
        "domain_accuracy": {d: (round(a, 3) if a is not None else None) for d, a in inp.domain_accuracy.items()},
        "hard_accuracy": None if inp.hard_accuracy is None else round(inp.hard_accuracy, 3),
        "retention_accuracy": None if inp.retention_accuracy is None else round(inp.retention_accuracy, 3),
        "mock_scores": [round(s, 3) for s in inp.mock_scores],
        "repeat_heavy": inp.repeat_heavy,
        "weak_objectives": weak_objectives,
        "reasons": reasons,
        "disclaimer": DISCLAIMER,
        "levels": LEVELS,
        "topics_total": n_topics,
    }
