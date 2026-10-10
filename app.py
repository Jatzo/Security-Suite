# SPDX-License-Identifier: GPL-3.0-only
# Additional terms apply under GPLv3 section 7: see NOTICE.md.
"""Start the Security+ SY0-701 tutor.

    python app.py              # http://127.0.0.1:8701
    python app.py --port 9000
    python app.py --open       # also open the browser

Progress is stored in progress/progress.db (override with the SECPLUS_DB environment variable).
A backup is written to progress/backups/ every time the application starts.
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
import threading
import webbrowser

from tutor import db as dbm
from tutor.api import create_app
from tutor import official
from tutor.content import ContentError, load_all, load_objectives
from tutor.engine import Tutor


def main() -> int:
    ap = argparse.ArgumentParser(description="Security+ SY0-701 tutor")
    ap.add_argument("--port", type=int, default=8701)
    ap.add_argument("--open", action="store_true", help="open the interface in a browser")
    ap.add_argument("--db", help="path to a progress database (default progress/progress.db)")
    args = ap.parse_args()
    if args.db:
        os.environ["SECPLUS_DB"] = args.db
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    log = logging.getLogger("tutor")

    # First run: download CompTIA's objectives PDF from CompTIA and build the official item lists and
    # acronyms locally. This never blocks the course; failures are shown as a notice.
    official_notices = official.ensure(load_objectives())
    for n in official_notices:
        log.warning(n)

    try:
        bundle = load_all()
    except ContentError as e:
        log.error("Course content could not be loaded: %s", e)
        return 1
    rep = bundle.report
    log.info("content: %d lessons, %d questions, %d topics", len(bundle.lessons), len(bundle.questions),
             len(bundle.topics_by_id))
    if rep.errors:
        log.warning("%d content validation error(s); invalid items are excluded. Run scripts/validate_content.py",
                    len(rep.errors))

    try:
        conn, notices = dbm.open_database()
    except dbm.DatabaseUnavailable as e:
        log.error("%s. Is the app already running? Close it and try again.", e)
        return 1
    for n in notices:
        log.warning(n)
    backup = dbm.backup(conn, label="startup")
    log.info("progress database: %s (startup backup %s)", dbm.db_path(), backup.name)

    tutor = Tutor(conn, bundle)
    app = create_app(tutor, official_notices + notices)
    url = f"http://127.0.0.1:{args.port}/"
    log.info("open %s", url)
    if args.open:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    # Threaded so the browser's parallel connections are served; API requests are serialised by a
    # lock in create_app, so the single SQLite connection is never used concurrently.
    app.run(host="127.0.0.1", port=args.port, debug=False, threaded=True, use_reloader=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
