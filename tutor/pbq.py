# SPDX-License-Identifier: GPL-3.0-only
# Additional terms apply under GPLv3 section 7: see NOTICE.md.
"""Pure grading logic for the firewall-rule and log-analysis PBQs, shared by the validator and the engine."""
from __future__ import annotations

import ipaddress

ANY = "Any"
ACTIONS = ("Allow", "Deny")
RULE_FIELDS = ("source", "destination", "protocol", "port", "action")
PROTOCOLS = ("TCP", "UDP", "ICMP", "ESP")
PORTLESS = ("ICMP", "ESP")  # tests for these carry no port, so only a rule with port Any matches them


# --------------------------------------------------------------------------- firewall rules

def firewall_choices(q: dict) -> dict[str, list[str]]:
    """Allowed values per rule column, sorted so the authored order cannot hint at the model rules."""
    nets = sorted(n["name"] for n in q["networks"])
    ports = sorted(q["ports"], key=int)
    return {"source": [ANY] + nets, "destination": [ANY] + nets, "protocol": [ANY] + sorted(q["protocols"]),
            "port": [ANY] + ports, "action": list(ACTIONS)}


def normalise_rules(q: dict, rules: object) -> list[dict] | None:
    """Return the filled rules in order, or None if the response is malformed.

    A row with every cell empty is an unused row and is dropped. A half-filled row is malformed."""
    if not isinstance(rules, list) or len(rules) != q["rule_count"]:
        return None
    choices = firewall_choices(q)
    out = []
    for row in rules:
        if not isinstance(row, dict) or set(row) - set(RULE_FIELDS):
            return None
        values = [row.get(f) or "" for f in RULE_FIELDS]
        if not all(isinstance(v, str) for v in values):
            return None
        if not any(values):
            continue
        if not all(values):
            return None
        if any(v not in choices[f] for f, v in zip(RULE_FIELDS, values)):
            return None
        out.append(dict(zip(RULE_FIELDS, values)))
    return out


def _in_net(q: dict, label: str, ip: str) -> bool:
    if label == ANY:
        return True
    cidr = next(n["cidr"] for n in q["networks"] if n["name"] == label)
    return ipaddress.ip_address(ip) in ipaddress.ip_network(cidr, strict=False)


def decide(q: dict, rules: list[dict], test: dict) -> tuple[str, int | None]:
    """First matching rule wins; anything unmatched hits the implicit deny. Returns (action, rule number)."""
    for n, r in enumerate(rules, start=1):
        if not _in_net(q, r["source"], test["source"]) or not _in_net(q, r["destination"], test["destination"]):
            continue
        if r["protocol"] != ANY and r["protocol"] != test["protocol"]:
            continue
        if r["port"] != ANY and (test.get("port") is None or r["port"] != str(test["port"])):
            continue
        return r["action"], n
    return "Deny", None


def firewall_results(q: dict, rules: list[dict]) -> list[dict]:
    out = []
    for i, t in enumerate(q["tests"]):
        action, rule_no = decide(q, rules, t)
        out.append({"index": i, "got": action, "rule": rule_no, "ok": action == t["expect"]})
    return out


def firewall_score(q: dict, rules: list[dict]) -> float:
    """Mean of the pass rates for traffic that should be allowed and traffic that should be denied.

    Weighting the two halves equally means an empty ruleset (deny everything) and a single allow-any rule
    both score exactly 0.5, however many tests of each kind the item has."""
    res = firewall_results(q, rules)
    rates = []
    for action in ACTIONS:
        group = [r for r, t in zip(res, q["tests"]) if t["expect"] == action]
        rates.append(sum(1 for r in group if r["ok"]) / len(group))
    return sum(rates) / len(rates)


# --------------------------------------------------------------------------- log analysis

def log_line_score(flag: set[int], optional: set[int], selected: set[int]) -> float:
    """Overlap between the lines the learner flagged and the lines that show the attack.

    Optional lines (arguable either way) are ignored whether flagged or not."""
    chosen = selected - optional
    union = chosen | flag
    return len(chosen & flag) / len(union) if union else 1.0
