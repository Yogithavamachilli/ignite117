"""FIXORA — AI-Powered Civic Complaint Management Platform (Vizianagaram, AP).

Main Flask server providing web UI pages and secured JSON REST APIs backed by
SQLite, multilingual TF-IDF + LSA duplicate detection, and Haversine DBSCAN
geographic clustering.
"""
from __future__ import annotations

import csv
import io
import json
import re
import uuid
from collections import Counter
from datetime import timedelta
from pathlib import Path
from typing import Any

from flask import (
    Flask,
    Response,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    send_from_directory,
    url_for,
)
from PIL import Image
from werkzeug.utils import secure_filename

from backend.ai_engine import (
    calculate_priority,
    cluster_by_threshold,
    detect_language,
    evaluate_duplicate_detection,
    find_duplicate_candidates,
    preprocess_text,
    run_dbscan_clustering,
)
from backend.auth import (
    admin_required,
    citizen_required,
    hash_password,
    load_current_user,
    login_required,
    login_user_session,
    logout_user_session,
    verify_password,
)
from backend.config import (
    ALLOWED_CORS_ORIGINS,
    ALLOWED_IMAGE_EXTENSIONS,
    CATEGORIES,
    CATEGORY_COLORS,
    DB_PATH,
    DEBUG_MODE,
    DEFAULT_DBSCAN_EPS_METERS,
    DEFAULT_DBSCAN_MIN_SAMPLES,
    DEFAULT_GEO_RADIUS_METERS,
    DEFAULT_SIMILARITY_THRESHOLD,
    HOST,
    MAX_UPLOAD_SIZE_BYTES,
    PORT,
    SECRET_KEY,
    STATUSES,
    UPLOADS_DIR,
    VZM_CENTER_LAT,
    VZM_CENTER_LON,
)
from backend.database import db_session, get_table_counts, init_db, sanitize_user, utc_now_iso
from backend.generate_dataset import DEMO_USERS, NEIGHBORHOODS
from backend.seed import seed_database


def create_app() -> Flask:
    app = Flask(__name__)
    app.secret_key = SECRET_KEY
    app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_SIZE_BYTES
    app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=12)
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

    # Ensure database schema exists (DO NOT auto-reset on startup!)
    init_db(DB_PATH)
    # Only populate if completely empty so first-time launch works immediately
    with db_session(DB_PATH) as conn:
        user_cnt = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    if user_cnt == 0:
        seed_database(DB_PATH, reset=False)

    @app.before_request
    def _load_user() -> None:
        g.user = load_current_user()

    @app.after_request
    def _security_and_cors(resp: Response) -> Response:
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "SAMEORIGIN"
        origin = request.headers.get("Origin")
        if origin and origin in ALLOWED_CORS_ORIGINS:
            resp.headers["Access-Control-Allow-Origin"] = origin
            resp.headers["Access-Control-Allow-Credentials"] = "true"
            resp.headers["Access-Control-Allow-Headers"] = "Content-Type, X-Requested-With"
            resp.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
        return resp

    @app.errorhandler(413)
    def _too_large(_e: Any):
        return jsonify({"error": "File is too large. Maximum allowed photo size is 5 MB."}), 413

    # ------------------------------------------------------------------
    # Helper utilities
    # ------------------------------------------------------------------
    def _save_validated_photo(file_storage: Any) -> tuple[str | None, str | None, str | None]:
        """Validate JPG/JPEG/PNG upload using extension + Pillow magic verification."""
        if not file_storage or not file_storage.filename:
            return None, None, None
        orig = secure_filename(file_storage.filename)
        if "." not in orig:
            return None, None, "Invalid file name. Please upload a JPG, JPEG, or PNG image."
        ext = orig.rsplit(".", 1)[1].lower()
        if ext not in ALLOWED_IMAGE_EXTENSIONS:
            return None, None, "Unsupported file type. Only JPG, JPEG, and PNG images are allowed."

        raw = file_storage.read()
        if len(raw) > MAX_UPLOAD_SIZE_BYTES:
            return None, None, "Photo exceeds maximum size of 5 MB."
        if len(raw) < 100:
            return None, None, "Uploaded image file appears empty or corrupted."

        try:
            with Image.open(io.BytesIO(raw)) as img:
                img.verify()
                fmt = (img.format or "").upper()
                if fmt not in ("JPEG", "PNG"):
                    return None, None, "Uploaded file content is not a valid JPEG or PNG image."
        except Exception:
            return None, None, "Could not verify image file. Please upload a valid JPG or PNG photo."

        UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
        safe_ext = "jpg" if ext in ("jpg", "jpeg") else "png"
        fname = f"{uuid.uuid4().hex}.{safe_ext}"
        (UPLOADS_DIR / fname).write_bytes(raw)
        return f"/uploads/{fname}", orig, None

    def _safe_float(val: Any, default: float) -> float:
        try:
            return float(val)
        except (TypeError, ValueError):
            return default

    def _safe_int(val: Any, default: int) -> int:
        try:
            return int(val)
        except (TypeError, ValueError):
            return default

    def _clean_text(val: Any, max_len: int = 1200) -> str:
        text = str(val or "").strip()
        text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)
        return text[:max_len]

    def _notify_user(conn: Any, user_id: int, complaint_id: int | None, title: str, message: str, notif_type: str = "info") -> None:
        conn.execute(
            """
            INSERT INTO notifications (user_id, complaint_id, title, message, notif_type, is_read, created_at)
            VALUES (?, ?, ?, ?, ?, 0, ?)
            """,
            (user_id, complaint_id, title, message, notif_type, utc_now_iso()),
        )

    def _next_complaint_code(conn: Any) -> str:
        row = conn.execute("SELECT MAX(id) FROM complaints").fetchone()
        next_num = (row[0] or 0) + 1
        while True:
            code = f"FXR-{next_num:04d}"
            exists = conn.execute("SELECT 1 FROM complaints WHERE complaint_code = ?", (code,)).fetchone()
            if not exists:
                return code
            next_num += 1

    # ------------------------------------------------------------------
    # Web Page Routes
    # ------------------------------------------------------------------
    @app.route("/")
    def index():
        if not g.user:
            return redirect(url_for("login_page"))
        if g.user["role"] == "admin":
            return redirect(url_for("admin_dashboard"))
        return redirect(url_for("citizen_dashboard"))

    @app.route("/login")
    def login_page():
        if g.user:
            return redirect(url_for("admin_dashboard" if g.user["role"] == "admin" else "citizen_dashboard"))
        return render_template("login.html")

    @app.route("/citizen")
    @login_required
    def citizen_dashboard():
        return render_template(
            "citizen_dashboard.html",
            user=g.user,
            categories=CATEGORIES,
            category_colors=CATEGORY_COLORS,
            neighborhoods=NEIGHBORHOODS,
            vzm_center={"lat": VZM_CENTER_LAT, "lon": VZM_CENTER_LON},
        )

    @app.route("/admin")
    @admin_required
    def admin_dashboard():
        return render_template(
            "admin_dashboard.html",
            user=g.user,
            categories=CATEGORIES,
            category_colors=CATEGORY_COLORS,
            statuses=STATUSES,
            neighborhoods=NEIGHBORHOODS,
            vzm_center={"lat": VZM_CENTER_LAT, "lon": VZM_CENTER_LON},
            defaults={
                "similarity_threshold": DEFAULT_SIMILARITY_THRESHOLD,
                "geo_radius": DEFAULT_GEO_RADIUS_METERS,
                "eps_meters": DEFAULT_DBSCAN_EPS_METERS,
                "min_samples": DEFAULT_DBSCAN_MIN_SAMPLES,
            },
        )

    @app.route("/complaints/<int:complaint_id>")
    @login_required
    def complaint_detail_page(complaint_id: int):
        return render_template(
            "complaint_detail.html",
            user=g.user,
            complaint_id=complaint_id,
            categories=CATEGORIES,
            category_colors=CATEGORY_COLORS,
            statuses=STATUSES,
        )

    @app.route("/uploads/<path:filename>")
    @login_required
    def serve_upload(filename: str):
        safe = secure_filename(filename)
        return send_from_directory(UPLOADS_DIR, safe)

    # ------------------------------------------------------------------
    # Public / Auth API Routes
    # ------------------------------------------------------------------
    @app.route("/api/health")
    def api_health():
        counts = get_table_counts(DB_PATH)
        return jsonify({"status": "ok", "app": "FIXORA", "counts": counts})

    @app.route("/api/config")
    def api_config():
        return jsonify({
            "app_name": "FIXORA",
            "city": "Vizianagaram, Andhra Pradesh",
            "center": {"lat": VZM_CENTER_LAT, "lon": VZM_CENTER_LON},
            "categories": CATEGORIES,
            "category_colors": CATEGORY_COLORS,
            "statuses": STATUSES,
            "neighborhoods": NEIGHBORHOODS,
            "synthetic_notice": "All preloaded accounts, complaints, coordinates, and demo photos are synthetic demonstration records.",
        })

    @app.route("/api/demo/accounts")
    def api_demo_accounts():
        """Return safe synthetic demo account list (never returns password hashes)."""
        public_list = [
            {
                "user_code": u["user_code"],
                "full_name": u["full_name"],
                "email": u["email"],
                "phone": u["phone"],
                "role": u["role"],
                "neighborhood": u["neighborhood"],
                "preferred_language": u["preferred_language"],
                "is_synthetic": True,
            }
            for u in DEMO_USERS
        ]
        return jsonify({"accounts": public_list})

    @app.route("/api/auth/login", methods=["POST"])
    def api_login():
        data = request.get_json(silent=True) or {}
        identifier = _clean_text(data.get("email") or data.get("identifier") or "", 160).lower()
        password = str(data.get("password") or "")
        if not identifier or not password:
            return jsonify({"error": "Please enter both email/phone and password."}), 400

        with db_session(DB_PATH) as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE lower(email) = ? OR phone = ? OR lower(user_code) = ?",
                (identifier, identifier, identifier),
            ).fetchone()
            if not row or not verify_password(row["password_hash"], password):
                return jsonify({"error": "Invalid credentials. Please check your email and password."}), 401
            user = sanitize_user(row)

        login_user_session(user)
        return jsonify({
            "user": user,
            "redirect": url_for("admin_dashboard" if user["role"] == "admin" else "citizen_dashboard"),
        })

    @app.route("/api/auth/signup", methods=["POST"])
    def api_signup():
        data = request.get_json(silent=True) or {}
        full_name = _clean_text(data.get("full_name"), 120)
        email = _clean_text(data.get("email"), 160).lower()
        phone = _clean_text(data.get("phone"), 30)
        password = str(data.get("password") or "")
        neighborhood = _clean_text(data.get("neighborhood") or "RTC Complex", 100)
        pref_lang = data.get("preferred_language") if data.get("preferred_language") in ("en", "te") else "en"

        if len(full_name) < 2:
            return jsonify({"error": "Please enter your full name."}), 400
        if "@" not in email or "." not in email:
            return jsonify({"error": "Please enter a valid email address."}), 400
        if len(phone) < 8:
            return jsonify({"error": "Please enter a valid mobile number."}), 400
        if len(password) < 6:
            return jsonify({"error": "Password must be at least 6 characters long."}), 400

        with db_session(DB_PATH) as conn:
            dup = conn.execute(
                "SELECT id FROM users WHERE lower(email) = ? OR phone = ?",
                (email, phone),
            ).fetchone()
            if dup:
                return jsonify({"error": "An account with this email or mobile number already exists."}), 409

            next_num = (conn.execute("SELECT MAX(id) FROM users").fetchone()[0] or 0) + 1
            user_code = f"CIT-U{next_num:03d}"
            # ALWAYS force 'citizen' role on public self-registration (prevent privilege escalation!)
            cur = conn.execute(
                """
                INSERT INTO users (user_code, full_name, email, phone, password_hash, role, neighborhood, preferred_language, is_synthetic, created_at)
                VALUES (?, ?, ?, ?, ?, 'citizen', ?, ?, 0, ?)
                """,
                (user_code, full_name, email, phone, hash_password(password), neighborhood, pref_lang, utc_now_iso()),
            )
            row = conn.execute("SELECT * FROM users WHERE id = ?", (cur.lastrowid,)).fetchone()
            user = sanitize_user(row)

        login_user_session(user)
        return jsonify({"user": user, "redirect": url_for("citizen_dashboard")}), 201

    @app.route("/api/auth/logout", methods=["POST"])
    def api_logout():
        logout_user_session()
        return jsonify({"ok": True, "redirect": url_for("login_page")})

    @app.route("/api/auth/me")
    @login_required
    def api_me():
        return jsonify({"user": g.user})

    # ------------------------------------------------------------------
    # Citizen Dashboard, Notifications & Submission APIs
    # ------------------------------------------------------------------
    @app.route("/api/citizen/dashboard")
    @citizen_required
    def api_citizen_dashboard():
        uid = g.user["id"]
        with db_session(DB_PATH) as conn:
            my_rows = conn.execute(
                """
                SELECT c.*,
                       (SELECT COUNT(*) FROM complaint_photos p WHERE p.complaint_id = c.id) AS photo_count,
                       (SELECT rating FROM feedback f WHERE f.complaint_id = c.id AND f.user_id = ?) AS my_rating,
                       (SELECT resolution_confirmed FROM feedback f WHERE f.complaint_id = c.id AND f.user_id = ?) AS my_confirmed,
                       ig.group_code, ig.title AS group_title
                FROM complaints c
                LEFT JOIN incident_groups ig ON ig.id = c.incident_group_id
                WHERE c.user_id = ?
                ORDER BY c.created_at DESC
                """,
                (uid, uid, uid),
            ).fetchall()

            joined_rows = conn.execute(
                """
                SELECT c.id, c.complaint_code, c.title, c.category, c.status, c.neighborhood,
                       c.support_count, c.priority_level, c.created_at, c.updated_at,
                       cs.created_at AS joined_at, cs.note AS join_note,
                       ig.group_code, ig.title AS group_title
                FROM complaint_supports cs
                JOIN complaints c ON c.id = cs.complaint_id
                LEFT JOIN incident_groups ig ON ig.id = cs.incident_group_id
                WHERE cs.user_id = ? AND c.user_id != ?
                ORDER BY cs.created_at DESC
                """,
                (uid, uid),
            ).fetchall()

            notifs = conn.execute(
                "SELECT * FROM notifications WHERE user_id = ? ORDER BY created_at DESC LIMIT 30",
                (uid,),
            ).fetchall()
            unread = conn.execute(
                "SELECT COUNT(*) FROM notifications WHERE user_id = ? AND is_read = 0",
                (uid,),
            ).fetchone()[0]

            fb_rows = conn.execute(
                """
                SELECT f.*, c.complaint_code, c.title
                FROM feedback f
                JOIN complaints c ON c.id = f.complaint_id
                WHERE f.user_id = ?
                ORDER BY f.created_at DESC
                """,
                (uid,),
            ).fetchall()

        my_complaints = [dict(r) for r in my_rows]
        status_counts = Counter(c["status"] for c in my_complaints)

        return jsonify({
            "user": g.user,
            "kpis": {
                "total_submitted": len(my_complaints),
                "in_progress": status_counts.get("In Progress", 0) + status_counts.get("Assigned", 0),
                "pending": status_counts.get("Submitted", 0) + status_counts.get("Under Review", 0) + status_counts.get("Verified", 0) + status_counts.get("Reopened", 0),
                "resolved": status_counts.get("Resolved", 0),
                "joined_incidents": len(joined_rows),
                "unread_notifications": unread,
            },
            "complaints": my_complaints,
            "joined_incidents": [dict(r) for r in joined_rows],
            "notifications": [dict(n) for n in notifs],
            "feedback_history": [dict(f) for f in fb_rows],
        })

    @app.route("/api/complaints/my")
    @citizen_required
    def api_my_complaints():
        uid = g.user["id"]
        with db_session(DB_PATH) as conn:
            rows = conn.execute(
                "SELECT * FROM complaints WHERE user_id = ? ORDER BY created_at DESC",
                (uid,),
            ).fetchall()
        return jsonify({"complaints": [dict(r) for r in rows]})

    @app.route("/api/notifications")
    @login_required
    def api_notifications():
        uid = g.user["id"]
        with db_session(DB_PATH) as conn:
            rows = conn.execute(
                "SELECT * FROM notifications WHERE user_id = ? ORDER BY created_at DESC LIMIT 50",
                (uid,),
            ).fetchall()
            unread = conn.execute(
                "SELECT COUNT(*) FROM notifications WHERE user_id = ? AND is_read = 0",
                (uid,),
            ).fetchone()[0]
        return jsonify({"notifications": [dict(r) for r in rows], "unread_count": unread})

    @app.route("/api/notifications/read", methods=["POST"])
    @login_required
    def api_notifications_read():
        uid = g.user["id"]
        data = request.get_json(silent=True) or {}
        notif_id = data.get("notification_id")
        with db_session(DB_PATH) as conn:
            if notif_id:
                conn.execute(
                    "UPDATE notifications SET is_read = 1 WHERE id = ? AND user_id = ?",
                    (int(notif_id), uid),
                )
            else:
                conn.execute("UPDATE notifications SET is_read = 1 WHERE user_id = ?", (uid,))
        return jsonify({"ok": True})

    # ------------------------------------------------------------------
    # AI Live Duplicate Check + Complaint Submission
    # ------------------------------------------------------------------
    @app.route("/api/ai/check-duplicates", methods=["POST"])
    @login_required
    def api_check_duplicates():
        data = request.get_json(silent=True) or {}
        title = _clean_text(data.get("title"), 200)
        description = _clean_text(data.get("description"), 1500)
        category = _clean_text(data.get("category"), 80)
        lat = _safe_float(data.get("latitude"), VZM_CENTER_LAT)
        lon = _safe_float(data.get("longitude"), VZM_CENTER_LON)
        threshold = min(0.90, max(0.25, _safe_float(data.get("threshold"), DEFAULT_SIMILARITY_THRESHOLD)))
        geo_radius = min(3000.0, max(100.0, _safe_float(data.get("geo_radius_meters"), DEFAULT_GEO_RADIUS_METERS)))

        if len(f"{title} {description}".strip()) < 6:
            return jsonify({"candidates": [], "detected_language": "en"})

        with db_session(DB_PATH) as conn:
            rows = conn.execute(
                """
                SELECT id, complaint_code, title, description, normalized_text, category,
                       status, neighborhood, latitude, longitude, language, support_count,
                       incident_group_id
                FROM complaints
                WHERE status != 'Rejected'
                """
            ).fetchall()
            existing = [dict(r) for r in rows]

        candidates = find_duplicate_candidates(
            new_complaint={
                "title": title,
                "description": description,
                "category": category,
                "latitude": lat,
                "longitude": lon,
            },
            existing_complaints=existing,
            threshold=threshold,
            geo_radius_meters=geo_radius,
            top_k=5,
        )
        return jsonify({
            "detected_language": detect_language(f"{title} {description}"),
            "normalized_preview": preprocess_text(description, title, ""),
            "threshold": threshold,
            "geo_radius_meters": geo_radius,
            "candidates": candidates,
        })

    @app.route("/api/complaints", methods=["POST"])
    @citizen_required
    def api_create_complaint():
        is_multipart = request.content_type and "multipart/form-data" in request.content_type.lower()
        data = request.form if is_multipart else (request.get_json(silent=True) or {})

        title = _clean_text(data.get("title"), 200)
        description = _clean_text(data.get("description"), 1500)
        category = _clean_text(data.get("category"), 80)
        neighborhood = _clean_text(data.get("neighborhood") or "RTC Complex", 100)
        location_desc = _clean_text(data.get("location_description"), 240)
        idempotency_key = _clean_text(data.get("idempotency_key"), 100) or None

        lat = _safe_float(data.get("latitude"), VZM_CENTER_LAT)
        lon = _safe_float(data.get("longitude"), VZM_CENTER_LON)

        if len(title) < 4:
            return jsonify({"error": "Please enter a brief title (at least 4 characters)."}), 400
        if len(description) < 10:
            return jsonify({"error": "Please provide a clearer description (at least 10 characters)."}), 400
        if category not in CATEGORIES:
            return jsonify({"error": "Please select a valid complaint category."}), 400
        if not (17.85 <= lat <= 18.35 and 83.15 <= lon <= 83.65):
            return jsonify({"error": "Coordinates appear outside the Vizianagaram service area."}), 400

        # Validate optional photo upload before touching DB
        photo_path = photo_orig = None
        if is_multipart and "photo" in request.files and request.files["photo"].filename:
            photo_path, photo_orig, err = _save_validated_photo(request.files["photo"])
            if err:
                return jsonify({"error": err}), 400

        uid = g.user["id"]
        now_iso = utc_now_iso()
        lang = detect_language(f"{title} {description}")
        norm_text = preprocess_text(description, title, "")

        with db_session(DB_PATH) as conn:
            # Guard against accidental duplicate rapid submission
            if idempotency_key:
                existing_idem = conn.execute(
                    "SELECT id, complaint_code FROM complaints WHERE idempotency_key = ?",
                    (idempotency_key,),
                ).fetchone()
                if existing_idem:
                    return jsonify({
                        "duplicate_request": True,
                        "complaint_id": existing_idem["id"],
                        "complaint_code": existing_idem["complaint_code"],
                        "message": "Complaint already submitted.",
                    }), 200

            code = _next_complaint_code(conn)
            prio = calculate_priority(
                description=description,
                category=category,
                neighborhood=neighborhood,
                location_description=location_desc,
                support_count=1,
                cluster_size=1,
                created_at=now_iso,
            )

            cur = conn.execute(
                """
                INSERT INTO complaints
                (complaint_code, user_id, title, description, normalized_text, category, language,
                 status, priority_score, priority_level, neighborhood, location_description,
                 latitude, longitude, incident_group_id, ground_truth_label, is_recurring,
                 support_count, resolution_notes, assigned_to, is_synthetic, idempotency_key,
                 created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'Submitted', ?, ?, ?, ?, ?, ?, NULL, NULL, 0, 1, '', '', 0, ?, ?, ?)
                """,
                (
                    code, uid, title, description, norm_text, category, lang,
                    prio["score"], prio["level"], neighborhood, location_desc,
                    round(lat, 6), round(lon, 6), idempotency_key, now_iso, now_iso,
                ),
            )
            new_cid = cur.lastrowid

            if photo_path:
                conn.execute(
                    """
                    INSERT INTO complaint_photos (complaint_id, file_path, original_name, caption, is_synthetic, uploaded_at)
                    VALUES (?, ?, ?, 'Citizen uploaded evidence photo', 0, ?)
                    """,
                    (new_cid, photo_path, photo_orig or "photo.jpg", now_iso),
                )

            conn.execute(
                """
                INSERT INTO status_history (complaint_id, old_status, new_status, changed_by, note, created_at)
                VALUES (?, NULL, 'Submitted', ?, 'Complaint submitted via FIXORA citizen portal.', ?)
                """,
                (new_cid, uid, now_iso),
            )

            # Run real AI duplicate detection against existing complaints
            other_rows = conn.execute(
                """
                SELECT id, complaint_code, title, description, normalized_text, category,
                       status, neighborhood, latitude, longitude, language, support_count,
                       incident_group_id
                FROM complaints
                WHERE id != ? AND status != 'Rejected'
                """,
                (new_cid,),
            ).fetchall()
            candidates = find_duplicate_candidates(
                new_complaint={
                    "title": title,
                    "description": description,
                    "category": category,
                    "latitude": lat,
                    "longitude": lon,
                },
                existing_complaints=[dict(r) for r in other_rows],
                threshold=DEFAULT_SIMILARITY_THRESHOLD,
                geo_radius_meters=DEFAULT_GEO_RADIUS_METERS,
                top_k=5,
            )

            for cand in candidates:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO duplicate_suggestions
                    (source_complaint_id, target_complaint_id, incident_group_id,
                     semantic_score, geo_distance_meters, geo_score, combined_score,
                     explanation, status, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Pending', ?)
                    """,
                    (
                        new_cid,
                        cand["complaint_id"],
                        cand.get("incident_group_id"),
                        cand["semantic_score"],
                        cand["geo_distance_meters"],
                        cand["geo_score"],
                        cand["combined_score"],
                        cand["explanation"],
                        now_iso,
                    ),
                )

            _notify_user(
                conn,
                uid,
                new_cid,
                f"Complaint {code} Submitted",
                f"Your {category} report in {neighborhood} has been registered.",
                "submission",
            )
            if candidates:
                top = candidates[0]
                _notify_user(
                    conn,
                    uid,
                    new_cid,
                    "Possible Duplicate Incident Found",
                    f"AI found a {int(round(top['combined_score']*100))}% match with {top['complaint_code']} ({top['title']}). You can join it to boost priority.",
                    "duplicate",
                )

            row = conn.execute("SELECT * FROM complaints WHERE id = ?", (new_cid,)).fetchone()

        return jsonify({
            "complaint": dict(row),
            "priority_breakdown": prio,
            "duplicate_candidates": candidates,
        }), 201

    @app.route("/api/complaints/<int:complaint_id>/join", methods=["POST"])
    @citizen_required
    def api_join_incident(complaint_id: int):
        uid = g.user["id"]
        data = request.get_json(silent=True) or {}
        note = _clean_text(data.get("note") or "Experiencing the same civic issue.", 300)
        source_complaint_id = data.get("source_complaint_id")
        now_iso = utc_now_iso()

        with db_session(DB_PATH) as conn:
            target = conn.execute("SELECT * FROM complaints WHERE id = ?", (complaint_id,)).fetchone()
            if not target:
                return jsonify({"error": "Incident not found."}), 404

            gid = target["incident_group_id"]
            if not gid:
                # Promote target into a new incident group if needed
                next_g = (conn.execute("SELECT MAX(id) FROM incident_groups").fetchone()[0] or 0) + 1
                gcode = f"INC-AI-{next_g:03d}"
                cur = conn.execute(
                    """
                    INSERT INTO incident_groups
                    (group_code, title, summary, category, neighborhood, latitude, longitude,
                     status, priority_score, priority_level, support_count, is_recurring,
                     source_type, is_synthetic, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 0, 'ai_detected', 0, ?, ?)
                    """,
                    (
                        gcode, target["title"], target["description"][:200], target["category"],
                        target["neighborhood"], target["latitude"], target["longitude"],
                        target["status"], target["priority_score"], target["priority_level"],
                        now_iso, now_iso,
                    ),
                )
                gid = cur.lastrowid
                conn.execute("UPDATE complaints SET incident_group_id = ? WHERE id = ?", (gid, complaint_id))

            res = conn.execute(
                """
                INSERT OR IGNORE INTO complaint_supports (complaint_id, incident_group_id, user_id, note, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (complaint_id, gid, uid, note, now_iso),
            )
            already_joined = (res.rowcount == 0)

            # Link the citizen's newly submitted duplicate complaint if provided & owned by them
            if source_complaint_id:
                src = conn.execute("SELECT id, user_id FROM complaints WHERE id = ?", (int(source_complaint_id),)).fetchone()
                if src and src["user_id"] == uid and src["id"] != complaint_id:
                    conn.execute(
                        "UPDATE complaints SET incident_group_id = ?, updated_at = ? WHERE id = ?",
                        (gid, now_iso, src["id"]),
                    )
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO duplicate_suggestions
                        (source_complaint_id, target_complaint_id, incident_group_id,
                         semantic_score, geo_distance_meters, geo_score, combined_score,
                         explanation, status, created_at)
                        VALUES (?, ?, ?, 0.75, 100.0, 0.85, 0.79, 'Citizen confirmed same incident & joined', 'Pending', ?)
                        """,
                        (src["id"], complaint_id, gid, now_iso),
                    )

            # Recount support & recompute transparent priority
            new_support = 1 + conn.execute(
                "SELECT COUNT(*) FROM complaint_supports WHERE complaint_id = ?",
                (complaint_id,),
            ).fetchone()[0]
            group_members = conn.execute(
                "SELECT COUNT(*) FROM complaints WHERE incident_group_id = ?",
                (gid,),
            ).fetchone()[0]
            prio = calculate_priority(
                description=target["description"],
                category=target["category"],
                neighborhood=target["neighborhood"],
                location_description=target["location_description"],
                support_count=new_support,
                cluster_size=group_members,
                created_at=target["created_at"],
                is_recurring=bool(target["is_recurring"]),
            )
            conn.execute(
                "UPDATE complaints SET support_count = ?, priority_score = ?, priority_level = ?, updated_at = ? WHERE id = ?",
                (new_support, prio["score"], prio["level"], now_iso, complaint_id),
            )
            conn.execute(
                "UPDATE incident_groups SET support_count = ?, priority_score = ?, priority_level = ?, updated_at = ? WHERE id = ?",
                (new_support, prio["score"], prio["level"], now_iso, gid),
            )

            if not already_joined:
                _notify_user(
                    conn, uid, complaint_id,
                    f"Joined Incident {target['complaint_code']}",
                    f"You are now supporting \"{target['title']}\". Community support count is {new_support}.",
                    "join",
                )
                if target["user_id"] != uid:
                    _notify_user(
                        conn, target["user_id"], complaint_id,
                        "Another Citizen Joined Your Incident",
                        f"Support for {target['complaint_code']} increased to {new_support}, boosting priority to {prio['level']}.",
                        "join",
                    )

        return jsonify({
            "ok": True,
            "already_joined": already_joined,
            "complaint_id": complaint_id,
            "incident_group_id": gid,
            "support_count": new_support,
            "priority_score": prio["score"],
            "priority_level": prio["level"],
        })

    @app.route("/api/complaints/<int:complaint_id>/feedback", methods=["POST"])
    @citizen_required
    def api_submit_feedback(complaint_id: int):
        uid = g.user["id"]
        data = request.get_json(silent=True) or {}
        rating = _safe_int(data.get("rating"), 0)
        confirmed = 1 if data.get("resolution_confirmed") in (True, 1, "1", "true", "yes") else 0
        comments = _clean_text(data.get("comments"), 600)
        reopen = bool(data.get("reopen", False)) or (confirmed == 0 and data.get("auto_reopen") is True)

        if rating < 1 or rating > 5:
            return jsonify({"error": "Please select a rating between 1 and 5 stars."}), 400

        now_iso = utc_now_iso()
        with db_session(DB_PATH) as conn:
            comp = conn.execute("SELECT * FROM complaints WHERE id = ?", (complaint_id,)).fetchone()
            if not comp:
                return jsonify({"error": "Complaint not found."}), 404
            # Check ownership or supporter access
            is_supporter = conn.execute(
                "SELECT 1 FROM complaint_supports WHERE complaint_id = ? AND user_id = ?",
                (complaint_id, uid),
            ).fetchone()
            if g.user["role"] != "admin" and comp["user_id"] != uid and not is_supporter:
                return jsonify({"error": "You can only submit feedback for complaints you reported or joined."}), 403
            if comp["status"] not in ("Resolved", "Reopened"):
                return jsonify({"error": "Feedback can only be submitted after a complaint is resolved."}), 400

            conn.execute(
                """
                INSERT INTO feedback (complaint_id, user_id, resolution_confirmed, rating, comments, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(complaint_id, user_id) DO UPDATE SET
                  resolution_confirmed = excluded.resolution_confirmed,
                  rating = excluded.rating,
                  comments = excluded.comments,
                  created_at = excluded.created_at
                """,
                (complaint_id, uid, confirmed, rating, comments, now_iso),
            )

            if reopen:
                conn.execute(
                    "UPDATE complaints SET status = 'Reopened', updated_at = ? WHERE id = ?",
                    (now_iso, complaint_id),
                )
                conn.execute(
                    """
                    INSERT INTO status_history (complaint_id, old_status, new_status, changed_by, note, created_at)
                    VALUES (?, ?, 'Reopened', ?, ?, ?)
                    """,
                    (complaint_id, comp["status"], uid, f"Citizen reported issue persists: {comments or 'No comment'}", now_iso),
                )
                _notify_user(
                    conn, uid, complaint_id,
                    f"Complaint {comp['complaint_code']} Reopened",
                    "Your feedback indicated the issue persists. Municipal team has been notified.",
                    "status",
                )

        return jsonify({"ok": True, "reopened": reopen})

    @app.route("/api/complaints/<int:complaint_id>/reopen", methods=["POST"])
    @citizen_required
    def api_reopen_complaint(complaint_id: int):
        uid = g.user["id"]
        data = request.get_json(silent=True) or {}
        reason = _clean_text(data.get("reason") or "Issue persists after resolution.", 400)
        now_iso = utc_now_iso()

        with db_session(DB_PATH) as conn:
            comp = conn.execute("SELECT * FROM complaints WHERE id = ?", (complaint_id,)).fetchone()
            if not comp:
                return jsonify({"error": "Complaint not found."}), 404
            is_supporter = conn.execute(
                "SELECT 1 FROM complaint_supports WHERE complaint_id = ? AND user_id = ?",
                (complaint_id, uid),
            ).fetchone()
            if g.user["role"] != "admin" and comp["user_id"] != uid and not is_supporter:
                return jsonify({"error": "Not authorized to reopen this complaint."}), 403
            if comp["status"] != "Resolved":
                return jsonify({"error": "Only resolved complaints can be reopened."}), 400

            conn.execute(
                "UPDATE complaints SET status = 'Reopened', updated_at = ? WHERE id = ?",
                (now_iso, complaint_id),
            )
            conn.execute(
                """
                INSERT INTO status_history (complaint_id, old_status, new_status, changed_by, note, created_at)
                VALUES (?, 'Resolved', 'Reopened', ?, ?, ?)
                """,
                (complaint_id, uid, reason, now_iso),
            )
            _notify_user(
                conn, comp["user_id"], complaint_id,
                f"Complaint {comp['complaint_code']} Reopened",
                f"Status changed to Reopened. Reason: {reason}",
                "status",
            )
        return jsonify({"ok": True, "status": "Reopened"})

    # ------------------------------------------------------------------
    # Complaint Detail & Photo Upload API
    # ------------------------------------------------------------------
    @app.route("/api/complaints/<int:complaint_id>")
    @login_required
    def api_complaint_detail(complaint_id: int):
        uid = g.user["id"]
        is_admin = g.user["role"] == "admin"

        with db_session(DB_PATH) as conn:
            row = conn.execute(
                """
                SELECT c.*, u.full_name AS reporter_name, u.user_code AS reporter_code,
                       u.email AS reporter_email, u.phone AS reporter_phone,
                       ig.group_code, ig.title AS group_title, ig.summary AS group_summary
                FROM complaints c
                JOIN users u ON u.id = c.user_id
                LEFT JOIN incident_groups ig ON ig.id = c.incident_group_id
                WHERE c.id = ?
                """,
                (complaint_id,),
            ).fetchone()
            if not row:
                return jsonify({"error": "Complaint not found."}), 404

            comp = dict(row)
            is_owner = (comp["user_id"] == uid)
            is_supporter = bool(
                conn.execute(
                    "SELECT 1 FROM complaint_supports WHERE complaint_id = ? AND user_id = ?",
                    (complaint_id, uid),
                ).fetchone()
            )

            # Strictly protect other citizens' private contact details!
            if not (is_admin or is_owner):
                comp.pop("reporter_email", None)
                comp.pop("reporter_phone", None)
                comp["reporter_name"] = f"Citizen ({comp['reporter_code']})"
                comp.pop("ground_truth_label", None)

            photos = [
                dict(p)
                for p in conn.execute(
                    "SELECT * FROM complaint_photos WHERE complaint_id = ? ORDER BY uploaded_at DESC",
                    (complaint_id,),
                ).fetchall()
            ]
            history = [
                dict(h)
                for h in conn.execute(
                    """
                    SELECT h.*, u.full_name AS actor_name, u.role AS actor_role
                    FROM status_history h
                    LEFT JOIN users u ON u.id = h.changed_by
                    WHERE h.complaint_id = ?
                    ORDER BY h.id ASC
                    """,
                    (complaint_id,),
                ).fetchall()
            ]
            related = []
            if comp.get("incident_group_id"):
                related = [
                    dict(r)
                    for r in conn.execute(
                        """
                        SELECT id, complaint_code, title, language, status, neighborhood, support_count, created_at
                        FROM complaints
                        WHERE incident_group_id = ? AND id != ?
                        ORDER BY created_at DESC
                        """,
                        (comp["incident_group_id"], complaint_id),
                    ).fetchall()
                ]
            dups = [
                dict(d)
                for d in conn.execute(
                    """
                    SELECT ds.*, c2.complaint_code AS other_code, c2.title AS other_title,
                           c2.status AS other_status, c2.neighborhood AS other_neighborhood,
                           c2.language AS other_language
                    FROM duplicate_suggestions ds
                    JOIN complaints c2 ON c2.id = CASE WHEN ds.source_complaint_id = ? THEN ds.target_complaint_id ELSE ds.source_complaint_id END
                    WHERE ds.source_complaint_id = ? OR ds.target_complaint_id = ?
                    ORDER BY ds.combined_score DESC
                    """,
                    (complaint_id, complaint_id, complaint_id),
                ).fetchall()
            ]
            fb_rows = []
            if is_admin:
                fb_rows = [
                    dict(f)
                    for f in conn.execute(
                        """
                        SELECT f.*, u.full_name, u.user_code
                        FROM feedback f JOIN users u ON u.id = f.user_id
                        WHERE f.complaint_id = ? ORDER BY f.created_at DESC
                        """,
                        (complaint_id,),
                    ).fetchall()
                ]
            else:
                fb_rows = [
                    dict(f)
                    for f in conn.execute(
                        "SELECT * FROM feedback WHERE complaint_id = ? AND user_id = ?",
                        (complaint_id, uid),
                    ).fetchall()
                ]

        prio = calculate_priority(
            description=comp["description"],
            category=comp["category"],
            neighborhood=comp["neighborhood"],
            location_description=comp.get("location_description", ""),
            support_count=comp["support_count"],
            cluster_size=len(related) + 1,
            created_at=comp["created_at"],
            is_recurring=bool(comp["is_recurring"]),
        )

        return jsonify({
            "complaint": comp,
            "permissions": {
                "is_admin": is_admin,
                "is_owner": is_owner,
                "is_supporter": is_supporter,
                "can_join": (not is_owner and not is_supporter and comp["status"] != "Rejected"),
                "can_feedback": ((is_owner or is_supporter) and comp["status"] in ("Resolved", "Reopened")),
                "can_reopen": ((is_owner or is_supporter or is_admin) and comp["status"] == "Resolved"),
            },
            "priority_breakdown": prio,
            "photos": photos,
            "status_history": history,
            "related_incidents": related,
            "duplicate_suggestions": dups,
            "feedback": fb_rows,
        })

    @app.route("/api/complaints/<int:complaint_id>/photos", methods=["POST"])
    @login_required
    def api_upload_photo(complaint_id: int):
        if "photo" not in request.files or not request.files["photo"].filename:
            return jsonify({"error": "Please select a JPG, JPEG, or PNG photo."}), 400
        with db_session(DB_PATH) as conn:
            comp = conn.execute("SELECT id, user_id FROM complaints WHERE id = ?", (complaint_id,)).fetchone()
            if not comp:
                return jsonify({"error": "Complaint not found."}), 404
            if g.user["role"] != "admin" and comp["user_id"] != g.user["id"]:
                return jsonify({"error": "Only the complaint reporter or administrator can upload photos."}), 403

        photo_path, photo_orig, err = _save_validated_photo(request.files["photo"])
        if err:
            return jsonify({"error": err}), 400

        caption = _clean_text(request.form.get("caption") or "Supporting evidence photo", 200)
        with db_session(DB_PATH) as conn:
            cur = conn.execute(
                """
                INSERT INTO complaint_photos (complaint_id, file_path, original_name, caption, is_synthetic, uploaded_at)
                VALUES (?, ?, ?, ?, 0, ?)
                """,
                (complaint_id, photo_path, photo_orig or "photo.jpg", caption, utc_now_iso()),
            )
            photo = dict(conn.execute("SELECT * FROM complaint_photos WHERE id = ?", (cur.lastrowid,)).fetchone())
        return jsonify({"photo": photo}), 201

    # ------------------------------------------------------------------
    # Administrator Analytics, Review, AI & GIS Endpoints
    # ------------------------------------------------------------------
    @app.route("/api/admin/stats")
    @admin_required
    def api_admin_stats():
        with db_session(DB_PATH) as conn:
            total = conn.execute("SELECT COUNT(*) FROM complaints").fetchone()[0]
            citizens = conn.execute("SELECT COUNT(*) FROM users WHERE role = 'citizen'").fetchone()[0]
            groups = conn.execute("SELECT COUNT(*) FROM incident_groups").fetchone()[0]
            pending_dups = conn.execute("SELECT COUNT(*) FROM duplicate_suggestions WHERE status = 'Pending'").fetchone()[0]
            approved_dups = conn.execute("SELECT COUNT(*) FROM duplicate_suggestions WHERE status = 'Approved'").fetchone()[0]
            rejected_dups = conn.execute("SELECT COUNT(*) FROM duplicate_suggestions WHERE status = 'Rejected'").fetchone()[0]
            supported = conn.execute("SELECT COUNT(DISTINCT complaint_id) FROM complaint_supports").fetchone()[0]
            total_supports = conn.execute("SELECT COUNT(*) FROM complaint_supports").fetchone()[0]
            recurring = conn.execute("SELECT COUNT(*) FROM complaints WHERE is_recurring = 1").fetchone()[0]

            by_category = [
                {"label": r["category"], "count": r["cnt"], "color": CATEGORY_COLORS.get(r["category"], "#64748b")}
                for r in conn.execute("SELECT category, COUNT(*) AS cnt FROM complaints GROUP BY category ORDER BY cnt DESC").fetchall()
            ]
            by_status = [
                {"label": r["status"], "count": r["cnt"]}
                for r in conn.execute("SELECT status, COUNT(*) AS cnt FROM complaints GROUP BY status ORDER BY cnt DESC").fetchall()
            ]
            by_language = [
                {"label": r["language"], "count": r["cnt"]}
                for r in conn.execute("SELECT language, COUNT(*) AS cnt FROM complaints GROUP BY language ORDER BY cnt DESC").fetchall()
            ]
            by_neighborhood = [
                {"label": r["neighborhood"], "count": r["cnt"]}
                for r in conn.execute("SELECT neighborhood, COUNT(*) AS cnt FROM complaints GROUP BY neighborhood ORDER BY cnt DESC").fetchall()
            ]
            trends = [
                {"date": r["dt"], "count": r["cnt"]}
                for r in conn.execute(
                    "SELECT substr(created_at, 1, 10) AS dt, COUNT(*) AS cnt FROM complaints GROUP BY dt ORDER BY dt ASC"
                ).fetchall()
            ]
            fb_stats = conn.execute(
                """
                SELECT COUNT(*) AS total,
                       ROUND(AVG(rating), 2) AS avg_rating,
                       SUM(CASE WHEN resolution_confirmed = 1 THEN 1 ELSE 0 END) AS confirmed_count
                FROM feedback
                """
            ).fetchone()
            recent = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT c.id, c.complaint_code, c.title, c.category, c.status, c.language,
                           c.priority_level, c.priority_score, c.neighborhood, c.support_count, c.created_at,
                           u.user_code AS reporter_code
                    FROM complaints c
                    JOIN users u ON u.id = c.user_id
                    ORDER BY c.created_at DESC
                    LIMIT 10
                    """
                ).fetchall()
            ]

        return jsonify({
            "totals": {
                "complaints": total,
                "citizens": citizens,
                "incident_groups": groups,
                "pending_duplicates": pending_dups,
                "verified_duplicates": approved_dups,
                "rejected_duplicates": rejected_dups,
                "supported_incidents": supported,
                "total_support_joins": total_supports,
                "recurring_issues": recurring,
                "feedback_count": fb_stats["total"] or 0,
                "avg_rating": fb_stats["avg_rating"] or 0.0,
                "confirmed_resolutions": fb_stats["confirmed_count"] or 0,
            },
            "by_category": by_category,
            "by_status": by_status,
            "by_language": by_language,
            "by_neighborhood": by_neighborhood,
            "trends": trends,
            "recent_complaints": recent,
        })

    @app.route("/api/admin/complaints")
    @admin_required
    def api_admin_complaints():
        category = _clean_text(request.args.get("category"), 80)
        status = _clean_text(request.args.get("status"), 40)
        neighborhood = _clean_text(request.args.get("neighborhood"), 100)
        language = _clean_text(request.args.get("language"), 10)
        priority = _clean_text(request.args.get("priority"), 20)
        search = _clean_text(request.args.get("search"), 120)
        limit = min(200, max(10, _safe_int(request.args.get("limit"), 60)))
        offset = max(0, _safe_int(request.args.get("offset"), 0))

        clauses = []
        params: list[Any] = []
        if category:
            clauses.append("c.category = ?")
            params.append(category)
        if status:
            clauses.append("c.status = ?")
            params.append(status)
        if neighborhood:
            clauses.append("c.neighborhood = ?")
            params.append(neighborhood)
        if language:
            clauses.append("c.language = ?")
            params.append(language)
        if priority:
            clauses.append("c.priority_level = ?")
            params.append(priority)
        if search:
            like = f"%{search}%"
            clauses.append("(c.complaint_code LIKE ? OR c.title LIKE ? OR c.description LIKE ? OR c.neighborhood LIKE ?)")
            params.extend([like, like, like, like])

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

        with db_session(DB_PATH) as conn:
            total_matching = conn.execute(
                f"SELECT COUNT(*) FROM complaints c {where_sql}",
                params,
            ).fetchone()[0]
            rows = conn.execute(
                f"""
                SELECT c.id, c.complaint_code, c.title, c.category, c.language, c.status,
                       c.priority_score, c.priority_level, c.neighborhood, c.support_count,
                       c.is_recurring, c.latitude, c.longitude, c.assigned_to, c.created_at,
                       u.full_name AS reporter_name, u.user_code AS reporter_code,
                       ig.group_code,
                       (SELECT COUNT(*) FROM complaint_photos p WHERE p.complaint_id = c.id) AS photo_count
                FROM complaints c
                JOIN users u ON u.id = c.user_id
                LEFT JOIN incident_groups ig ON ig.id = c.incident_group_id
                {where_sql}
                ORDER BY c.priority_score DESC, c.created_at DESC
                LIMIT ? OFFSET ?
                """,
                params + [limit, offset],
            ).fetchall()

        return jsonify({
            "total": total_matching,
            "limit": limit,
            "offset": offset,
            "complaints": [dict(r) for r in rows],
        })

    @app.route("/api/admin/complaints/<int:complaint_id>/status", methods=["POST"])
    @admin_required
    def api_admin_update_status(complaint_id: int):
        data = request.get_json(silent=True) or {}
        new_status = _clean_text(data.get("status"), 40)
        note = _clean_text(data.get("note") or "", 600)
        resolution_notes = _clean_text(data.get("resolution_notes") or "", 600)
        assigned_to = _clean_text(data.get("assigned_to") or "", 120)

        if new_status not in STATUSES:
            return jsonify({"error": f"Invalid status. Allowed: {', '.join(STATUSES)}"}), 400

        now_iso = utc_now_iso()
        with db_session(DB_PATH) as conn:
            comp = conn.execute("SELECT * FROM complaints WHERE id = ?", (complaint_id,)).fetchone()
            if not comp:
                return jsonify({"error": "Complaint not found."}), 404

            old_status = comp["status"]
            resolved_at = now_iso if new_status == "Resolved" else comp["resolved_at"]
            final_res_notes = resolution_notes if resolution_notes else comp["resolution_notes"]
            final_assigned = assigned_to if assigned_to else comp["assigned_to"]

            conn.execute(
                """
                UPDATE complaints
                SET status = ?, resolution_notes = ?, assigned_to = ?, updated_at = ?, resolved_at = ?
                WHERE id = ?
                """,
                (new_status, final_res_notes, final_assigned, now_iso, resolved_at, complaint_id),
            )
            conn.execute(
                """
                INSERT INTO status_history (complaint_id, old_status, new_status, changed_by, note, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (complaint_id, old_status, new_status, g.user["id"], note or f"Status updated to {new_status} by administrator.", now_iso),
            )

            # Notify original reporter AND all supporting citizens!
            supporter_rows = conn.execute(
                "SELECT DISTINCT user_id FROM complaint_supports WHERE complaint_id = ?",
                (complaint_id,),
            ).fetchall()
            recipient_ids = {comp["user_id"]} | {r["user_id"] for r in supporter_rows}
            msg = f"{comp['complaint_code']} status updated from {old_status} to {new_status}."
            if note:
                msg += f" Note: {note}"
            for rid in recipient_ids:
                _notify_user(conn, rid, complaint_id, f"Status Update: {new_status}", msg, "status")

            updated = dict(conn.execute("SELECT * FROM complaints WHERE id = ?", (complaint_id,)).fetchone())

        return jsonify({"ok": True, "complaint": updated, "notified_users": len(recipient_ids)})

    @app.route("/api/admin/incident-groups")
    @admin_required
    def api_admin_incident_groups():
        with db_session(DB_PATH) as conn:
            groups = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT ig.*,
                           (SELECT COUNT(*) FROM complaints c WHERE c.incident_group_id = ig.id) AS member_count
                    FROM incident_groups ig
                    ORDER BY ig.priority_score DESC, member_count DESC
                    """
                ).fetchall()
            ]
            for grp in groups:
                grp["members"] = [
                    dict(m)
                    for m in conn.execute(
                        """
                        SELECT id, complaint_code, title, language, status, neighborhood, support_count, created_at
                        FROM complaints WHERE incident_group_id = ? ORDER BY created_at ASC
                        """,
                        (grp["id"],),
                    ).fetchall()
                ]
        return jsonify({"groups": groups})

    @app.route("/api/admin/duplicates")
    @admin_required
    def api_admin_duplicates():
        status_filter = _clean_text(request.args.get("status"), 30)
        clauses = []
        params: list[Any] = []
        if status_filter and status_filter != "All":
            clauses.append("ds.status = ?")
            params.append(status_filter)
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

        with db_session(DB_PATH) as conn:
            rows = conn.execute(
                f"""
                SELECT ds.*,
                       s.complaint_code AS source_code, s.title AS source_title, s.category AS source_category,
                       s.neighborhood AS source_neighborhood, s.language AS source_language, s.status AS source_status,
                       t.complaint_code AS target_code, t.title AS target_title, t.category AS target_category,
                       t.neighborhood AS target_neighborhood, t.language AS target_language, t.status AS target_status,
                       ig.group_code,
                       ru.full_name AS reviewer_name
                FROM duplicate_suggestions ds
                JOIN complaints s ON s.id = ds.source_complaint_id
                JOIN complaints t ON t.id = ds.target_complaint_id
                LEFT JOIN incident_groups ig ON ig.id = ds.incident_group_id
                LEFT JOIN users ru ON ru.id = ds.reviewed_by
                {where_sql}
                ORDER BY
                    CASE ds.status WHEN 'Pending' THEN 0 ELSE 1 END,
                    ds.combined_score DESC
                LIMIT 120
                """,
                params,
            ).fetchall()
        return jsonify({"suggestions": [dict(r) for r in rows]})

    @app.route("/api/admin/duplicates/<int:dup_id>/review", methods=["POST"])
    @admin_required
    def api_admin_review_duplicate(dup_id: int):
        data = request.get_json(silent=True) or {}
        decision = _clean_text(data.get("decision"), 20).capitalize()
        note = _clean_text(data.get("note") or "", 400)
        if decision not in ("Approve", "Approved", "Reject", "Rejected"):
            return jsonify({"error": "Decision must be 'approve' or 'reject'."}), 400
        new_status = "Approved" if decision.startswith("Approve") else "Rejected"
        now_iso = utc_now_iso()

        with db_session(DB_PATH) as conn:
            ds = conn.execute("SELECT * FROM duplicate_suggestions WHERE id = ?", (dup_id,)).fetchone()
            if not ds:
                return jsonify({"error": "Duplicate suggestion not found."}), 404

            conn.execute(
                """
                UPDATE duplicate_suggestions
                SET status = ?, reviewed_by = ?, reviewed_at = ?, review_note = ?
                WHERE id = ?
                """,
                (new_status, g.user["id"], now_iso, note, dup_id),
            )

            if new_status == "Approved":
                target = conn.execute("SELECT * FROM complaints WHERE id = ?", (ds["target_complaint_id"],)).fetchone()
                source = conn.execute("SELECT * FROM complaints WHERE id = ?", (ds["source_complaint_id"],)).fetchone()
                if target and source:
                    gid = target["incident_group_id"]
                    if not gid:
                        next_g = (conn.execute("SELECT MAX(id) FROM incident_groups").fetchone()[0] or 0) + 1
                        cur = conn.execute(
                            """
                            INSERT INTO incident_groups
                            (group_code, title, summary, category, neighborhood, latitude, longitude,
                             status, priority_score, priority_level, support_count, is_recurring,
                             source_type, is_synthetic, created_at, updated_at)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 0, 'admin_verified', ?, ?, ?)
                            """,
                            (
                                f"INC-VRF-{next_g:03d}", target["title"], target["description"][:200],
                                target["category"], target["neighborhood"], target["latitude"], target["longitude"],
                                target["status"], target["priority_score"], target["priority_level"],
                                target["is_synthetic"], now_iso, now_iso,
                            ),
                        )
                        gid = cur.lastrowid
                        conn.execute("UPDATE complaints SET incident_group_id = ? WHERE id = ?", (gid, target["id"]))
                    else:
                        conn.execute(
                            "UPDATE incident_groups SET source_type = 'admin_verified', updated_at = ? WHERE id = ?",
                            (now_iso, gid),
                        )
                    conn.execute(
                        "UPDATE complaints SET incident_group_id = ?, updated_at = ? WHERE id = ?",
                        (gid, now_iso, source["id"]),
                    )
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO complaint_supports (complaint_id, incident_group_id, user_id, note, created_at)
                        VALUES (?, ?, ?, 'Linked via administrator duplicate verification', ?)
                        """,
                        (target["id"], gid, source["user_id"], now_iso),
                    )
                    new_support = 1 + conn.execute(
                        "SELECT COUNT(*) FROM complaint_supports WHERE complaint_id = ?",
                        (target["id"],),
                    ).fetchone()[0]
                    conn.execute("UPDATE complaints SET support_count = ? WHERE id = ?", (new_support, target["id"]))
                    _notify_user(
                        conn, source["user_id"], source["id"],
                        "Duplicate Incident Confirmed",
                        f"Your report {source['complaint_code']} was verified as part of the same incident as {target['complaint_code']}.",
                        "duplicate",
                    )

        return jsonify({"ok": True, "id": dup_id, "status": new_status})

    @app.route("/api/admin/map")
    @admin_required
    def api_admin_map():
        category = _clean_text(request.args.get("category"), 80)
        status = _clean_text(request.args.get("status"), 40)
        neighborhood = _clean_text(request.args.get("neighborhood"), 100)
        clauses = []
        params: list[Any] = []
        if category:
            clauses.append("category = ?")
            params.append(category)
        if status:
            clauses.append("status = ?")
            params.append(status)
        if neighborhood:
            clauses.append("neighborhood = ?")
            params.append(neighborhood)
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

        with db_session(DB_PATH) as conn:
            rows = conn.execute(
                f"""
                SELECT id, complaint_code, title, category, status, neighborhood,
                       latitude, longitude, priority_level, priority_score, support_count,
                       is_recurring, language, incident_group_id, is_synthetic
                FROM complaints
                {where_sql}
                """,
                params,
            ).fetchall()

        markers = []
        nb_counts: Counter[str] = Counter()
        for r in rows:
            d = dict(r)
            d["color"] = CATEGORY_COLORS.get(d["category"], "#64748b")
            markers.append(d)
            nb_counts[d["neighborhood"]] += 1

        return jsonify({
            "center": {"lat": VZM_CENTER_LAT, "lon": VZM_CENTER_LON},
            "count": len(markers),
            "markers": markers,
            "neighborhood_counts": [{"neighborhood": k, "count": v} for k, v in nb_counts.most_common()],
            "synthetic_notice": "Map markers use synthetic demonstration coordinates within Vizianagaram, AP.",
        })

    @app.route("/api/admin/clustering")
    @admin_required
    def api_admin_clustering():
        eps_m = min(2000.0, max(100.0, _safe_float(request.args.get("eps_meters"), DEFAULT_DBSCAN_EPS_METERS)))
        min_samples = min(25, max(2, _safe_int(request.args.get("min_samples"), DEFAULT_DBSCAN_MIN_SAMPLES)))
        category = _clean_text(request.args.get("category"), 80)

        with db_session(DB_PATH) as conn:
            if category:
                rows = conn.execute(
                    "SELECT id, complaint_code, title, category, status, neighborhood, latitude, longitude, is_recurring FROM complaints WHERE category = ?",
                    (category,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT id, complaint_code, title, category, status, neighborhood, latitude, longitude, is_recurring FROM complaints"
                ).fetchall()

        result = run_dbscan_clustering([dict(r) for r in rows], eps_meters=eps_m, min_samples=min_samples)
        result.pop("assignments", None)
        return jsonify(result)

    @app.route("/api/admin/threshold-explorer")
    @admin_required
    def api_admin_threshold_explorer():
        threshold = min(0.90, max(0.25, _safe_float(request.args.get("threshold"), DEFAULT_SIMILARITY_THRESHOLD)))
        geo_radius = min(2500.0, max(100.0, _safe_float(request.args.get("geo_radius_meters"), DEFAULT_GEO_RADIUS_METERS)))
        category = _clean_text(request.args.get("category"), 80)

        with db_session(DB_PATH) as conn:
            if category:
                rows = conn.execute(
                    "SELECT id, complaint_code, title, description, normalized_text, category, language, status, neighborhood, latitude, longitude, support_count FROM complaints WHERE category = ?",
                    (category,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT id, complaint_code, title, description, normalized_text, category, language, status, neighborhood, latitude, longitude, support_count FROM complaints"
                ).fetchall()

        return jsonify(cluster_by_threshold([dict(r) for r in rows], threshold=threshold, geo_radius_meters=geo_radius))

    @app.route("/api/admin/evaluation")
    @admin_required
    def api_admin_evaluation():
        threshold = min(0.90, max(0.25, _safe_float(request.args.get("threshold"), DEFAULT_SIMILARITY_THRESHOLD)))
        geo_radius = min(2500.0, max(100.0, _safe_float(request.args.get("geo_radius_meters"), DEFAULT_GEO_RADIUS_METERS)))

        with db_session(DB_PATH) as conn:
            rows = conn.execute(
                """
                SELECT id, complaint_code, title, description, normalized_text, category, language,
                       neighborhood, latitude, longitude, ground_truth_label
                FROM complaints
                WHERE ground_truth_label IS NOT NULL
                """
            ).fetchall()
        return jsonify(evaluate_duplicate_detection([dict(r) for r in rows], threshold=threshold, geo_radius_meters=geo_radius))

    @app.route("/api/admin/feedback")
    @admin_required
    def api_admin_feedback():
        with db_session(DB_PATH) as conn:
            rows = conn.execute(
                """
                SELECT f.*, c.complaint_code, c.title, c.category, c.neighborhood,
                       u.full_name AS citizen_name, u.user_code
                FROM feedback f
                JOIN complaints c ON c.id = f.complaint_id
                JOIN users u ON u.id = f.user_id
                ORDER BY f.created_at DESC
                """
            ).fetchall()
            dist = [
                {"rating": r["rating"], "count": r["cnt"]}
                for r in conn.execute("SELECT rating, COUNT(*) AS cnt FROM feedback GROUP BY rating ORDER BY rating DESC").fetchall()
            ]
        items = [dict(r) for r in rows]
        avg = round(sum(x["rating"] for x in items) / len(items), 2) if items else 0.0
        confirmed_pct = round(100.0 * sum(x["resolution_confirmed"] for x in items) / len(items), 1) if items else 0.0
        return jsonify({
            "total": len(items),
            "avg_rating": avg,
            "confirmed_percent": confirmed_pct,
            "rating_distribution": dist,
            "items": items,
        })

    @app.route("/api/admin/users")
    @admin_required
    def api_admin_users():
        with db_session(DB_PATH) as conn:
            rows = conn.execute(
                """
                SELECT u.id, u.user_code, u.full_name, u.email, u.phone, u.role, u.neighborhood,
                       u.preferred_language, u.is_synthetic, u.created_at,
                       (SELECT COUNT(*) FROM complaints c WHERE c.user_id = u.id) AS submitted_count,
                       (SELECT COUNT(*) FROM complaint_supports cs WHERE cs.user_id = u.id) AS joined_count
                FROM users u
                ORDER BY CASE u.role WHEN 'admin' THEN 0 ELSE 1 END, u.user_code ASC
                """
            ).fetchall()
        return jsonify({"users": [dict(r) for r in rows]})

    @app.route("/api/admin/export/<kind>")
    @admin_required
    def api_admin_export(kind: str):
        """Download live database datasets cleanly from the Admin dashboard."""
        with db_session(DB_PATH) as conn:
            if kind == "complaints.csv":
                rows = [dict(r) for r in conn.execute("SELECT complaint_code, title, description, category, language, status, priority_score, priority_level, neighborhood, location_description, latitude, longitude, ground_truth_label, is_recurring, support_count, created_at, resolved_at, is_synthetic FROM complaints ORDER BY id").fetchall()]
                buf = io.StringIO()
                if rows:
                    w = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
                    w.writeheader()
                    w.writerows(rows)
                return Response(
                    "\ufeff" + buf.getvalue(),
                    mimetype="text/csv; charset=utf-8",
                    headers={"Content-Disposition": "attachment; filename=fixora_complaints.csv"},
                )
            if kind == "complaints.json":
                rows = [dict(r) for r in conn.execute("SELECT complaint_code, title, description, category, language, status, priority_score, priority_level, neighborhood, location_description, latitude, longitude, ground_truth_label, is_recurring, support_count, created_at, resolved_at, is_synthetic FROM complaints ORDER BY id").fetchall()]
                return Response(
                    json.dumps(rows, ensure_ascii=False, indent=2),
                    mimetype="application/json; charset=utf-8",
                    headers={"Content-Disposition": "attachment; filename=fixora_complaints.json"},
                )
            if kind == "users.csv":
                rows = [dict(r) for r in conn.execute("SELECT user_code, full_name, email, phone, role, neighborhood, preferred_language, is_synthetic, created_at FROM users ORDER BY role, user_code").fetchall()]
                buf = io.StringIO()
                if rows:
                    w = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
                    w.writeheader()
                    w.writerows(rows)
                return Response(
                    "\ufeff" + buf.getvalue(),
                    mimetype="text/csv; charset=utf-8",
                    headers={"Content-Disposition": "attachment; filename=fixora_demo_users.csv"},
                )
            if kind == "evaluation.json":
                rows = [dict(r) for r in conn.execute("SELECT id, complaint_code, title, description, normalized_text, category, language, neighborhood, latitude, longitude, ground_truth_label FROM complaints WHERE ground_truth_label IS NOT NULL").fetchall()]
                ev = evaluate_duplicate_detection(rows)
                return Response(
                    json.dumps(ev, ensure_ascii=False, indent=2),
                    mimetype="application/json; charset=utf-8",
                    headers={"Content-Disposition": "attachment; filename=fixora_ai_evaluation.json"},
                )
            if kind == "fixora.db":
                return send_file(DB_PATH, as_attachment=True, download_name="fixora.db")
        return jsonify({"error": "Unknown export type."}), 404

    @app.route("/api/admin/demo/reset", methods=["POST"])
    @admin_required
    def api_admin_demo_reset():
        data = request.get_json(silent=True) or {}
        if data.get("confirm") != "RESET":
            return jsonify({"error": "Type 'RESET' to confirm restoring the demonstration database."}), 400
        counts = seed_database(DB_PATH, reset=True)
        return jsonify({"ok": True, "message": "Demonstration database restored cleanly.", "counts": counts})

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host=HOST, port=PORT, debug=DEBUG_MODE)
