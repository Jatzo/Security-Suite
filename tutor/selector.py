# SPDX-License-Identifier: GPL-3.0-only
# Additional terms apply under GPLv3 section 7: see NOTICE.md.
"""Adaptive question selection."""
from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date

from .mastery import DEVELOPING, EXAM_READY, INTRODUCED, PRACTISING, PROFICIENT

DOMAIN_MOCK_COUNTS = {"1": 11, "2": 20, "3": 16, "4": 25, "5": 18}  # 90 questions by official weighting
UNSEEN_BONUS = 4.0
CONCEPT_UNSEEN_BONUS = 2.0


@dataclass(frozen=True)
class QuestionHistory:
    times: int
    last_day: date
    last_correct: bool


def target_difficulty(level: int) -> int:
    if level <= INTRODUCED:
        return 1
    if level <= PRACTISING:
        return 2
    return 3


def score_question(q: dict, hist: QuestionHistory | None, topic_levels: dict[str, int], today: date,
                   rng: random.Random, desired_difficulty: int | None = None,
                   concept_times: int | None = None) -> float:
    levels = [topic_levels.get(t, 0) for t in q["topics"]]
    lvl = min(levels) if levels else 0
    want = desired_difficulty or target_difficulty(lvl)
    s = 0.0
    if concept_times is not None:
        s += CONCEPT_UNSEEN_BONUS if concept_times == 0 else -0.25 * min(concept_times, 4)
    if hist is None:
        s += UNSEEN_BONUS
    else:
        age = (today - hist.last_day).days
        if age < 2:
            s -= 8.0
        elif age < 5:
            s -= 3.0 if hist.last_correct else 1.0
        elif not hist.last_correct:
            s += 1.0
        s -= 0.5 * min(hist.times, 4)
    s -= 0.8 * abs(q["difficulty"] - want)
    s += 0.3 * (EXAM_READY - lvl)
    s += rng.random() * 0.6
    return s


def choose(questions: list[dict], history: dict[str, QuestionHistory], topic_levels: dict[str, int], today: date,
           n: int, rng: random.Random, topics: set[str] | None = None, objectives: set[str] | None = None,
           domains: set[str] | None = None, exclude: set[str] | None = None, types: set[str] | None = None,
           desired_difficulty: int | None = None, topic_weights: dict[str, float] | None = None,
           concept_history: dict[str, int] | None = None) -> list[str]:
    """Pick up to n question ids, spread across the matching topics.

    A concept appears at most once in a set unless the pool is too small to fill it, and concepts the
    learner has never answered score higher (concept_history maps concept to times answered).
    """
    exclude = exclude or set()
    pool = []
    for q in questions:
        if q["id"] in exclude:
            continue
        if types and q["type"] not in types:
            continue
        if topics and not topics.intersection(q["topics"]):
            continue
        if objectives and q["objective_id"] not in objectives:
            continue
        if domains and q["objective_id"].split(".")[0] not in domains:
            continue
        pool.append(q)
    if not pool:
        return []
    scored = []
    for q in pool:
        ct = None if concept_history is None else concept_history.get(q["concept"], 0)
        s = score_question(q, history.get(q["id"]), topic_levels, today, rng, desired_difficulty, ct)
        if topic_weights:
            s += max(topic_weights.get(t, 0.0) for t in q["topics"])
        scored.append((s, q))
    scored.sort(key=lambda x: x[0], reverse=True)

    # Round-robin by primary topic so a quiz covers breadth rather than many items on one topic.
    buckets: dict[str, list[dict]] = {}
    order: list[str] = []
    for _, q in scored:
        key = q["topics"][0]
        if key not in buckets:
            buckets[key] = []
            order.append(key)
        buckets[key].append(q)
    picked: list[dict] = []
    concepts: set[str] = set()
    progress = True
    while len(picked) < n and progress:
        progress = False
        for key in order:
            if len(picked) >= n:
                break
            for i, q in enumerate(buckets[key]):
                if q["concept"] not in concepts:
                    picked.append(buckets[key].pop(i))
                    concepts.add(q["concept"])
                    progress = True
                    break
    # Pool ran short of distinct concepts: top up with repeats, best score first.
    for key in order:
        while buckets[key] and len(picked) < n:
            picked.append(buckets[key].pop(0))
    return [q["id"] for q in _spread_concepts(picked)]


def _spread_concepts(items: list[dict]) -> list[dict]:
    """Reorder so the same concept never appears twice in a row where avoidable."""
    out: list[dict] = []
    rest = items[:]
    while rest:
        for i, q in enumerate(rest):
            if not out or q["concept"] != out[-1]["concept"]:
                out.append(rest.pop(i))
                break
        else:
            out.append(rest.pop(0))
    return out


def diagnostic_set(questions: list[dict], objectives: list[str], rng: random.Random) -> list[str]:
    """One medium question per objective plus extras for the heaviest domains (35 total)."""
    extras = {"4": 3, "2": 2, "5": 1, "3": 1}
    chosen: list[str] = []
    by_obj: dict[str, list[dict]] = {}
    for q in questions:
        if q["type"] in ("single", "multi"):
            by_obj.setdefault(q["objective_id"], []).append(q)
    for oid in objectives:
        cands = by_obj.get(oid, [])
        if not cands:
            continue
        cands = sorted(cands, key=lambda q: (abs(q["difficulty"] - 2), rng.random()))
        chosen.append(cands[0]["id"])
    for dom, k in extras.items():
        cands = [q for oid in objectives if oid.startswith(dom + ".") for q in by_obj.get(oid, [])
                 if q["id"] not in chosen and q["difficulty"] == 2]
        rng.shuffle(cands)
        chosen.extend(q["id"] for q in cands[:k])
    rng.shuffle(chosen)
    return chosen


MATCH_TYPE = "pbq_match"


def _mock_pbqs(pbqs: list[dict], count: int) -> list[dict]:
    """Pick `count` PBQs from a freshness-sorted list, spreading domains and task types.

    The pool is mostly matching tasks, so a plain freshest-first pick would give a mock of matching tasks.
    Each pass relaxes one rule, in this order: new domain and new type; new type; new domain with at most one
    matching task; at most one matching task; anything. Variety of task type comes before spread of domain."""
    passes = (
        lambda q, doms, types, n_match: q["objective_id"][0] not in doms and q["type"] not in types,
        lambda q, doms, types, n_match: q["type"] not in types,
        lambda q, doms, types, n_match: q["objective_id"][0] not in doms and (q["type"] != MATCH_TYPE or n_match < 1),
        lambda q, doms, types, n_match: q["type"] != MATCH_TYPE or n_match < 1,
        lambda q, doms, types, n_match: True,
    )
    chosen: list[dict] = []
    for allowed in passes:
        for q in pbqs:
            if len(chosen) >= count:
                return chosen
            if q in chosen:
                continue
            doms = {c["objective_id"][0] for c in chosen}
            types = {c["type"] for c in chosen}
            if allowed(q, doms, types, sum(c["type"] == MATCH_TYPE for c in chosen)):
                chosen.append(q)
    return chosen


def mock_set(questions: list[dict], history: dict[str, QuestionHistory], today: date, rng: random.Random,
             total: int = 90, pbq_count: int = 4, concept_history: dict[str, int] | None = None) -> list[str]:
    """Domain-weighted mock exam, PBQs first.

    Order of preference: unseen mock-only questions, then other unseen questions, then the least
    recently seen. Mock-only questions never appear in practice, so they are the honest test.
    Concepts the learner has not answered rank ahead of familiar ones, and a concept is not repeated
    within one mock unless a domain's pool is too small to fill its share.
    """
    scale = total / 90
    counts = {d: max(1, round(c * scale)) for d, c in DOMAIN_MOCK_COUNTS.items()}
    diff = total - sum(counts.values())
    counts["4"] += diff

    def freshness(q: dict) -> float:
        h = history.get(q["id"])
        if h is None:
            base = -1.0 if q.get("mock_only") else 0.0
        else:
            base = 1.0 + min(h.times, 5) - min((today - h.last_day).days, 30) / 30
        if concept_history is not None:
            ct = concept_history.get(q.get("concept"), 0)
            base += -0.6 if ct == 0 else 0.1 * min(ct, 5)
        return base + rng.random() * 0.5

    pbqs = [q for q in questions if q["type"].startswith("pbq")]
    pbqs.sort(key=freshness)
    chosen_pbq = _mock_pbqs(pbqs, pbq_count)
    picked = [q["id"] for q in chosen_pbq]
    used: set[str] = {q["concept"] for q in chosen_pbq if q.get("concept")}
    for q in chosen_pbq:
        counts[q["objective_id"][0]] -= 1
    for dom, k in counts.items():
        cands = [q for q in questions if q["objective_id"].startswith(dom + ".") and q["type"] in ("single", "multi")]
        cands.sort(key=freshness)
        # Keep breadth: one per objective first, then fill.
        by_obj: dict[str, list[dict]] = {}
        for q in cands:
            by_obj.setdefault(q["objective_id"], []).append(q)
        sel: list[dict] = []
        progress = True
        while len(sel) < k and progress:
            progress = False
            for oid in sorted(by_obj):
                if len(sel) >= k:
                    break
                for i, q in enumerate(by_obj[oid]):
                    if q["concept"] not in used:
                        sel.append(by_obj[oid].pop(i))
                        used.add(q["concept"])
                        progress = True
                        break
        # Pool ran short of distinct concepts: top up with repeats, freshest first.
        while len(sel) < k and any(by_obj.values()):
            for oid in sorted(by_obj):
                if by_obj[oid] and len(sel) < k:
                    sel.append(by_obj[oid].pop(0))
        picked.extend(q["id"] for q in sel)
    head, tail = picked[:len(chosen_pbq)], picked[len(chosen_pbq):]
    rng.shuffle(tail)
    return head + tail


def follow_up(question: dict, questions: list[dict], history: dict[str, QuestionHistory], exclude: set[str],
              rng: random.Random) -> str | None:
    """A fresh question testing the same principle in a different context."""
    def ok(q: dict) -> bool:
        return q["id"] != question["id"] and q["id"] not in exclude and q["type"] in ("single", "multi")

    same_concept = [q for q in questions if ok(q) and q["concept"] == question["concept"]]
    same_topic = [q for q in questions if ok(q) and set(q["topics"]) & set(question["topics"])]
    for group in (same_concept, same_topic):
        unseen = [q for q in group if q["id"] not in history]
        if unseen:
            return rng.choice(unseen)["id"]
    for group in (same_concept, same_topic):
        if group:
            group = sorted(group, key=lambda q: history[q["id"]].last_day if q["id"] in history else date.min)
            return group[0]["id"]
    return None


def weakness_weights(topic_levels: dict[str, int], topic_domain_weight: dict[str, int],
                     confusion_topics: set[str], overdue: set[str]) -> dict[str, float]:
    """Priority used for remediation: weak + heavily weighted + confused + overdue topics first."""
    weights = {}
    for t, lvl in topic_levels.items():
        gap = max(0, PROFICIENT - lvl)
        w = gap * (topic_domain_weight.get(t, 15) / 15)
        if t in confusion_topics:
            w += 1.5
        if t in overdue:
            w += 1.0
        if lvl == DEVELOPING:
            w += 0.5
        weights[t] = w
    return weights
