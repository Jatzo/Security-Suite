# SPDX-License-Identifier: GPL-3.0-only
# Additional terms apply under GPLv3 section 7: see NOTICE.md.
"""Write a single-file copy of every walkthrough deck into docs/, for opening on its own (no server needed).

Usage:  python scripts/build_walkthroughs.py

Each deck lives in static/walkthrough/<name>.html with deck.css, deck.js and its own optional <name>.css and
<name>.js. The copy inlines those into docs/<name>-walkthrough.html. Rerun it after changing a deck."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "static" / "walkthrough"
OUT = ROOT / "docs"

LINK = re.compile(r'<link rel="stylesheet" href="([^"]+)">')
SCRIPT = re.compile(r'<script src="([^"]+)"></script>')


def inline(html: str) -> str:
    html = LINK.sub(lambda m: "<style>\n" + (SRC / m.group(1)).read_text(encoding="utf-8") + "</style>", html)
    return SCRIPT.sub(lambda m: "<script>\n" + (SRC / m.group(1)).read_text(encoding="utf-8") + "</script>", html)


def main() -> int:
    OUT.mkdir(exist_ok=True)
    for page in sorted(SRC.glob("*.html")):
        text = inline(page.read_text(encoding="utf-8"))
        if re.search(r'(?:href|src)="(?!https?:|#|data:)[^"]+\.(?:css|js)"', text):
            raise SystemExit(f"{page.name}: a stylesheet or script was left un-inlined")
        target = OUT / f"{page.stem}-walkthrough.html"
        target.write_text(text, encoding="utf-8", newline="")
        print(f"wrote {target.relative_to(ROOT)} ({len(text):,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
