# SPDX-License-Identifier: GPL-3.0-only
# Additional terms apply under GPLv3 section 7: see NOTICE.md.
"""Loading and validation of curriculum content (objectives, lessons, questions, guide, glossary).

All content lives in data/ as JSON. Validation is strict so that broken or ambiguous content is
caught by `python scripts/validate_content.py` and the test-suite rather than at study time.
"""
from __future__ import annotations

import ipaddress
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import official, pbq

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

EM_DASH = "\u2014"
SPACED_EN_DASH = re.compile(r"\s\u2013\s")
BANNED_OPTION_TEXT = re.compile(r"\b(all|none) of the above\b", re.IGNORECASE)
LETTER_REFERENCE = re.compile(r"\b(?:[Bb]oth|[Oo]ptions?|[Aa]nswers?)\s+[A-F]\b|\b[A-F] (?:and|or) [A-F]\b")
QUESTION_TYPES = {"single", "multi", "pbq_match", "pbq_order", "pbq_firewall", "pbq_log"}
QUESTION_STYLES = {"recall", "scenario", "comparison", "best", "first", "negative", "pbq"}
LESSON_ID = re.compile(r"^L\d\.\d[a-z]?$")
QUESTION_ID = re.compile(r"^\d\.\d-(\d{3}|pbq\d{2})$")
CONCEPT_TAG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
FORBIDDEN_CLAIMS = re.compile(
    r"(official comptia (practice )?question|actual exam question|real exam question|"
    r"will (definitely )?appear on the (real )?exam|exam dump|brain ?dump question)",
    re.IGNORECASE,
)


class ContentError(Exception):
    """Raised when content files are missing or invalid."""


@dataclass
class ValidationReport:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def error(self, where: str, msg: str) -> None:
        self.errors.append(f"{where}: {msg}")

    def warn(self, where: str, msg: str) -> None:
        self.warnings.append(f"{where}: {msg}")

    @property
    def ok(self) -> bool:
        return not self.errors


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ContentError(f"missing content file: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ContentError(f"invalid JSON in {path}: {exc}") from exc


# --------------------------------------------------------------------------- objectives

def load_objectives(data_dir: Path = DATA_DIR) -> dict:
    """The objective outline from data/objectives.json, with each topic's official item list merged in
    from data/official/items.json when the official PDF has been downloaded (see tutor/official.py).
    Without it, topics have an empty item list and the app shows their headings instead."""
    data = _read_json(data_dir / "objectives.json")
    if not isinstance(data, dict) or "domains" not in data:
        raise ContentError("objectives.json must contain 'domains'")
    items = official.load_items(data_dir / "official")
    for d in data["domains"]:
        for o in d.get("objectives", []):
            for t in o.get("topics", []):
                t.setdefault("items", items.get(t.get("id"), []))
    return data


def objective_index(objectives: dict) -> dict[str, dict]:
    """Map objective id -> objective dict (with 'domain_id' and 'domain_weight' added)."""
    out: dict[str, dict] = {}
    for d in objectives["domains"]:
        for o in d["objectives"]:
            out[o["id"]] = {**o, "domain_id": d["id"], "domain_name": d["name"], "domain_weight": d["weight"]}
    return out


def topic_index(objectives: dict) -> dict[str, dict]:
    """Map topic id -> topic dict (with 'objective_id' and 'domain_id' added)."""
    out: dict[str, dict] = {}
    for d in objectives["domains"]:
        for o in d["objectives"]:
            for t in o["topics"]:
                out[t["id"]] = {**t, "objective_id": o["id"], "domain_id": d["id"]}
    return out


def validate_objectives(objectives: dict, report: ValidationReport) -> None:
    weights = 0
    seen_obj: set[str] = set()
    seen_topic: set[str] = set()
    for d in objectives.get("domains", []):
        weights += int(d.get("weight", 0))
        for o in d.get("objectives", []):
            oid = o.get("id", "?")
            if not oid.startswith(d["id"] + "."):
                report.error(f"objective {oid}", f"does not belong to domain {d['id']}")
            if oid in seen_obj:
                report.error(f"objective {oid}", "duplicate id")
            seen_obj.add(oid)
            if not o.get("topics"):
                report.error(f"objective {oid}", "has no topics")
            for t in o.get("topics", []):
                tid = t.get("id", "?")
                if not tid.startswith(oid + "."):
                    report.error(f"topic {tid}", f"does not belong to objective {oid}")
                if tid in seen_topic:
                    report.error(f"topic {tid}", "duplicate id")
                seen_topic.add(tid)
                if not t.get("official_bullets"):
                    report.error(f"topic {tid}", "missing official_bullets")
    if weights != 100:
        report.error("objectives", f"domain weights sum to {weights}, expected 100")
    if len(objectives.get("domains", [])) != 5:
        report.error("objectives", "expected exactly 5 domains")


# --------------------------------------------------------------------------- text rules

def check_text(where: str, text: Any, report: ValidationReport) -> None:
    """Rules applied to every student-facing string."""
    if not isinstance(text, str):
        return
    if EM_DASH in text:
        report.error(where, "contains an em dash; use commas, colons, semicolons or full stops")
    if SPACED_EN_DASH.search(text):
        report.error(where, "contains a spaced en dash used as an em dash")
    if FORBIDDEN_CLAIMS.search(text):
        report.error(where, "claims official or real exam status; generated content must not")


def _walk_strings(obj: Any, prefix: str):
    if isinstance(obj, str):
        yield prefix, obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield from _walk_strings(v, f"{prefix}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _walk_strings(v, f"{prefix}[{i}]")


# --------------------------------------------------------------------------- lessons

LESSON_REQUIRED = {
    "id": str, "objective_id": str, "title": str, "order": int, "estimated_minutes": int,
    "topics": list, "learning_objectives": list, "sections": list, "exam_relevance": str,
    "misconceptions": list, "key_terms": list, "key_distinctions": list, "summary": str,
    "explain_prompts": list, "guide_refs": list, "supplementary_sources": list,
}


def validate_lesson(lesson: dict, topics: dict[str, dict], report: ValidationReport, where: str) -> None:
    for key, typ in LESSON_REQUIRED.items():
        if key not in lesson:
            report.error(where, f"missing '{key}'")
        elif not isinstance(lesson[key], typ):
            report.error(where, f"'{key}' must be {typ.__name__}")
    if not report.ok and any(e.startswith(where) for e in report.errors):
        return
    lid = lesson["id"]
    if not LESSON_ID.match(lid):
        report.error(where, f"lesson id {lid!r} must look like L1.1 or L2.4a")
    if not lid[1:].startswith(lesson["objective_id"]):
        report.error(where, "lesson id does not match objective_id")
    if not 10 <= lesson["estimated_minutes"] <= 90:
        report.error(where, "estimated_minutes must be between 10 and 90")
    for t in lesson["topics"]:
        if t not in topics:
            report.error(where, f"unknown topic {t!r}")
        elif topics[t]["objective_id"] != lesson["objective_id"]:
            report.error(where, f"topic {t!r} belongs to another objective")
    if len(lesson["learning_objectives"]) < 2:
        report.error(where, "needs at least 2 learning objectives")
    if len(lesson["sections"]) < 2:
        report.error(where, "needs at least 2 teaching sections")
    for i, s in enumerate(lesson["sections"]):
        if not isinstance(s, dict) or not s.get("heading") or not s.get("body"):
            report.error(where, f"section {i} needs heading and body")
            continue
        for t in s.get("topics", []):
            if t not in lesson["topics"]:
                report.error(where, f"section {i} topic {t!r} not in lesson topics")
    for i, m in enumerate(lesson["misconceptions"]):
        if not (isinstance(m, dict) and m.get("misconception") and m.get("correction")):
            report.error(where, f"misconception {i} needs misconception and correction")
    for i, k in enumerate(lesson["key_terms"]):
        if not (isinstance(k, dict) and k.get("term") and k.get("definition")):
            report.error(where, f"key_term {i} needs term and definition")
    for i, k in enumerate(lesson["key_distinctions"]):
        if not (isinstance(k, dict) and isinstance(k.get("concepts"), list) and len(k["concepts"]) >= 2
                and k.get("distinction")):
            report.error(where, f"key_distinction {i} needs concepts (>=2) and distinction")
        for tag in k.get("tags", []) if isinstance(k, dict) else []:
            if not CONCEPT_TAG.match(tag):
                report.error(where, f"key_distinction {i} tag {tag!r} must be kebab-case")
    for i, p in enumerate(lesson["explain_prompts"]):
        if not (isinstance(p, dict) and p.get("prompt") and p.get("model_answer")):
            report.error(where, f"explain_prompt {i} needs prompt and model_answer")
    for i, g in enumerate(lesson["guide_refs"]):
        if not isinstance(g, dict) or not isinstance(g.get("pages"), list):
            report.error(where, f"guide_ref {i} needs pages list")
            continue
        if any(not isinstance(p, int) or not 1 <= p <= 53 for p in g["pages"]):
            report.error(where, f"guide_ref {i} pages must be integers 1-53")
        if g.get("coverage") not in ("full", "partial", "none"):
            report.error(where, f"guide_ref {i} coverage must be full, partial or none")
    for i, s in enumerate(lesson["supplementary_sources"]):
        if not (isinstance(s, dict) and s.get("title") and s.get("url", "").startswith("https://")):
            report.error(where, f"supplementary_source {i} needs title and https url")
    for path, text in _walk_strings(lesson, where):
        check_text(path, text, report)


# --------------------------------------------------------------------------- questions

def validate_question(q: dict, topics: dict[str, dict], report: ValidationReport, where: str) -> None:
    for key in ("id", "objective_id", "topics", "type", "style", "difficulty", "concept", "stem",
                "explanation", "teaching_point", "reinforcement_example"):
        if key not in q:
            report.error(where, f"missing '{key}'")
    if any(e.startswith(where + ":") and "missing" in e for e in report.errors):
        return
    qid = q["id"]
    where = f"{where} ({qid})"
    if not QUESTION_ID.match(qid):
        report.error(where, "id must look like 1.1-001 or 1.1-pbq01")
    if not qid.startswith(q["objective_id"] + "-"):
        report.error(where, "id does not match objective_id")
    if q["type"] not in QUESTION_TYPES:
        report.error(where, f"type must be one of {sorted(QUESTION_TYPES)}")
    if q["style"] not in QUESTION_STYLES:
        report.error(where, f"style must be one of {sorted(QUESTION_STYLES)}")
    if q["difficulty"] not in (1, 2, 3):
        report.error(where, "difficulty must be 1, 2 or 3")
    if not CONCEPT_TAG.match(str(q["concept"])):
        report.error(where, "concept must be a kebab-case tag")
    if not q["topics"]:
        report.error(where, "needs at least one topic")
    for t in q["topics"]:
        if t not in topics:
            report.error(where, f"unknown topic {t!r}")
        elif topics[t]["objective_id"] != q["objective_id"]:
            report.error(where, f"topic {t!r} belongs to another objective")
    if len(q["stem"]) < 25:
        report.error(where, "stem is too short")
    for flag in ("retired", "mock_only"):
        if flag in q and not isinstance(q[flag], bool):
            report.error(where, f"'{flag}' must be true or false")
    if q.get("retired") is True and q.get("mock_only") is True:
        report.error(where, "a retired question cannot also be mock_only")

    qtype = q["type"]
    if qtype in ("single", "multi"):
        opts = q.get("options")
        if not isinstance(opts, list):
            report.error(where, "options must be a list")
            return
        keys = [o.get("key") for o in opts]
        expected_n = 4 if qtype == "single" else None
        if expected_n and len(opts) != expected_n:
            report.error(where, "single-answer questions need exactly 4 options")
        if qtype == "multi" and not 5 <= len(opts) <= 6:
            report.error(where, "multi-select questions need 5 or 6 options")
        if keys != [chr(ord("A") + i) for i in range(len(opts))]:
            report.error(where, "option keys must be A, B, C, D (E, F) in order")
        correct = [o for o in opts if o.get("correct") is True]
        if qtype == "single" and len(correct) != 1:
            report.error(where, "single-answer questions need exactly one correct option")
        if qtype == "multi":
            sel = q.get("select")
            if not isinstance(sel, int) or sel < 2 or len(correct) != sel:
                report.error(where, "multi-select needs 'select' equal to the number of correct options (>=2)")
            if f"{q.get('select')}" not in q["stem"] and "TWO" not in q["stem"] and "THREE" not in q["stem"]:
                report.error(where, "multi-select stem must state how many to choose, for example 'Select TWO'")
        texts = [str(o.get("text", "")).strip().lower() for o in opts]
        if len(set(texts)) != len(texts):
            report.error(where, "duplicate option text")
        for o in opts:
            if not o.get("text") or not o.get("rationale"):
                report.error(where, f"option {o.get('key')} needs text and rationale")
            if BANNED_OPTION_TEXT.search(str(o.get("text", ""))):
                report.error(where, "do not use 'all of the above' or 'none of the above'")
            if LETTER_REFERENCE.search(str(o.get("text", ""))):
                report.error(where, f"option {o.get('key')} refers to another option by letter; "
                                    "options are shuffled when shown, so write the content out")
            if o.get("correct") is False and not o.get("misconception"):
                report.error(where, f"wrong option {o.get('key')} needs a 'misconception'")
            if o.get("concept") is not None and not CONCEPT_TAG.match(str(o["concept"])):
                report.error(where, f"option {o.get('key')} concept must be kebab-case")
        if q["style"] == "negative" and not re.search(r"\b(NOT|LEAST|EXCEPT)\b", q["stem"]):
            report.error(where, "negative-style stem must contain NOT, LEAST or EXCEPT in capitals")
        for word in ("BEST", "FIRST"):
            if q["style"] == word.lower() and word not in q["stem"]:
                report.error(where, f"{word.lower()}-style stem must contain {word} in capitals")
    elif qtype == "pbq_match":
        cats = q.get("categories")
        pairs = q.get("pairs")
        if not isinstance(cats, list) or len(cats) < 2:
            report.error(where, "pbq_match needs at least 2 categories")
            return
        if not isinstance(pairs, list) or len(pairs) < 4:
            report.error(where, "pbq_match needs at least 4 pairs")
            return
        for i, p in enumerate(pairs):
            if not p.get("item") or p.get("answer") not in cats or not p.get("rationale"):
                report.error(where, f"pair {i} needs item, an answer from categories, and rationale")
            accept = p.get("accept", [])
            if not isinstance(accept, list) or any(a not in cats or a == p.get("answer") for a in accept):
                report.error(where, f"pair {i} 'accept' must list other categories that are also right")
        if len({str(p.get("item", "")).strip().lower() for p in pairs}) != len(pairs):
            report.error(where, "duplicate item text; give each control a distinct label")
        _check_concept_map(q.get("concepts"), cats, report, where)
        if "diagram" in q:
            _validate_diagram(q["diagram"], cats, report, where)
    elif qtype == "pbq_order":
        steps = q.get("steps")
        if not isinstance(steps, list) or len(steps) < 4:
            report.error(where, "pbq_order needs at least 4 steps (listed in the correct order)")
            return
        for i, s in enumerate(steps):
            if not s.get("text") or not s.get("rationale"):
                report.error(where, f"step {i} needs text and rationale")
        if len({s.get("text") for s in steps}) != len(steps):
            report.error(where, "duplicate step text")
    elif qtype == "pbq_firewall":
        _validate_firewall(q, report, where)
    elif qtype == "pbq_log":
        _validate_log(q, report, where)
    for path, text in _walk_strings(q, where):
        check_text(path, text, report)


def _check_concept_map(concepts: Any, allowed: list, report: ValidationReport, where: str) -> None:
    """Optional {answer text: concept tag} map that lets a PBQ mistake feed confusion tracking."""
    if concepts is None:
        return
    if not isinstance(concepts, dict) or any(k not in allowed or not CONCEPT_TAG.match(str(v))
                                             for k, v in concepts.items()):
        report.error(where, "'concepts' must map listed answers to kebab-case concept tags")


def _validate_diagram(diagram: Any, cats: list, report: ValidationReport, where: str) -> None:
    zones = diagram.get("zones") if isinstance(diagram, dict) else None
    if not isinstance(zones, list) or len(zones) < 2:
        report.error(where, "diagram needs at least 2 zones")
        return
    names = [z.get("name") for z in zones]
    if len(set(names)) != len(names):
        report.error(where, "diagram zone names must be unique")
    for z in zones:
        if not z.get("name") or not isinstance(z.get("row"), int) or not isinstance(z.get("col"), int) \
                or not 1 <= z["row"] <= 6 or not 1 <= z["col"] <= 6:
            report.error(where, "each diagram zone needs a name, and row and col from 1 to 6")
        if z.get("drop", True) and z.get("name") not in cats:
            report.error(where, f"drop zone {z.get('name')!r} must also be a category")
    if not any(z.get("drop", True) for z in zones):
        report.error(where, "diagram needs at least one drop zone")
    if len({(z.get("row"), z.get("col")) for z in zones}) != len(zones):
        report.error(where, "diagram zones must not share a grid cell")
    cells = {z["name"]: (z["row"], z["col"]) for z in zones
             if isinstance(z.get("row"), int) and isinstance(z.get("col"), int)}
    for link in diagram.get("links", []):
        if not (isinstance(link, list) and len(link) == 2 and all(n in names for n in link)):
            report.error(where, "each diagram link must name two zones")
            continue
        # Links are drawn centre to centre underneath the zones, so a line that skips a cell can run hidden
        # under a third zone. Neighbouring cells (diagonals included) leave nothing in between.
        if all(n in cells for n in link):
            (r1, c1), (r2, c2) = cells[link[0]], cells[link[1]]
            if max(abs(r1 - r2), abs(c1 - c2)) != 1:
                report.error(where, f"link {link[0]!r} to {link[1]!r} must join neighbouring cells, "
                                    "or its line can be hidden under another zone")


def _validate_firewall(q: dict, report: ValidationReport, where: str) -> None:
    nets, protos, ports, tests = q.get("networks"), q.get("protocols"), q.get("ports"), q.get("tests")
    if not isinstance(nets, list) or len(nets) < 2:
        report.error(where, "pbq_firewall needs at least 2 networks")
        return
    for n in nets:
        try:
            ipaddress.ip_network(str(n.get("cidr")), strict=True)
        except ValueError:
            report.error(where, f"network {n.get('name')!r} needs a valid cidr")
            return
        if not n.get("name") or n["name"] == pbq.ANY:
            report.error(where, "each network needs a name other than 'Any'")
            return
    if len({n["name"] for n in nets}) != len(nets):
        report.error(where, "network names must be unique")
    if not isinstance(protos, list) or not protos or any(p not in pbq.PROTOCOLS for p in protos):
        report.error(where, f"protocols must come from {list(pbq.PROTOCOLS)}")
        return
    if not isinstance(ports, list) or not ports or any(not str(p).isdigit() for p in ports):
        report.error(where, "ports must be a list of port numbers as strings")
        return
    rc = q.get("rule_count")
    if not isinstance(rc, int) or not 2 <= rc <= 8:
        report.error(where, "rule_count must be 2 to 8")
        return
    if not isinstance(tests, list) or len(tests) < 4:
        report.error(where, "pbq_firewall needs at least 4 traffic tests")
        return
    for i, t in enumerate(tests):
        try:
            ipaddress.ip_address(str(t.get("source")))
            ipaddress.ip_address(str(t.get("destination")))
        except ValueError:
            report.error(where, f"test {i} needs source and destination IP addresses")
            return
        portless = t.get("protocol") in pbq.PORTLESS
        if t.get("protocol") not in protos or (t.get("port") is None) != portless \
                or (not portless and str(t.get("port")) not in ports):
            report.error(where, f"test {i} needs a listed protocol and a listed port (none for ICMP or ESP)")
            return
        if t.get("expect") not in pbq.ACTIONS or not t.get("description") or not t.get("rationale"):
            report.error(where, f"test {i} needs description, expect (Allow or Deny) and rationale")
            return
    if {t["expect"] for t in tests} != set(pbq.ACTIONS):
        report.error(where, "tests must include traffic to allow and traffic to deny")
    model_rules = q.get("model_rules")
    if not isinstance(model_rules, list) or not model_rules or len(model_rules) > rc:
        report.error(where, "model_rules must list 1 to rule_count rules")
        return
    model = pbq.normalise_rules(q, model_rules + [{}] * (rc - len(model_rules)))
    if model is None or len(model) != len(model_rules):
        report.error(where, "model_rules must be complete rules using the listed values")
        return
    failed = [r["index"] for r in pbq.firewall_results(q, model) if not r["ok"]]
    if failed:
        report.error(where, f"model_rules fail tests {failed}")
        return
    # Least privilege: widening any specific cell of an Allow rule must break at least one test.
    for n, rule in enumerate(model):
        if rule["action"] != "Allow":
            continue
        for f in ("source", "destination", "protocol", "port"):
            if rule[f] == pbq.ANY:
                continue
            wider = [dict(r) for r in model]
            wider[n][f] = pbq.ANY
            if pbq.firewall_score(q, wider) == 1.0:
                report.error(where, f"model rule {n + 1} {f} could be 'Any' and still pass; add a test that needs it")


def _validate_log(q: dict, report: ValidationReport, where: str) -> None:
    lines, flag, optional, fields = q.get("log"), q.get("flag_lines"), q.get("optional_lines", []), q.get("fields")
    if not isinstance(lines, list) or not 4 <= len(lines) <= 40 or not all(isinstance(x, str) and x for x in lines):
        report.error(where, "pbq_log needs 4 to 40 non-empty log lines")
        return
    idx = range(len(lines))
    if not isinstance(flag, list) or not flag or any(i not in idx for i in flag) or len(set(flag)) != len(flag):
        report.error(where, "flag_lines must list one or more distinct line indices (0-based)")
        return
    if not isinstance(optional, list) or any(i not in idx for i in optional) or set(optional) & set(flag):
        report.error(where, "optional_lines must be line indices not in flag_lines")
        return
    if len(set(flag) | set(optional)) == len(lines):
        report.error(where, "some log lines must be benign")
    if not isinstance(fields, list) or not 1 <= len(fields) <= 4:
        report.error(where, "pbq_log needs 1 to 4 fields")
        return
    for i, f in enumerate(fields):
        opts = f.get("options")
        if not f.get("prompt") or not isinstance(opts, list) or not 3 <= len(opts) <= 6 \
                or f.get("answer") not in opts or not f.get("rationale"):
            report.error(where, f"field {i} needs prompt, 3 to 6 options, an answer from them, and rationale")
            continue
        if len({str(o).strip().lower() for o in opts}) != len(opts):
            report.error(where, f"field {i} has duplicate options")
        mis = f.get("misconceptions")
        if not isinstance(mis, dict) or any(not mis.get(o) for o in opts if o != f["answer"]):
            report.error(where, f"field {i} needs a misconception for every wrong option")
        for o in opts:
            if BANNED_OPTION_TEXT.search(str(o)) or LETTER_REFERENCE.search(str(o)):
                report.error(where, f"field {i} option {o!r} uses all/none of the above or a letter reference")
        _check_concept_map(f.get("concepts"), opts, report, where)


# --------------------------------------------------------------------------- loading

@dataclass
class ContentBundle:
    objectives: dict
    objectives_by_id: dict[str, dict]
    topics_by_id: dict[str, dict]
    lessons: list[dict]
    lessons_by_id: dict[str, dict]
    # Every question a session may draw from: everything valid except retired questions.
    questions: list[dict]
    # Every valid question, retired ones included, so old sessions and attempts still resolve.
    questions_by_id: dict[str, dict]
    guide_pages: list[dict]
    guide_sections: dict
    acronyms: list[dict]
    glossary: list[dict]
    report: ValidationReport
    # Questions for practice, lessons, reviews, drills and the diagnostic: no retired and no mock-only
    # ones. Mock-only questions are kept back so every mock has questions the learner has never seen.
    practice_questions: list[dict] = field(default_factory=list)
    # The challenge set (data/challenge/challenge.json): harder single and multi-select questions kept apart from
    # everything else. They are not in `questions`, `questions_by_id` or `practice_questions`, so no mock,
    # session, review, drill or score ever draws on them.
    challenge_questions: list[dict] = field(default_factory=list)


def load_lessons(data_dir: Path = DATA_DIR) -> list[tuple[Path, dict]]:
    out = []
    for path in sorted((data_dir / "lessons").glob("*.json")):
        out.append((path, _read_json(path)))
    return out


def load_question_files(data_dir: Path = DATA_DIR) -> list[tuple[Path, list[dict]]]:
    out = []
    for path in sorted((data_dir / "questions").glob("*.json")):
        data = _read_json(path)
        qs = data.get("questions") if isinstance(data, dict) else None
        if not isinstance(qs, list):
            raise ContentError(f"{path} must contain an object with a 'questions' list")
        out.append((path, qs))
    return out


def load_all(data_dir: Path = DATA_DIR, strict: bool = False) -> ContentBundle:
    """Load and validate all content. Invalid lessons/questions are excluded and reported.

    With strict=True a ContentError is raised if anything is invalid.
    """
    report = ValidationReport()
    objectives = load_objectives(data_dir)
    validate_objectives(objectives, report)
    obj_idx = objective_index(objectives)
    top_idx = topic_index(objectives)

    lessons: list[dict] = []
    seen_lessons: set[str] = set()
    for path, lesson in load_lessons(data_dir):
        before = len(report.errors)
        where = f"lessons/{path.name}"
        if not isinstance(lesson, dict):
            report.error(where, "lesson file must contain an object")
            continue
        try:
            validate_lesson(lesson, top_idx, report, where)
        except (AttributeError, TypeError, KeyError) as e:
            report.error(where, f"malformed lesson structure: {e!r}")
        if lesson.get("id") in seen_lessons:
            report.error(where, f"duplicate lesson id {lesson.get('id')}")
        if len(report.errors) == before:
            seen_lessons.add(lesson["id"])
            lessons.append(lesson)
    lessons.sort(key=lambda l: (tuple(int(x) for x in l["objective_id"].split(".")), l["order"]))

    questions: list[dict] = []
    seen_q: set[str] = set()
    for path, qs in load_question_files(data_dir):
        for i, q in enumerate(qs):
            before = len(report.errors)
            where = f"questions/{path.name}[{i}]"
            if not isinstance(q, dict):
                report.error(where, "question must be an object")
                continue
            try:
                validate_question(q, top_idx, report, where)
            except (AttributeError, TypeError, KeyError) as e:
                report.error(where, f"malformed question structure: {e!r}")
            if q.get("id") in seen_q:
                report.error(where, f"duplicate question id {q.get('id')}")
            if len(report.errors) == before:
                seen_q.add(q["id"])
                questions.append(q)

    challenge: list[dict] = []
    cpath = data_dir / "challenge" / "challenge.json"
    if cpath.exists():
        cdata = _read_json(cpath)
        cqs = cdata.get("questions") if isinstance(cdata, dict) else None
        if not isinstance(cqs, list):
            raise ContentError(f"{cpath} must contain an object with a 'questions' list")
        for i, q in enumerate(cqs):
            before = len(report.errors)
            where = f"challenge/challenge.json[{i}]"
            if not isinstance(q, dict):
                report.error(where, "question must be an object")
                continue
            try:
                validate_question(q, top_idx, report, where)
            except (AttributeError, TypeError, KeyError) as e:
                report.error(where, f"malformed question structure: {e!r}")
            if q.get("id") in seen_q:
                report.error(where, f"duplicate question id {q.get('id')}")
            if q.get("type") not in ("single", "multi"):
                report.error(where, "challenge questions must be single or multi")
            if q.get("retired") or q.get("mock_only"):
                report.error(where, "challenge questions cannot be retired or mock_only")
            if len(report.errors) == before:
                seen_q.add(q["id"])
                challenge.append(q)

    guide = _read_json(data_dir / "guide" / "pages.json") if (data_dir / "guide" / "pages.json").exists() else {"pages": []}
    sections = _read_json(data_dir / "guide" / "sections.json") if (data_dir / "guide" / "sections.json").exists() else {"sections": [], "accuracy_notes": []}
    for s in sections.get("sections", []):
        for t in s.get("topics", []):
            if t not in top_idx:
                report.error(f"guide/sections.json {s.get('id')}", f"unknown topic {t!r}")
    acronyms = official.load_acronyms(data_dir / "official")
    glossary_path = data_dir / "glossary.json"
    glossary = _read_json(glossary_path).get("terms", []) if glossary_path.exists() else []

    every_question = questions
    questions = [q for q in every_question if not q.get("retired")]
    practice_questions = [q for q in questions if not q.get("mock_only")]
    _coverage_warnings(obj_idx, top_idx, lessons, questions, report, practice_questions)

    if strict and not report.ok:
        raise ContentError("content validation failed:\n" + "\n".join(report.errors[:50]))

    return ContentBundle(
        objectives=objectives,
        objectives_by_id=obj_idx,
        topics_by_id=top_idx,
        lessons=lessons,
        lessons_by_id={l["id"]: l for l in lessons},
        questions=questions,
        questions_by_id={q["id"]: q for q in every_question},
        guide_pages=guide.get("pages", []),
        guide_sections=sections,
        acronyms=acronyms,
        glossary=glossary,
        report=report,
        practice_questions=practice_questions,
        challenge_questions=challenge,
    )


# Fewest practice questions a topic may keep once some of its questions are held back for mocks.
# Below this, reviews and lesson tests on the topic quietly return fewer questions.
PRACTICE_FLOOR = 4


def _coverage_warnings(obj_idx: dict, top_idx: dict, lessons: list[dict], questions: list[dict],
                       report: ValidationReport, practice_questions: list[dict] | None = None) -> None:
    taught = {t for l in lessons for t in l["topics"]}
    q_count: dict[str, int] = {}
    for q in questions:
        for t in q["topics"]:
            q_count[t] = q_count.get(t, 0) + 1
    practice = practice_questions if practice_questions is not None else questions
    p_count: dict[str, int] = {}
    for q in practice:
        for t in q["topics"]:
            p_count[t] = p_count.get(t, 0) + 1
    for tid in top_idx:
        if tid not in taught:
            report.warn(f"topic {tid}", "not taught by any lesson")
        if q_count.get(tid, 0) < 2:
            report.warn(f"topic {tid}", f"only {q_count.get(tid, 0)} question(s)")
        if q_count.get(tid, 0) > p_count.get(tid, 0) and p_count.get(tid, 0) < PRACTICE_FLOOR:
            report.warn(f"topic {tid}", f"mock-only questions leave only {p_count.get(tid, 0)} for practice "
                                        f"(at least {PRACTICE_FLOOR} needed)")


def coverage_matrix(bundle: ContentBundle) -> list[dict]:
    """Per-topic coverage: lessons, question counts, guide pages and coverage status."""
    guide_by_topic: dict[str, list[dict]] = {}
    for s in bundle.guide_sections.get("sections", []):
        for t in s.get("topics", []):
            guide_by_topic.setdefault(t, []).append(s)
    rows = []
    for tid, t in bundle.topics_by_id.items():
        lessons = [l["id"] for l in bundle.lessons if tid in l["topics"]]
        qs = [q for q in bundle.questions if tid in q["topics"]]
        gsecs = guide_by_topic.get(tid, [])
        pages = sorted({p for s in gsecs for p in s["pages"]})
        guide_cov = "none"
        if gsecs:
            guide_cov = "full" if any(s["coverage"] == "full" for s in gsecs) else "partial"
        rows.append({
            "topic_id": tid,
            "topic_name": t["name"],
            "objective_id": t["objective_id"],
            "domain_id": t["domain_id"],
            "lessons": lessons,
            "question_count": len(qs),
            "guide_pages": pages,
            "guide_coverage": guide_cov,
            "status": "covered" if lessons and len(qs) >= 2 else ("gap" if not lessons else "thin"),
        })
    return rows
