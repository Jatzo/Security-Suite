# SPDX-License-Identifier: GPL-3.0-only
# Additional terms apply under GPLv3 section 7: see NOTICE.md.
"""The walkthrough slideshows (static/walkthrough/*.html) must load their files and follow the house rules."""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "static" / "walkthrough"
DECKS = sorted(p for p in SRC.glob("*.html"))
EM_DASH = chr(0x2014)
EN_DASH = chr(0x2013)


def test_there_is_at_least_the_firewall_deck():
    assert (SRC / "firewall.html").exists() and (SRC / "deck.js").exists() and (SRC / "deck.css").exists()


@pytest.mark.parametrize("page", DECKS, ids=lambda p: p.stem)
def test_deck_references_exist_and_slides_have_steps(page):
    html = page.read_text(encoding="utf-8")
    for ref in re.findall(r'(?:href|src)="([^"#:]+\.(?:css|js))"', html):
        assert (SRC / ref).exists(), f"{page.name} refers to missing {ref}"
    assert "<style" not in html and not re.search(r"<script(?![^>]*\ssrc=)", html), "inline script or style is blocked by the CSP"
    assert html.count('class="slide"') >= 5
    for needed in ('id="prev"', 'id="next"', 'id="play"', 'id="count"', 'id="dots"', 'id="caption"'):
        assert needed in html, f"{page.name} is missing {needed}"
    # Every slide is either revealed by data-step or drawn by the deck's own script.
    js = (SRC / f"{page.stem}.js").read_text(encoding="utf-8")
    for sid in re.findall(r'<section class="slide" data-id="([^"]+)"', html):
        block = re.search(rf'data-id="{re.escape(sid)}".*?(?=<section class="slide"|<footer)', html, re.S).group(0)
        assert "data-step=" in block or re.search(rf"\b{re.escape(sid)}\b", js), f"{page.name}: slide {sid} has no steps"


@pytest.mark.parametrize("page", DECKS, ids=lambda p: p.stem)
def test_deck_text_follows_the_writing_rules(page):
    names = {page.name, f"{page.stem}.js", f"{page.stem}.css"}
    text = "".join((SRC / n).read_text(encoding="utf-8") for n in names if (SRC / n).exists())
    assert EM_DASH not in text, "em dash"
    assert not re.search(rf"\s{EN_DASH}\s", text), "spaced en dash"
    assert not re.search(r">[^<]*[A-Za-z]!(?:\s|<)", page.read_text(encoding="utf-8")), "exclamation mark in visible text"


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed")
@pytest.mark.parametrize("script", sorted(SRC.glob("*.js")), ids=lambda p: p.stem)
def test_scripts_parse(script, tmp_path):
    copy = tmp_path / (script.stem + ".js")
    copy.write_text(script.read_text(encoding="utf-8"), encoding="utf-8")
    subprocess.run(["node", "--check", str(copy)], check=True, capture_output=True, timeout=30)


def test_decks_are_served_by_the_app(client):
    for page in DECKS:
        r = client.get(f"/static/walkthrough/{page.name}")
        assert r.status_code == 200
        assert "script-src 'self'" in r.headers["Content-Security-Policy"]
