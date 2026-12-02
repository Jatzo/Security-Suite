# SPDX-License-Identifier: GPL-3.0-only
# Additional terms apply under GPLv3 section 7: see NOTICE.md.
"""The acronym quiz deck (static/acronym-deck.js) is plain JavaScript, so this runs it under Node."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed")
def test_deck_covers_every_acronym_before_repeating():
    out = subprocess.run(["node", str(ROOT / "tests" / "js" / "acronym_deck_check.mjs")],
                         capture_output=True, text=True, timeout=60, check=True).stdout
    r = json.loads(out.strip().splitlines()[-1])
    # A small made-up list (tests/js/acronym_fixture.json); the official list is not shipped with the repo.
    listed = len(json.loads((ROOT / "tests" / "js" / "acronym_fixture.json").read_text(encoding="utf-8"))["acronyms"])
    assert r["total"] == listed
    assert r["covered"] == listed, "round one must reach every acronym exactly once"
    assert r["distinctSets"] == r["sets"], "no two sets in a round may be the same"
    assert r["problems"] == 0, "each question needs 4 distinct options, one correct, none the same acronym's other meaning"
    assert r["score"] == 1 and r["finished"] is False
    assert r["resumedCurrentKept"] and r["resumedQueue"]
