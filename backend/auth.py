"""Authentication and Role-Based Access Control (RBAC) for FIXORA."""
from __future__ import annotations

from functools import wraps
from typing import Any, Callable

from flask import g, jsonify, redirect, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from backend.database import db_session, sanitize_user


def hash_password(plain_password: str) -> str:
    return generate_password_hash(plain_password, method="scrypt")


def verify_password(password_hash: str, plain_password: str) -> bool:
    return check_password_hash(password_hash, plain_password)


def load_current_user() -> dict | None:
    user_id = session.get("user_id")
    if not user_id:
        return None
    with db_session() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not row:
            session.clear()
            return None
        return sanitize_user(row)


def login_user_session(user: dict) -> None:
    session.clear()
    session["user_id"] = user["id"]
    session["role"] = user["role"]
    session["user_code"] = user["user_code"]
    session.permanent = True


def logout_user_session() -> None:
    session.clear()


def _wants_json() -> bool:
    return (
        request.path.startswith("/api/")
        or request.accept_mimetypes.best == "application/json"
        or request.headers.get("X-Requested-With") == "XMLHttpRequest"
    )


def login_required(fn: Callable[..., Any]) -> Callable[..., Any]:
    @wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        user = getattr(g, "user", None)
        if not user:
            if _wants_json():
                return jsonify({"error": "Authentication required"}), 401
            return redirect(url_for("login_page"))
        return fn(*args, **kwargs)

    return wrapper


def admin_required(fn: Callable[..., Any]) -> Callable[..., Any]:
    @wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        user = getattr(g, "user", None)
        if not user:
            if _wants_json():
                return jsonify({"error": "Authentication required"}), 401
            return redirect(url_for("login_page"))
        if user.get("role") != "admin":
            if _wants_json():
                return jsonify({"error": "Administrator privileges required"}), 403
            return redirect(url_for("citizen_dashboard"))
        return fn(*args, **kwargs)

    return wrapper


def citizen_required(fn: Callable[..., Any]) -> Callable[..., Any]:
    @wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        user = getattr(g, "user", None)
        if not user:
            if _wants_json():
                return jsonify({"error": "Authentication required"}), 401
            return redirect(url_for("login_page"))
        if user.get("role") not in ("citizen", "admin"):
            return jsonify({"error": "Unauthorized role"}), 403
        return fn(*args, **kwargs)

    return wrapper
