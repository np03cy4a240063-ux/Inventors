"""SQLite storage for TrustGate users and domain assessment history."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DB_PATH = Path(__file__).resolve().parent / "trustgate.db"


def _connect(db_path: Path | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path or DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    """Safely add a column to an existing SQLite table if missing."""
    existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in existing:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def init_db(db_path: Path | None = None) -> None:
    """Create and migrate TrustGate SQLite tables."""
    target = db_path or DB_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    with _connect(target) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS domain_scans (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
                assessment_type TEXT NOT NULL DEFAULT 'domain',
                domain TEXT NOT NULL,
                scanned_at TEXT NOT NULL,
                duration_ms INTEGER NOT NULL,
                expiry_state TEXT,
                dns_records_count INTEGER NOT NULL DEFAULT 0,
                subdomains_count INTEGER NOT NULL DEFAULT 0,
                ip_addresses_count INTEGER NOT NULL DEFAULT 0,
                findings_high INTEGER NOT NULL DEFAULT 0,
                findings_medium INTEGER NOT NULL DEFAULT 0,
                report_json TEXT NOT NULL
            )
            """
        )
        _ensure_column(conn, "domain_scans", "user_id", "INTEGER")
        _ensure_column(conn, "domain_scans", "assessment_type", "TEXT NOT NULL DEFAULT 'domain'")
        _ensure_column(conn, "domain_scans", "findings_high", "INTEGER NOT NULL DEFAULT 0")
        _ensure_column(conn, "domain_scans", "findings_medium", "INTEGER NOT NULL DEFAULT 0")
        conn.commit()


def create_user(
    username: str,
    email: str,
    password_hash: str,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Insert a new user record and return the public user dict."""
    init_db(db_path)
    created_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    clean_username = username.strip()
    clean_email = email.strip().lower()

    with _connect(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO users (username, email, password_hash, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (clean_username, clean_email, password_hash, created_at),
        )
        conn.commit()
        user_id = int(cursor.lastrowid)

    return {
        "id": user_id,
        "username": clean_username,
        "email": clean_email,
        "created_at": created_at,
    }


def get_user_by_identifier(identifier: str, db_path: Path | None = None) -> dict[str, Any] | None:
    """Look up a user by exact username (case-insensitive) or email."""
    init_db(db_path)
    needle = identifier.strip()
    if not needle:
        return None
    with _connect(db_path) as conn:
        row = conn.execute(
            """
            SELECT id, username, email, password_hash, created_at
            FROM users
            WHERE LOWER(username) = LOWER(?) OR LOWER(email) = LOWER(?)
            LIMIT 1
            """,
            (needle, needle),
        ).fetchone()
    return dict(row) if row else None


def get_user_by_id(user_id: int, db_path: Path | None = None) -> dict[str, Any] | None:
    """Fetch public user fields by primary key."""
    init_db(db_path)
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT id, username, email, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
    return dict(row) if row else None


def save_scan(
    report: dict[str, Any],
    user_id: int | None = None,
    db_path: Path | None = None,
) -> int:
    """Persist a completed domain or website assessment report and return its row ID."""
    init_db(db_path)
    summary = report.get("summary", {})
    findings = report.get("findings", [])
    assessment_type = report.get("assessment_type", "domain")
    high_count = sum(1 for f in findings if f.get("severity") == "high")
    medium_count = sum(1 for f in findings if f.get("severity") == "medium")

    if assessment_type == "web":
        status_label = f"HTTP {summary.get('http_status', 'N/A')}"
        ip_count = len(report.get("resolved_ips", []))
    else:
        status_label = summary.get("expiry_state", "Unavailable")
        ip_count = int(summary.get("ip_addresses_count", 0))

    with _connect(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO domain_scans (
                user_id, assessment_type, domain, scanned_at, duration_ms, expiry_state,
                dns_records_count, subdomains_count, ip_addresses_count,
                findings_high, findings_medium, report_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                assessment_type,
                report["domain"],
                report["scanned_at"],
                int(report.get("duration_ms", 0)),
                status_label,
                int(summary.get("dns_records_count", 0)),
                int(summary.get("subdomains_count", 0)),
                ip_count,
                high_count,
                medium_count,
                json.dumps(report),
            ),
        )
        conn.commit()
        return int(cursor.lastrowid)


def list_recent_scans(
    limit: int = 12,
    user_id: int | None = None,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    """Return metadata for the most recent domain and website assessments."""
    init_db(db_path)
    with _connect(db_path) as conn:
        if user_id is not None:
            rows = conn.execute(
                """
                SELECT id, assessment_type, domain, scanned_at, duration_ms, expiry_state,
                       dns_records_count, subdomains_count, ip_addresses_count,
                       findings_high, findings_medium
                FROM domain_scans
                WHERE user_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (user_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT id, assessment_type, domain, scanned_at, duration_ms, expiry_state,
                       dns_records_count, subdomains_count, ip_addresses_count,
                       findings_high, findings_medium
                FROM domain_scans
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
    return [dict(row) for row in rows]


def get_scan_by_id(
    scan_id: int,
    user_id: int | None = None,
    db_path: Path | None = None,
) -> dict[str, Any] | None:
    """Load a full saved assessment report by ID (scoped to user_id when provided)."""
    init_db(db_path)
    with _connect(db_path) as conn:
        if user_id is not None:
            row = conn.execute(
                "SELECT id, report_json FROM domain_scans WHERE id = ? AND user_id = ?",
                (scan_id, user_id),
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT id, report_json FROM domain_scans WHERE id = ?",
                (scan_id,),
            ).fetchone()
    if not row:
        return None
    report = json.loads(row["report_json"])
    report["scan_id"] = row["id"]
    return report


def get_overview_stats(user_id: int, db_path: Path | None = None) -> dict[str, Any]:
    """Compute real accumulated assessment statistics for the Overview dashboard."""
    init_db(db_path)
    with _connect(db_path) as conn:
        agg = conn.execute(
            """
            SELECT
                COUNT(*) AS total_scans,
                SUM(CASE WHEN assessment_type = 'domain' THEN 1 ELSE 0 END) AS domain_scans_count,
                SUM(CASE WHEN assessment_type = 'web' THEN 1 ELSE 0 END) AS web_scans_count,
                COUNT(DISTINCT domain) AS unique_targets,
                COALESCE(SUM(dns_records_count), 0) AS total_dns_records,
                COALESCE(SUM(subdomains_count), 0) AS total_subdomains,
                COALESCE(SUM(ip_addresses_count), 0) AS total_ips,
                COALESCE(SUM(findings_high), 0) AS total_high_findings,
                COALESCE(SUM(findings_medium), 0) AS total_medium_findings,
                MAX(scanned_at) AS last_scan_at
            FROM domain_scans
            WHERE user_id = ?
            """,
            (user_id,),
        ).fetchone()

        expiry_rows = conn.execute(
            """
            SELECT COALESCE(expiry_state, 'Unavailable') AS state, COUNT(*) AS cnt
            FROM domain_scans
            WHERE user_id = ? AND assessment_type = 'domain'
            GROUP BY COALESCE(expiry_state, 'Unavailable')
            """,
            (user_id,),
        ).fetchall()

    stats = dict(agg) if agg else {}
    stats["domain_scans_count"] = stats.get("domain_scans_count") or 0
    stats["web_scans_count"] = stats.get("web_scans_count") or 0
    stats["expiry_breakdown"] = {row["state"]: row["cnt"] for row in expiry_rows}
    return stats
