"""Authentication helpers, validation, and route protection for TrustGate."""

from __future__ import annotations

import os
import re
import secrets
from functools import wraps
from pathlib import Path
from typing import Any, Callable

from flask import g, jsonify, redirect, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

_USERNAME_RE = re.compile(r"^[A-Za-z0-9_-]{3,32}$")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def get_or_create_secret_key(key_file: Path) -> str:
    """Return TRUSTGATE_SECRET_KEY env var or a persisted local dev secret."""
    env_key = os.environ.get("TRUSTGATE_SECRET_KEY")
    if env_key:
        return env_key

    key_file.parent.mkdir(parents=True, exist_ok=True)
    if key_file.exists():
        stored = key_file.read_text(encoding="utf-8").strip()
        if stored:
            return stored

    generated = secrets.token_hex(32)
    key_file.write_text(generated, encoding="utf-8")
    return generated


def hash_password(password: str) -> str:
    """Hash a plaintext password using Werkzeug PBKDF2/scrypt."""
    return generate_password_hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Verify a plaintext password against a stored hash."""
    return check_password_hash(password_hash, password)


def validate_registration(
    username: str,
    email: str,
    password: str,
    confirm_password: str,
) -> list[str]:
    """Validate sign-up inputs and return human-readable errors."""
    errors: list[str] = []
    clean_user = username.strip()
    clean_email = email.strip()

    if not _USERNAME_RE.match(clean_user):
        errors.append("Username must be 3–32 characters using letters, numbers, '-' or '_'.")
    if not _EMAIL_RE.match(clean_email):
        errors.append("Please enter a valid email address.")
    if len(password) < 8 or not password.strip():
        errors.append("Password must be at least 8 non-whitespace characters long.")
    if password != confirm_password:
        errors.append("Password and confirmation do not match.")
    return errors


def login_required(view: Callable[..., Any]) -> Callable[..., Any]:
    """Protect HTML routes (redirect to login) and API routes (401 JSON)."""

    @wraps(view)
    def wrapped(*args: Any, **kwargs: Any) -> Any:
        if g.get("current_user") is None:
            if request.path.startswith("/api/"):
                return jsonify({"error": "Authentication required."}), 401
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)

    return wrapped


def set_logged_in_user(user_id: int) -> None:
    """Store authenticated user ID in session cleanly."""
    session.clear()
    session["user_id"] = user_id


def clear_session() -> None:
    """Clear the current user session."""
    session.clear()
