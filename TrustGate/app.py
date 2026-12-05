"""TrustGate — Domain & Security Assessment Flask Application."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from flask import Flask, flash, g, jsonify, redirect, render_template, request, session, url_for

from auth import (
    clear_session,
    get_or_create_secret_key,
    hash_password,
    login_required,
    set_logged_in_user,
    validate_registration,
    verify_password,
)
from database.db import (
    create_user,
    get_overview_stats,
    get_scan_by_id,
    get_user_by_id,
    get_user_by_identifier,
    init_db,
    list_recent_scans,
    save_scan,
)
from tools.dns_checker import check_dns_records
from tools.domain_info import check_domain_info
from tools.ip_resolver import resolve_ip_addresses
from tools.scanner import run_full_assessment
from tools.subdomain_checker import discover_subdomains
from tools.web_checker import check_cookie_security, check_security_headers
from tools.web_scanner import run_web_assessment

BASE_DIR = Path(__file__).resolve().parent

app = Flask(__name__)
app.config["SECRET_KEY"] = get_or_create_secret_key(BASE_DIR / "database" / ".secret_key")
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

init_db()


def _safe_next_url(candidate: str | None) -> str:
    """Allow only local relative redirect paths to prevent open redirects."""
    if candidate and candidate.startswith("/") and not candidate.startswith("//"):
        return candidate
    return url_for("overview")


@app.before_request
def load_authenticated_user() -> None:
    """Attach the logged-in user record from SQLite to flask.g."""
    user_id = session.get("user_id")
    if user_id is None:
        g.current_user = None
        return
    user = get_user_by_id(int(user_id))
    if user is None:
        session.clear()
        g.current_user = None
        return
    g.current_user = user


@app.context_processor
def inject_user() -> dict[str, Any]:
    """Expose current_user to all Jinja templates."""
    return {"current_user": g.get("current_user")}


@app.route("/register", methods=["GET", "POST"])
def register():
    """Register a new TrustGate user account in SQLite."""
    if g.current_user is not None:
        return redirect(url_for("overview"))

    form_data = {"username": "", "email": ""}
    if request.method == "POST":
        username = request.form.get("username", "")
        email = request.form.get("email", "")
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")
        form_data = {"username": username.strip(), "email": email.strip()}

        errors = validate_registration(username, email, password, confirm_password)
        if not errors:
            if get_user_by_identifier(username) is not None:
                errors.append("That username is already registered.")
            if get_user_by_identifier(email) is not None:
                errors.append("That email address is already registered.")

        if errors:
            for err in errors:
                flash(err, "error")
            return render_template("register.html", form_data=form_data), 400

        try:
            user = create_user(username, email, hash_password(password))
        except sqlite3.IntegrityError:
            flash("An account with that username or email already exists.", "error")
            return render_template("register.html", form_data=form_data), 400

        set_logged_in_user(user["id"])
        flash(f"Welcome to TrustGate, {user['username']}!", "success")
        return redirect(url_for("overview"))

    return render_template("register.html", form_data=form_data)


@app.route("/login", methods=["GET", "POST"])
def login():
    """Authenticate an existing TrustGate user."""
    if g.current_user is not None:
        return redirect(url_for("overview"))

    next_url = request.args.get("next") or request.form.get("next")
    identifier = ""

    if request.method == "POST":
        identifier = request.form.get("identifier", "").strip()
        password = request.form.get("password", "")

        user = get_user_by_identifier(identifier)
        if user is None or not verify_password(user["password_hash"], password):
            flash("Invalid username/email or password.", "error")
            return render_template("login.html", identifier=identifier, next_url=next_url), 401

        set_logged_in_user(user["id"])
        return redirect(_safe_next_url(next_url))

    return render_template("login.html", identifier=identifier, next_url=next_url)


@app.route("/logout", methods=["POST"])
@login_required
def logout():
    """Log out the current user and clear session."""
    clear_session()
    flash("You have been signed out.", "info")
    return redirect(url_for("login"))


@app.route("/")
@login_required
def overview() -> str:
    """Render the real accumulated Overview Dashboard from SQLite."""
    user_id = g.current_user["id"]
    stats = get_overview_stats(user_id)
    recent = list_recent_scans(limit=15, user_id=user_id)
    return render_template("overview.html", stats=stats, recent_scans=recent)


@app.route("/assess")
@login_required
def assess_workspace() -> str:
    """Render the interactive Domain Assessment Workspace."""
    user_id = g.current_user["id"]
    recent = list_recent_scans(limit=10, user_id=user_id)
    scan_id = request.args.get("scan_id", type=int)
    initial_report = get_scan_by_id(scan_id, user_id=user_id) if scan_id else None
    mode = request.args.get("mode", "domain")
    if initial_report and initial_report.get("assessment_type") == "web":
        mode = "web"
    return render_template(
        "dashboard.html",
        recent_scans=recent,
        initial_report=initial_report,
        initial_mode=mode if mode in ("domain", "web") else "domain",
    )


@app.route("/api/overview", methods=["GET"])
@login_required
def api_overview():
    """Return real overview statistics for the signed-in user."""
    user_id = g.current_user["id"]
    return jsonify({
        "stats": get_overview_stats(user_id),
        "recent_scans": list_recent_scans(limit=15, user_id=user_id),
    })


@app.route("/api/assess", methods=["POST"])
@login_required
def api_assess():
    """Run all 4 domain assessment tools for the submitted domain."""
    payload = request.get_json(silent=True) or {}
    raw_domain = payload.get("domain") or request.form.get("domain", "")
    try:
        report = run_full_assessment(raw_domain)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        return jsonify({"error": f"Assessment failed unexpectedly: {exc}"}), 500

    scan_id = save_scan(report, user_id=g.current_user["id"])
    report["scan_id"] = scan_id
    return jsonify(report)


@app.route("/api/assess-web", methods=["POST"])
@login_required
def api_assess_web():
    """Run HTTP Security Headers and Cookie Security checks for a web target URL."""
    payload = request.get_json(silent=True) or {}
    raw_url = payload.get("url") or request.form.get("url", "")
    try:
        report = run_web_assessment(raw_url)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        return jsonify({"error": f"Website assessment failed unexpectedly: {exc}"}), 500

    scan_id = save_scan(report, user_id=g.current_user["id"])
    report["scan_id"] = scan_id
    return jsonify(report)


@app.route("/api/web-tools/<tool_name>", methods=["POST"])
@login_required
def api_single_web_tool(tool_name: str):
    """Run a single website security check independently via API."""
    payload = request.get_json(silent=True) or {}
    raw_url = payload.get("url", "")
    runners = {
        "security_headers": check_security_headers,
        "cookie_security": check_cookie_security,
    }
    runner = runners.get(tool_name)
    if runner is None:
        return jsonify({"error": f"Unknown web tool '{tool_name}'."}), 404
    try:
        return jsonify(runner(raw_url))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@app.route("/api/tools/<tool_name>", methods=["POST"])
@login_required
def api_single_tool(tool_name: str):
    """Run a single domain tool independently via API."""
    payload = request.get_json(silent=True) or {}
    raw_domain = payload.get("domain", "")
    runners = {
        "domain_info": check_domain_info,
        "dns_records": check_dns_records,
        "subdomains": discover_subdomains,
        "ip_resolution": resolve_ip_addresses,
    }
    runner = runners.get(tool_name)
    if runner is None:
        return jsonify({"error": f"Unknown tool '{tool_name}'."}), 404
    try:
        return jsonify(runner(raw_domain))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@app.route("/api/history", methods=["GET"])
@login_required
def api_history():
    """Return recent scan metadata from SQLite for the signed-in user."""
    return jsonify({"scans": list_recent_scans(limit=12, user_id=g.current_user["id"])})


@app.route("/api/history/<int:scan_id>", methods=["GET"])
@login_required
def api_history_detail(scan_id: int):
    """Return a saved scan report by ID owned by the signed-in user."""
    report = get_scan_by_id(scan_id, user_id=g.current_user["id"])
    if report is None:
        return jsonify({"error": "Scan record not found."}), 404
    return jsonify(report)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
