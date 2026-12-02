# SPDX-License-Identifier: GPL-3.0-only
# Additional terms apply under GPLv3 section 7: see NOTICE.md.
"""Validate all curriculum content and print a coverage summary.

Usage:
    python scripts/validate_content.py                 # everything
    python scripts/validate_content.py --objective 1.1 # only report problems for one objective
    python scripts/validate_content.py --coverage      # also print per-topic coverage table
    python scripts/validate_content.py --write-report  # write docs/coverage-report.md
    python scripts/validate_content.py --realism       # list every realism warning, item by item

Realism checks (tutor/realism.py) are warnings only. With --objective they are listed item by item.

Exit code 1 if any errors are found.
"""
from __future__ import annotations

import argparse
import collections
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tutor import realism  # noqa: E402
from tutor.content import coverage_matrix, load_all  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--objective", help="filter messages to one objective id, for example 2.4")
    ap.add_argument("--coverage", action="store_true")
    ap.add_argument("--write-report", action="store_true")
    ap.add_argument("--realism", action="store_true", help="list realism warnings for every question")
    args = ap.parse_args()

    bundle = load_all()
    rep = bundle.report

    def relevant(msg: str) -> bool:
        if not args.objective:
            return True
        o = args.objective
        return (f"/{o}" in msg or f"L{o}" in msg or f"({o}-" in msg or f"topic {o}." in msg
                or f"questions/{o}.json" in msg or f"lessons/L{o}" in msg)

    errors = [e for e in rep.errors if relevant(e)]
    warnings = [w for w in rep.warnings if relevant(w)]
    for e in errors:
        print("ERROR  ", e)
    for w in warnings:
        print("WARN   ", w)

    qs = bundle.questions
    if args.objective:
        qs = [q for q in qs if q["objective_id"] == args.objective]
    lessons = [l for l in bundle.lessons if not args.objective or l["objective_id"] == args.objective]
    print(f"\nlessons loaded: {len(lessons)}   questions loaded: {len(qs)}")
    if qs:
        types = collections.Counter(q["type"] for q in qs)
        styles = collections.Counter(q["style"] for q in qs)
        diffs = collections.Counter(q["difficulty"] for q in qs)
        print("types:", dict(types))
        print("styles:", dict(styles))
        print("difficulty:", dict(sorted(diffs.items())))
        singles = [q for q in qs if q["type"] == "single"]
        if singles:
            pos = collections.Counter(next(o["key"] for o in q["options"] if o["correct"]) for q in singles)
            print("correct-answer position (single):", dict(sorted(pos.items())))
            top = max(pos.values()) / len(singles)
            if len(singles) >= 12 and top > 0.4:
                print("ERROR   answer positions are unbalanced; more than 40% share one letter")
                errors.append("unbalanced answer positions")
            longest = 0
            for q in singles:
                lens = [len(o["text"]) for o in q["options"]]
                ci = [o["correct"] for o in q["options"]].index(True)
                if lens[ci] == max(lens) and lens.count(max(lens)) == 1:
                    longest += 1
            print(f"correct option is uniquely the longest: {longest}/{len(singles)}")
            if len(singles) >= 8 and longest / len(singles) > 0.35:
                print("WARN    the correct option is too often the longest; learners could guess by length")
        scenario_like = sum(1 for q in qs if q["style"] in ("scenario", "best", "first", "negative", "pbq"))
        print(f"scenario-style share: {scenario_like / len(qs):.0%}")
        print_realism(bundle, qs, item_by_item=bool(args.objective or args.realism))

    rows = coverage_matrix(bundle)
    if args.objective:
        rows = [r for r in rows if r["objective_id"] == args.objective]
    if args.coverage:
        print("\ntopic                                   lessons        qs  guide")
        for r in rows:
            print(f"{r['topic_id']:<40}{','.join(r['lessons']) or '-':<15}{r['question_count']:>3}  "
                  f"{r['guide_coverage']} {r['guide_pages']}")
    gaps = [r for r in rows if r["status"] != "covered"]
    print(f"\ntopics: {len(rows)}  covered: {len(rows) - len(gaps)}  gaps/thin: {len(gaps)}")

    if args.write_report:
        write_report(bundle)
    return 1 if errors else 0


def print_realism(bundle, qs: list[dict], item_by_item: bool) -> None:
    print("\nrealism (warnings only):")
    print("stem length mix (single and multi):", realism.length_mix(qs), "target about short 0.40, medium 0.45, long 0.15")
    flagged = [(q, w) for q in qs for w in realism.item_warnings(q)]
    print(f"items with a realism warning: {len({q['id'] for q, _ in flagged})}/{len(qs)}")
    if item_by_item:
        for q, w in flagged:
            print(f"REALISM  {q['id']}: {w}")
    by_objective: dict[str, list[dict]] = collections.defaultdict(list)
    for q in qs:
        by_objective[q["objective_id"]].append(q)
    for oid in sorted(by_objective, key=lambda o: tuple(map(int, o.split(".")))):
        for w in realism.objective_summary(by_objective[oid]):
            print(f"REALISM  objective {oid}: {w}")
    if len(by_objective) > 1:
        for w in realism.pbq_mix(qs):
            print(f"REALISM  PBQ mix: {w}")
        reserve = realism.mock_reserve(bundle.questions)
        print("mock-only reserve (held / target):", ", ".join(
            f"{'Domain ' + d if d != 'pbq' else 'PBQs'} {h}/{t}" for d, (h, t) in reserve.items()))


def write_report(bundle) -> None:
    rows = coverage_matrix(bundle)
    lines = [
        "# Objective coverage report",
        "",
        "Produced by running `python scripts/validate_content.py --write-report`. Do not edit by hand.",
        "",
        "Status: **covered** means at least one lesson teaches the topic and at least two practice questions test it.",
        "Guide coverage is the teacher's assessment of the supplied study guide (see `data/guide/sections.json`).",
        "",
        "| Topic | Name | Lessons | Questions | Guide coverage | Guide pages | Status |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(f"| {r['topic_id']} | {r['topic_name']} | {', '.join(r['lessons']) or 'none'} | "
                     f"{r['question_count']} | {r['guide_coverage']} | "
                     f"{', '.join(map(str, r['guide_pages'])) or 'none'} | {r['status']} |")
    not_in_guide = [r for r in rows if r["guide_coverage"] == "none"]
    lines += ["", f"## Topics not covered by the supplied guide ({len(not_in_guide)})", "",
              "These are taught from the official objectives and supplementary sources listed in each lesson.", ""]
    lines += [f"- {r['topic_id']}: {r['topic_name']}" for r in not_in_guide]
    gaps = [r for r in rows if r["status"] != "covered"]
    lines += ["", f"## Remaining content gaps ({len(gaps)})", ""]
    lines += [f"- {r['topic_id']}: {r['status']}" for r in gaps] or ["None."]
    out = ROOT / "docs" / "coverage-report.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {out}")


if __name__ == "__main__":
    raise SystemExit(main())
