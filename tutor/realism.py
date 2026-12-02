# SPDX-License-Identifier: GPL-3.0-only
# Additional terms apply under GPLv3 section 7: see NOTICE.md.
"""Checks that a question reads like the real exam rather than giving itself away.

Everything here produces warnings for the author, never errors: each check is a heuristic, and a
flagged question may be fine. The targets come from the exam realism standard in
docs/content-schema.md.
"""
from __future__ import annotations

import re
from collections import Counter

# Words too common in this subject to count as a clue when they appear in both stem and answer.
STOPWORDS = set("""
a an the of to and or for in on with by is are be as at from that this which its it their into using use
used not no can will would should could may might must has have had was were been being than then also
only each every any all some more most less least best first next what when where who why how does do
company organisation organization team staff employee employees user users system systems network networks
security data information access device devices server servers service services application applications
following option answer scenario choose select two three
risk control work customer customers message period page
""".split())

WORD = re.compile(r"[a-z0-9]+")
TAG = re.compile(r"<[^>]+>")

# Target share of each difficulty level, from the realism standard.
DIFFICULTY_TARGET = {1: 0.15, 2: 0.45, 3: 0.40}
# Mock-only reserve per domain for 4 full mocks with no repeated question (the mock draw times 4).
MOCK_RESERVE_TARGET = {"1": 44, "2": 80, "3": 64, "4": 100, "5": 72}
MOCK_RESERVE_PBQS = 16
MIN_VARIANTS = 3


def stem_word(word: str) -> str:
    """Crude stemming so that 'encrypts', 'encrypting' and 'encrypt' match."""
    for suffix in ("ing", "es", "s"):
        if len(word) > len(suffix) + 3 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def words(text: str) -> set[str]:
    return {stem_word(w) for w in WORD.findall(TAG.sub(" ", text).lower()) if w not in STOPWORDS and len(w) > 2}


def clue_echo(q: dict) -> set[str]:
    """Stem words that appear in a correct option and in no wrong option.

    A word that two or more options share is not a clue, so it is ignored. Acronym echoes (MFA in the
    stem, multifactor in the answer) are not caught here; the checker looks for those by reading.
    """
    if q.get("type") not in ("single", "multi"):
        return set()
    stem = words(q["stem"])
    per_option = [words(o["text"]) for o in q["options"]]
    counts = Counter(w for ws in per_option for w in ws)
    correct_words = set().union(*(ws for ws, o in zip(per_option, q["options"]) if o["correct"]))
    wrong_words = set().union(*(ws for ws, o in zip(per_option, q["options"]) if not o["correct"]))
    return {w for w in correct_words & stem if w not in wrong_words and counts[w] == 1}


def stem_length(q: dict) -> int:
    return len(WORD.findall(TAG.sub(" ", q["stem"])))


def length_band(n: int) -> str:
    return "short" if n <= 30 else "medium" if n <= 60 else "long"


def long_correct_option(q: dict) -> bool:
    """The correct option is more than twice as long as the average wrong option."""
    if q.get("type") != "single":
        return False
    right = [len(o["text"]) for o in q["options"] if o["correct"]]
    wrong = [len(o["text"]) for o in q["options"] if not o["correct"]]
    return bool(right and wrong) and right[0] > 2 * (sum(wrong) / len(wrong))


def item_warnings(q: dict) -> list[str]:
    out = []
    echo = clue_echo(q)
    if echo:
        out.append(f"clue echo: the stem and only the correct option share {', '.join(sorted(echo))}")
    if long_correct_option(q):
        out.append("the correct option is more than twice the length of the average wrong option")
    return out


def objective_summary(qs: list[dict]) -> list[str]:
    """Warnings about the mix of an objective's active questions against the realism standard."""
    if not qs:
        return []
    out = []
    n = len(qs)
    diffs = Counter(q["difficulty"] for q in qs)
    if diffs[3] / n < DIFFICULTY_TARGET[3] - 0.10:
        out.append(f"only {diffs[3] / n:.0%} at difficulty 3 (target about {DIFFICULTY_TARGET[3]:.0%})")
    if diffs[1] / n > DIFFICULTY_TARGET[1] + 0.10:
        out.append(f"{diffs[1] / n:.0%} at difficulty 1 (target about {DIFFICULTY_TARGET[1]:.0%})")
    mcq = [q for q in qs if q["type"] in ("single", "multi")]
    if len(mcq) >= 10 and sum(q["type"] == "multi" for q in mcq) / len(mcq) < 0.05:
        out.append("fewer than 5% multi-select questions (target about 10%)")
    pbqs = [q for q in qs if q["type"].startswith("pbq")]
    if len(pbqs) < 2:
        out.append(f"{len(pbqs)} PBQ(s); at least 2 expected")
    concepts = Counter(q["concept"] for q in qs)
    thin = sum(1 for c in concepts.values() if c < MIN_VARIANTS)
    if thin:
        out.append(f"{thin} of {len(concepts)} concepts have fewer than {MIN_VARIANTS} variants")
    return out


def length_mix(qs: list[dict]) -> dict[str, float]:
    mcq = [q for q in qs if q["type"] in ("single", "multi")]
    if not mcq:
        return {}
    bands = Counter(length_band(stem_length(q)) for q in mcq)
    return {b: round(bands[b] / len(mcq), 2) for b in ("short", "medium", "long")}


MAX_MATCH_SHARE = 0.5


def pbq_mix(qs: list[dict]) -> list[str]:
    """Warn when matching tasks make up more than half of all PBQs, which drills recognition over doing."""
    pbqs = [q for q in qs if q["type"].startswith("pbq")]
    matching = sum(q["type"] == "pbq_match" for q in pbqs)
    if pbqs and matching / len(pbqs) > MAX_MATCH_SHARE:
        return [f"{matching} of {len(pbqs)} PBQs are matching tasks ({matching / len(pbqs):.0%}); "
                f"keep it to {MAX_MATCH_SHARE:.0%} or less"]
    return []


def mock_reserve(qs: list[dict]) -> dict[str, tuple[int, int]]:
    """Mock-only questions held per domain against the target, plus PBQs under key 'pbq'."""
    held = Counter(q["objective_id"][0] for q in qs if q.get("mock_only") and not q["type"].startswith("pbq"))
    out = {d: (held[d], target) for d, target in MOCK_RESERVE_TARGET.items()}
    out["pbq"] = (sum(1 for q in qs if q.get("mock_only") and q["type"].startswith("pbq")), MOCK_RESERVE_PBQS)
    return out
