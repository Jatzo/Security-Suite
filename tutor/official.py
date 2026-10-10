# SPDX-License-Identifier: GPL-3.0-only
# Additional terms apply under GPLv3 section 7: see NOTICE.md.
"""Official CompTIA material, fetched on first run rather than shipped.

The SY0-701 exam objectives PDF belongs to CompTIA, so this repository neither includes it nor copies
its lists. On first run the app downloads the PDF from CompTIA and builds two local files from it:

- data/official/items.json: the official items under each sub-objective. data/objectives.json only
  holds positional pointers (item_refs) into the PDF's outline, never the item text.
- data/official/acronyms.json: CompTIA's acronym list.

Everything here degrades gracefully: without the PDF the course still works, it just shows sub-objective
headings instead of their full item lists, and no official acronym list.
"""
from __future__ import annotations

import hashlib
import json
import re
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
OFFICIAL_DIR = DATA_DIR / "official"
PDF_NAME = "CompTIA-Security-Plus-SY0-701-Exam-Objectives.pdf"
OBJECTIVES_URL = ("https://assets.ctfassets.net/82ripq7fjls2/6TYWUym0Nudqa8nGEnegjG/"
                  "0f9b974d3b1837fe85ab8e6553f4d623/CompTIA-Security-Plus-SY0-701-Exam-Objectives.pdf")
# Hash of version 5.0 of the objectives, the version the item_refs were built against.
OBJECTIVES_SHA256 = "64e5a75df0e6105c724990476b678cf63533d241261538f53d99d2cc73690eba"
MAX_PDF_BYTES = 5 * 1024 * 1024
FIRST_OBJECTIVE_PAGE, LAST_OBJECTIVE_PAGE = 4, 16
FIRST_ACRONYM_PAGE = 17

LEVEL_OF_MARKER = {"•": 1, "-": 2, "o": 3, "°": 4}
MARKER = re.compile(r"^(•|-|o|°)\s+(.*)$")


@dataclass
class Node:
    name: str
    level: int
    children: list["Node"] = field(default_factory=list)


def norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", text.lower().replace("’", "'"))


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _join(previous: str, continuation: str) -> str:
    # A word broken after a hyphen ("non-human-" / "readable") rejoins without a space.
    if previous.endswith("-"):
        return previous + continuation
    return previous + " " + continuation


def _is_continuation(line: str) -> bool:
    """A wrapped bullet line, as opposed to a wrapped objective title or a heading."""
    if re.match(r"^\d\.\d", line) or "|" in line or len(line) >= 40:
        return False
    if line.endswith(".") or line == "and Oversight":
        return False
    return not line.startswith(("Compare", "Explain", "Given", "Summarize", "CompTIA Security+", "Copyright"))


def parse_outline(pdf_path: Path) -> dict[int, list[Node]]:
    """Top-level bullets per page, each with its nested sub-bullets, in reading order."""
    import pymupdf

    doc = pymupdf.open(pdf_path)
    pages: dict[int, list[Node]] = {}
    for page_no in range(FIRST_OBJECTIVE_PAGE, LAST_OBJECTIVE_PAGE + 1):
        roots: list[Node] = []
        stack: list[Node] = []
        last: Node | None = None
        for raw in doc[page_no - 1].get_text(sort=False).splitlines():
            line = raw.replace("\t", " ").strip()
            if not line or line.startswith(("CompTIA Security+", "Copyright")):
                continue
            match = MARKER.match(line)
            if match:
                node = Node(_clean(match.group(2)), LEVEL_OF_MARKER[match.group(1)])
                while stack and stack[-1].level >= node.level:
                    stack.pop()
                (stack[-1].children if stack else roots).append(node)
                stack.append(node)
                last = node
            elif last is not None and _is_continuation(line):
                last.name = _clean(_join(last.name, line))
        pages[page_no] = roots
    return pages


def _render(node: Node) -> str | dict:
    if node.children:
        return {"name": node.name, "children": [c.name for c in node.children]}
    return node.name


def _top_node(pages: dict[int, list[Node]], page: int, bullet: str) -> Node | None:
    base = bullet.split(":", 1)[0]
    for p in (page, page + 1, page - 1):
        for node in pages.get(p, []):
            if norm(node.name) == norm(base):
                return node
    return None


def _follow(node: Node, path: list[int]) -> Node | None:
    for index in path:
        if index >= len(node.children):
            return None
        node = node.children[index]
    return node


def build_items(objectives: dict, pdf_path: Path) -> tuple[dict[str, list], list[str]]:
    """Resolve every topic's item_refs against the PDF. Returns (items by topic id, problems)."""
    pages = parse_outline(pdf_path)
    items: dict[str, list] = {}
    problems: list[str] = []
    for domain in objectives["domains"]:
        for objective in domain["objectives"]:
            for topic in objective["topics"]:
                resolved = []
                for ref in topic.get("item_refs", []):
                    bullet = topic["official_bullets"][ref["b"]]
                    top = _top_node(pages, objective["official_page"], bullet)
                    node = _follow(top, ref["p"]) if top else None
                    if node is None:
                        problems.append(f"{topic['id']}: could not locate an item in the objectives PDF")
                        resolved = []
                        break
                    resolved.append(_render(node))
                items[topic["id"]] = resolved
    return items, problems


def build_acronyms(pdf_path: Path) -> list[dict]:
    import pymupdf

    doc = pymupdf.open(pdf_path)
    skip_prefixes = ("The following is a list", "SY0-701 exam.", "list and attain", "comprehensive exam",
                     "CompTIA Security+", "Copyright")
    entries: list[dict] = []
    current: dict | None = None
    for page_no in range(FIRST_ACRONYM_PAGE - 1, doc.page_count):
        for raw in doc[page_no].get_text(sort=False).splitlines():
            stripped = raw.strip()
            # The acronym list is followed by a sample hardware and software list.
            if stripped == "Equipment" or "Hardware and Software List" in raw or stripped.startswith("•"):
                return _finish_acronyms(entries)
            if not stripped or stripped.startswith(skip_prefixes):
                continue
            if stripped in ("Acronym", "Spelled Out"):
                current = None
                continue
            if "\t" in raw:
                acronym, _, rest = raw.partition("\t")
                if acronym.strip() == "Acronym":
                    current = None
                    continue
                current = {"acronym": acronym.strip(), "expansion": rest.strip()}
                entries.append(current)
            elif current is not None:
                current["expansion"] = (current["expansion"] + " " + stripped).strip()
    return _finish_acronyms(entries)


def _finish_acronyms(entries: list[dict]) -> list[dict]:
    for e in entries:
        e["expansion"] = _clean(e["expansion"])
    return [e for e in entries if e["acronym"] and e["expansion"]]


def pdf_path(official_dir: Path = OFFICIAL_DIR) -> Path:
    return official_dir / PDF_NAME


def download(official_dir: Path = OFFICIAL_DIR, url: str = OBJECTIVES_URL, timeout: int = 30) -> Path:
    """Download the objectives PDF from CompTIA. Refuses anything that is not a PDF or is oversized."""
    official_dir.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (study app first-run setup)"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        data = response.read(MAX_PDF_BYTES + 1)
    if len(data) > MAX_PDF_BYTES or not data.startswith(b"%PDF"):
        raise ValueError("The download was not the expected PDF.")
    target = pdf_path(official_dir)
    tmp = target.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.replace(target)
    return target


def build_local_files(objectives: dict, official_dir: Path = OFFICIAL_DIR) -> list[str]:
    """Build items.json and acronyms.json from the downloaded PDF. Returns notices for the learner."""
    source = pdf_path(official_dir)
    notices: list[str] = []
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    if digest != OBJECTIVES_SHA256:
        notices.append("CompTIA's objectives PDF has changed since this course was written. Item lists were "
                       "rebuilt where they still match; check the course for an update.")
    items, problems = build_items(objectives, source)
    if problems:
        notices.append(f"{len(problems)} sub-objective item list(s) could not be matched in the objectives PDF "
                       "and are shown as headings only.")
    (official_dir / "items.json").write_text(json.dumps({"sha256": digest, "items": items}, indent=1,
                                                       ensure_ascii=False), encoding="utf-8")
    acronyms = build_acronyms(source)
    (official_dir / "acronyms.json").write_text(json.dumps({"sha256": digest, "acronyms": acronyms}, indent=1,
                                                          ensure_ascii=False), encoding="utf-8")
    return notices


def ensure(objectives: dict, official_dir: Path = OFFICIAL_DIR, allow_download: bool = True) -> list[str]:
    """Make sure the local official files exist, downloading the PDF once if needed. Never raises: a
    failure is reported as a notice and the course runs without the official item lists."""
    if (official_dir / "items.json").exists() and (official_dir / "acronyms.json").exists():
        return []
    try:
        if not pdf_path(official_dir).exists():
            if not allow_download:
                return ["The official objectives have not been downloaded yet. Run: python scripts/fetch_official.py"]
            download(official_dir)
        return build_local_files(objectives, official_dir)
    except Exception as e:  # noqa: BLE001 - any failure leaves the course usable without the lists
        return [f"The official CompTIA objectives could not be downloaded ({type(e).__name__}). The course still "
                "works; run python scripts/fetch_official.py when you are online to add the official item lists "
                "and acronyms."]


def load_items(official_dir: Path = OFFICIAL_DIR) -> dict[str, list]:
    path = official_dir / "items.json"
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("items", {})
    except (OSError, ValueError):
        return {}


def load_acronyms(official_dir: Path = OFFICIAL_DIR) -> list[dict]:
    path = official_dir / "acronyms.json"
    if not path.exists():
        return []
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("acronyms", [])
    except (OSError, ValueError):
        return []
