# SPDX-License-Identifier: GPL-3.0-only
# Additional terms apply under GPLv3 section 7: see NOTICE.md.
"""Download CompTIA's SY0-701 objectives PDF and build the local official files.

    python scripts/fetch_official.py           # download if missing, then build
    python scripts/fetch_official.py --check   # also verify every sub-objective's items were found

The app does this by itself on first run. Run it by hand if you were offline at the time, or to rebuild.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tutor import official  # noqa: E402
from tutor.content import load_objectives  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="fail if any sub-objective's items were not found")
    args = parser.parse_args()
    if not official.pdf_path().exists():
        print(f"Downloading the objectives PDF from CompTIA: {official.OBJECTIVES_URL}")
        official.download()
    objectives = load_objectives()
    for topic in (t for d in objectives["domains"] for o in d["objectives"] for t in o["topics"]):
        topic.pop("items", None)
    notices = official.build_local_files(objectives)
    for notice in notices:
        print("NOTE:", notice)
    items = official.load_items()
    acronyms = official.load_acronyms()
    with_items = sum(1 for v in items.values() if v)
    print(f"Built {len(items)} sub-objectives ({with_items} with item lists) and {len(acronyms)} acronyms "
          f"in {official.OFFICIAL_DIR}")
    if args.check:
        _, problems = official.build_items(objectives, official.pdf_path())
        if problems:
            print("\n".join(problems))
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
