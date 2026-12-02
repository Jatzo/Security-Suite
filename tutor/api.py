# SPDX-License-Identifier: GPL-3.0-only
# Additional terms apply under GPLv3 section 7: see NOTICE.md.
"""Flask application: JSON API plus the static single-page interface.

Local-only by design: binds to 127.0.0.1, rejects unexpected Host headers (DNS rebinding),
requires a custom header on every state-changing request (blocks cross-site requests from other
web pages, which cannot add custom headers without a CORS preflight this server never grants)
and sends a strict Content Security Policy.
"""
from __future__ import annotations

import json
import logging
import sqlite3
import threading
from datetime import date
from pathlib import Path
from typing import Any, Callable

from flask import Flask, Response, abort, jsonify, request, send_from_directory

from . import db as dbm
from .content import ContentBundle, coverage_matrix
from .engine import Tutor, TutorError
from .markdown import render

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "static"
ALLOWED_HOSTS = {"127.0.0.1", "localhost", "[::1]"}
CSRF_HEADER = "X-Tutor-Request"

log = logging.getLogger("tutor")


def create_app(tutor: Tutor, notices: list[str] | None = None, testing: bool = False) -> Flask:
    app = Flask(__name__, static_folder=None)
    app.config["TESTING"] = testing
    app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024
    startup_notices = list(notices or [])
    db_lock = threading.RLock()  # one request touches the SQLite connection at a time

    @app.before_request
    def acquire() -> None:
        if request.path.startswith("/api/"):
            db_lock.acquire()
            request.environ["tutor.locked"] = True

    @app.teardown_request
    def release(_exc) -> None:
        # Every successful engine call commits; anything still pending here belongs to a failed request
        # and must not be committed by the next one.
        try:
            if tutor.conn.in_transaction:
                tutor.conn.rollback()
        finally:
            if request.environ.pop("tutor.locked", False):
                db_lock.release()

    @app.before_request
    def guard() -> None:
        host = (request.host or "").rsplit(":", 1)[0] if not request.host.startswith("[") else request.host.split("]")[0] + "]"
        if host not in ALLOWED_HOSTS:
            abort(403)
        if request.method in ("POST", "PUT", "DELETE", "PATCH") and request.headers.get(CSRF_HEADER) != "1":
            abort(403)

    @app.after_request
    def headers(resp: Response) -> Response:
        resp.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; style-src-attr 'unsafe-inline'; img-src 'self' data:; "
            "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["X-Frame-Options"] = "DENY"
        if request.path.startswith("/api/"):
            resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.errorhandler(TutorError)
    def tutor_error(e: TutorError):
        return jsonify({"error": str(e)}), e.status

    @app.errorhandler(TypeError)
    @app.errorhandler(ValueError)
    @app.errorhandler(OverflowError)
    @app.errorhandler(KeyError)
    @app.errorhandler(AttributeError)
    def bad_input(e: Exception):
        log.info("rejected malformed request to %s: %r", request.path, e)
        return jsonify({"error": "That request was not in the expected format."}), 400

    @app.errorhandler(403)
    def forbidden(_e):
        return jsonify({"error": "Forbidden."}), 403

    @app.errorhandler(404)
    def not_found(_e):
        return jsonify({"error": "Not found."}), 404

    @app.errorhandler(Exception)
    def unexpected(e: Exception):
        if hasattr(e, "code") and isinstance(getattr(e, "code"), int):
            return jsonify({"error": getattr(e, "description", "Request error.")}), e.code  # type: ignore[attr-defined]
        log.exception("unhandled error")
        return jsonify({"error": "Something went wrong. Your progress is safe; please try again."}), 500

    def body() -> dict[str, Any]:
        data = request.get_json(silent=True)
        if data is None:
            if request.get_data(cache=True):
                raise TutorError("Invalid JSON.")
            return {}
        if not isinstance(data, dict):
            raise TutorError("Expected a JSON object.")
        return data

    def route(rule: str, methods: list[str] | None = None) -> Callable:
        def deco(fn: Callable) -> Callable:
            app.add_url_rule(rule, fn.__name__, fn, methods=methods or ["GET"])
            return fn
        return deco

    # ------------------------------------------------------------- static
    @route("/")
    def index():
        return send_from_directory(STATIC, "index.html")

    @route("/notice")
    def notice():
        return send_from_directory(ROOT, "NOTICE.md", mimetype="text/plain; charset=utf-8")

    @route("/static/<path:name>")
    def static_file(name: str):
        return send_from_directory(STATIC, name)

    # ------------------------------------------------------------- dashboard and plan
    @route("/api/dashboard")
    def dashboard():
        return jsonify(tutor.dashboard())

    @route("/api/notices")
    def get_notices():
        rep = tutor.b.report
        return jsonify({"notices": startup_notices,
                        "content_errors": len(rep.errors), "content_warnings": len(rep.warnings)})

    @route("/api/settings", ["GET", "POST"])
    def settings():
        if request.method == "POST":
            d = body()
            rest = d.get("rest_weekday")
            rest = None if rest in (None, "", "none") else int(rest)
            tutor.update_settings(d.get("exam_date"), d.get("minutes_per_day", 120), rest, d.get("start_date"))
        return jsonify({"settings": tutor.settings(), "today": tutor.today().isoformat()})

    @route("/api/plan")
    def plan():
        return jsonify(tutor.plan_with_status())

    @route("/api/plan/rebalance", ["POST"])
    def rebalance():
        tutor.regenerate_plan("rebalanced on request")
        return jsonify(tutor.plan_with_status())

    @route("/api/plan/manual", ["POST"])
    def manual():
        tutor.mark_manual(body().get("activity", ""))
        return jsonify({"ok": True})

    # ------------------------------------------------------------- curriculum and lessons
    @route("/api/curriculum")
    def curriculum():
        levels = tutor.topic_levels()
        obj_levels = tutor.objective_levels(levels)
        statuses = {r["lesson_id"]: r["status"] for r in tutor.conn.execute("SELECT lesson_id, status FROM lesson_progress")}
        cov = {r["topic_id"]: r for r in coverage_matrix(tutor.b)}
        domains = []
        for d in tutor.b.objectives["domains"]:
            objs = []
            for o in d["objectives"]:
                lessons = [{"id": l["id"], "title": l["title"], "minutes": l["estimated_minutes"],
                            "status": statuses.get(l["id"], "not_started")}
                           for l in tutor.b.lessons if l["objective_id"] == o["id"]]
                objs.append({"id": o["id"], "title": o["title"], "level": obj_levels[o["id"]],
                             "lessons": lessons,
                             "topics": [{"id": t["id"], "name": t["name"], "level": levels[t["id"]],
                                         "questions": cov[t["id"]]["question_count"],
                                         "guide_coverage": cov[t["id"]]["guide_coverage"],
                                         "guide_pages": cov[t["id"]]["guide_pages"],
                                         "status": cov[t["id"]]["status"]} for t in o["topics"]]})
            domains.append({"id": d["id"], "name": d["name"], "weight": d["weight"], "objectives": objs})
        return jsonify({"domains": domains, "levels": tutor.analytics()["levels"]})

    @route("/api/lessons/<lesson_id>")
    def lesson(lesson_id: str):
        return jsonify(tutor.open_lesson(lesson_id))

    @route("/api/lessons/<lesson_id>/section", ["POST"])
    def lesson_section(lesson_id: str):
        d = body()
        return jsonify(tutor.record_section(lesson_id, int(d.get("index", -1)), d.get("seconds", 0)))

    @route("/api/lessons/<lesson_id>/session", ["POST"])
    def lesson_session(lesson_id: str):
        sid = tutor.start_lesson_session(lesson_id, body().get("kind", ""))
        return jsonify({"session_id": sid})

    @route("/api/lessons/<lesson_id>/explain", ["POST"])
    def lesson_explain(lesson_id: str):
        d = body()
        return jsonify(tutor.explain_prompt(lesson_id, int(d.get("index", -1)), d.get("answer", ""),
                                            d.get("self_rating")))

    # ------------------------------------------------------------- sessions
    @route("/api/sessions", ["POST"])
    def new_session():
        d = body()
        kind = d.get("kind")
        if kind == "diagnostic":
            sid = tutor.start_diagnostic()
        elif kind == "mock":
            sid = tutor.start_mock("half" if d.get("length") == "half" else "full", d.get("unseen_only") is True)
        elif kind == "practice":
            sid = tutor.start_practice(d.get("objectives") or None, d.get("domains") or None, d.get("topics") or None,
                                       d.get("n", 10), d.get("difficulty"), d.get("unseen_only") is True,
                                       d.get("quick_recall") is True)
        elif kind == "review":
            sid = tutor.start_review()
        elif kind == "domain_quiz":
            sid = tutor.start_domain_quiz(str(d.get("domain")))
        elif kind == "cumulative_quiz":
            sid = tutor.start_cumulative(int(d.get("n", 20)))
        elif kind == "daily_quiz":
            sid = tutor.start_daily_quiz()
        elif kind == "remediation":
            sid = tutor.start_remediation()
        elif kind == "pbq_practice":
            sid = tutor.start_pbq_practice()
        elif kind == "contrast":
            sid = tutor.start_contrast(d.get("chosen"), d.get("correct"), d.get("tags"))
        else:
            raise TutorError("Unknown session type.")
        return jsonify({"session_id": sid})

    @route("/api/sessions/active")
    def active_session():
        row = tutor._active_session()
        return jsonify({"session_id": row["id"] if row else None})

    @route("/api/sessions/<int:sid>")
    def get_session(sid: int):
        return jsonify(tutor.session_state(sid))

    @route("/api/sessions/<int:sid>/answer", ["POST"])
    def answer(sid: int):
        d = body()
        conf = d.get("confidence")
        return jsonify(tutor.submit_answer(sid, str(d.get("question_id", "")), d.get("response"),
                                           int(conf) if conf not in (None, "") else None, d.get("time_taken_sec"),
                                           bool(d.get("dont_know", False))))

    @route("/api/sessions/<int:sid>/reveal", ["POST"])
    def reveal(sid: int):
        return jsonify(tutor.reveal(sid, str(body().get("question_id", ""))))

    @route("/api/sessions/<int:sid>/challenge", ["POST"])
    def challenge(sid: int):
        d = body()
        return jsonify(tutor.challenge_answer(sid, str(d.get("question_id", "")), str(d.get("reason", ""))))

    @route("/api/sessions/<int:sid>/next", ["POST"])
    def next_q(sid: int):
        return jsonify(tutor.advance(sid))

    @route("/api/sessions/<int:sid>/goto", ["POST"])
    def goto(sid: int):
        return jsonify(tutor.goto(sid, int(body().get("index", -1))))

    @route("/api/sessions/<int:sid>/flag", ["POST"])
    def flag(sid: int):
        return jsonify(tutor.toggle_flag(sid, int(body().get("index", -1))))

    @route("/api/sessions/<int:sid>/finish", ["POST"])
    def finish(sid: int):
        return jsonify(tutor.finish_session(sid))

    @route("/api/sessions/<int:sid>/abandon", ["POST"])
    def abandon(sid: int):
        return jsonify(tutor.abandon(sid))

    @route("/api/sessions/<int:sid>/review")
    def review(sid: int):
        return jsonify(tutor.session_review(sid))

    @route("/api/sessions/<int:sid>/reviewed", ["POST"])
    def mark_reviewed(sid: int):
        tutor.mark_mock_reviewed(sid)
        return jsonify({"ok": True})

    @route("/api/sessions")
    def list_sessions():
        kind = request.args.get("kind")
        rows = tutor.conn.execute(
            "SELECT id, kind, status, title, created_at, completed_at, result_json FROM sessions "
            "WHERE (? IS NULL OR kind = ?) ORDER BY id DESC LIMIT 100", (kind, kind)).fetchall()
        return jsonify([{**{k: r[k] for k in ("id", "kind", "status", "title", "created_at", "completed_at")},
                         "result": json.loads(r["result_json"]) if r["result_json"] else None,
                         "first_seen": tutor.first_seen_score(r["id"]) if r["status"] == "completed" else None}
                        for r in rows])

    # ------------------------------------------------------------- revision, analytics, search
    @route("/api/review/status")
    def review_status():
        return jsonify({"due": tutor.due_topics(), "upcoming": tutor.upcoming_reviews(14),
                        "confusions": tutor.confusion_pairs(1),
                        "topic_names": {t: v["name"] for t, v in tutor.b.topics_by_id.items()}})

    @route("/api/analytics")
    def analytics():
        return jsonify(tutor.analytics())

    @route("/api/unseen")
    def unseen():
        return jsonify(tutor.unseen_summary())

    @route("/api/weak-areas")
    def weak_areas():
        return jsonify(tutor.weak_areas())

    @route("/api/search")
    def search():
        return jsonify(tutor.search(request.args.get("q", "")))

    @route("/api/notes", ["POST"])
    def add_note():
        d = body()
        return jsonify(tutor.add_note(d.get("body", ""), d.get("lesson_id"), d.get("topic_id")))

    @route("/api/notes/<int:note_id>", ["DELETE"])
    def delete_note(note_id: int):
        tutor.delete_note(note_id)
        return jsonify({"ok": True})

    @route("/api/sources")
    def sources():
        supp: dict[str, dict] = {}
        for l in tutor.b.lessons:
            for s in l["supplementary_sources"]:
                entry = supp.setdefault(s["url"], {"title": s["title"], "url": s["url"], "lessons": []})
                entry["lessons"].append(l["id"])
        rep = tutor.b.report
        return jsonify({
            "objectives_source": tutor.b.objectives["source"],
            "exam_facts": tutor.b.objectives["exam_facts"],
            "coverage": coverage_matrix(tutor.b),
            "guide_sections": tutor.b.guide_sections.get("sections", []),
            "guide_accuracy_notes": tutor.b.guide_sections.get("accuracy_notes", []),
            "guide_source": tutor.b.guide_sections.get("guide_source"),
            "official_ready": bool(tutor.b.acronyms),
            "supplementary": sorted(supp.values(), key=lambda x: x["title"]),
            "question_bank": {"total": len(tutor.b.questions),
                              "mock_only": sum(1 for q in tutor.b.questions if q.get("mock_only")),
                              "origin": "Original practice questions written for this course from the public "
                                        "objectives. They are not official CompTIA questions."},
            "validation": {"errors": rep.errors[:100], "warnings": rep.warnings[:200]},
        })

    @route("/api/guide/<int:page>")
    def guide_page(page: int):
        for p in tutor.b.guide_pages:
            if p["page"] == page:
                return jsonify(p)
        raise TutorError("No such page.", 404)

    @route("/api/exam-day-sheet")
    def exam_day_sheet():
        path = ROOT / "data" / "exam_day_sheet.md"
        if not path.exists():
            raise TutorError("The exam day sheet is missing.", 404)
        return jsonify({"html": render(path.read_text(encoding="utf-8"))})

    @route("/api/challenge-set")
    def challenge_set_questions():
        return jsonify(tutor.challenge_set())

    @route("/api/challenge-set/check", ["POST"])
    def challenge_set_check():
        d = body()
        return jsonify(tutor.challenge_check(str(d.get("id", "")), d.get("choices")))

    @route("/api/acronym-study")
    def acronym_study():
        return jsonify(tutor.acronym_study())

    @route("/api/exam-technique")
    def exam_technique():
        path = ROOT / "data" / "exam_technique.md"
        if not path.exists():
            raise TutorError("Exam technique notes are missing.", 404)
        return jsonify({"html": render(path.read_text(encoding="utf-8"))})

    # ------------------------------------------------------------- backup, export, import
    @route("/api/backups", ["GET", "POST"])
    def backups():
        if request.method == "POST":
            p = dbm.backup(tutor.conn, label="manual")
            return jsonify({"created": p.name})
        return jsonify([{"name": b.name, "size": b.stat().st_size} for b in dbm.list_backups()])

    @route("/api/backups/restore", ["POST"])
    def restore():
        d = body()
        if d.get("confirm") is not True:
            raise TutorError("Restoring replaces current progress. Confirm to continue.")
        safety = dbm.restore_backup(tutor.conn, str(d.get("name", "")))
        return jsonify({"restored": d.get("name"), "safety_backup": safety.name})

    @route("/api/export")
    def export():
        data = dbm.export_progress(tutor.conn)
        name = f"secplus-progress-{date.today().isoformat()}.json"
        return Response(json.dumps(data, indent=1), mimetype="application/json",
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})

    @route("/api/import", ["POST"])
    def import_progress():
        d = body()
        if d.get("confirm") is not True:
            raise TutorError("Importing replaces current progress. Confirm to continue.")
        try:
            safety = dbm.import_progress(tutor.conn, d.get("data"))
        except (ValueError, TypeError, sqlite3.DatabaseError) as e:
            raise TutorError(f"Import failed and nothing was changed: {e}") from e
        return jsonify({"imported": True, "safety_backup": safety.name})

    return app


def build_tutor(bundle: ContentBundle, conn) -> Tutor:  # pragma: no cover - thin wrapper
    return Tutor(conn, bundle)
