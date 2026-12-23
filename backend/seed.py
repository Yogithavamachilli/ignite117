"""Reusable, deterministic, idempotent database seeder for FIXORA.

Usage:
    python -m backend.seed              # Idempotent seed (safe to run repeatedly)
    python -m backend.seed --reset      # Explicit destructive reset + re-seed (prompts)
    python -m backend.seed --reset --yes # Non-interactive reset (for automation/tests)
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from datetime import timedelta
from pathlib import Path

# Allow running directly as `python backend/seed.py`
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.ai_engine import (
    calculate_priority,
    compute_semantic_similarity_matrix,
    geo_proximity_score,
    haversine_meters,
    preprocess_text,
)
from backend.auth import hash_password
from backend.config import DATASETS_DIR, DB_PATH, DEFAULT_GEO_RADIUS_METERS
from backend.database import db_session, get_table_counts, init_db, reset_db, utc_now_iso
from backend.generate_dataset import DEMO_USERS, generate_all_datasets

SEED_ADMIN_PW = "FixoraAdmin@2026"
SEED_CITIZEN_PW = "Citizen@2026"


def _load_or_generate_datasets() -> tuple[list[dict], list[dict]]:
    comp_path = DATASETS_DIR / "vizianagaram_complaints.json"
    grp_path = DATASETS_DIR / "incident_groups.json"
    if not comp_path.exists() or not grp_path.exists():
        generate_all_datasets(520)
    complaints = json.loads(comp_path.read_text(encoding="utf-8"))
    groups = json.loads(grp_path.read_text(encoding="utf-8"))
    return complaints, groups


def seed_database(db_path: Path | str | None = None, reset: bool = False) -> dict[str, int]:
    """Seed FIXORA database idempotently. Never overwrites existing admin edits."""
    target = Path(db_path) if db_path else DB_PATH
    if reset:
        reset_db(target)
    else:
        init_db(target)

    complaints_raw, groups_raw = _load_or_generate_datasets()
    rng = random.Random(20260417)
    now_iso = utc_now_iso()

    # Pre-hash passwords once (fast & deterministic strength)
    admin_hash = hash_password(SEED_ADMIN_PW)
    citizen_hash = hash_password(SEED_CITIZEN_PW)

    with db_session(target) as conn:
        # 1. Seed Users (idempotent via INSERT OR IGNORE on unique user_code/email)
        user_code_to_id: dict[str, int] = {}
        for u in DEMO_USERS:
            pw_hash = admin_hash if u["role"] == "admin" else citizen_hash
            conn.execute(
                """
                INSERT OR IGNORE INTO users
                (user_code, full_name, email, phone, password_hash, role, neighborhood, preferred_language, is_synthetic, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (
                    u["user_code"],
                    u["full_name"],
                    u["email"],
                    u["phone"],
                    pw_hash,
                    u["role"],
                    u["neighborhood"],
                    u["preferred_language"],
                    "2026-03-01T09:00:00+00:00",
                ),
            )
        for row in conn.execute("SELECT id, user_code FROM users").fetchall():
            user_code_to_id[row["user_code"]] = row["id"]

        admin_id = user_code_to_id.get("ADM-001")
        citizen_ids = [uid for code, uid in user_code_to_id.items() if code.startswith("CIT-")]

        # 2. Seed Incident Groups (idempotent)
        group_code_to_id: dict[str, int] = {}
        for g in groups_raw:
            prio = calculate_priority(
                description=g["title"],
                category=g["category"],
                neighborhood=g["neighborhood"],
                support_count=g["member_count"],
                cluster_size=g["member_count"],
                created_at=g["created_at"],
                is_recurring=g["is_recurring"],
            )
            conn.execute(
                """
                INSERT OR IGNORE INTO incident_groups
                (group_code, title, summary, category, neighborhood, latitude, longitude,
                 status, priority_score, priority_level, support_count, is_recurring,
                 source_type, is_synthetic, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ground_truth_seed', 1, ?, ?)
                """,
                (
                    g["group_code"],
                    g["title"],
                    f"{g['member_count']} citizen reports grouped around {g['neighborhood']} ({g['category']}).",
                    g["category"],
                    g["neighborhood"],
                    g["latitude"],
                    g["longitude"],
                    g["status"],
                    prio["score"],
                    prio["level"],
                    g["member_count"],
                    1 if g["is_recurring"] else 0,
                    g["created_at"],
                    g["created_at"],
                ),
            )
        for row in conn.execute("SELECT id, group_code FROM incident_groups").fetchall():
            group_code_to_id[row["group_code"]] = row["id"]

        # 3. Seed Complaints (idempotent — preserves existing modified rows!)
        inserted_complaint_codes: set[str] = set()
        for c in complaints_raw:
            exists = conn.execute(
                "SELECT id FROM complaints WHERE complaint_code = ?",
                (c["complaint_code"],),
            ).fetchone()
            if exists:
                continue

            uid = user_code_to_id[c["user_code"]]
            gid = group_code_to_id.get(c["group_code"]) if c.get("group_code") else None
            prio = calculate_priority(
                description=c["description"],
                category=c["category"],
                neighborhood=c["neighborhood"],
                location_description=c.get("location_description", ""),
                support_count=1,
                cluster_size=4 if gid else 1,
                created_at=c["created_at"],
                is_recurring=bool(c.get("is_recurring")),
            )
            norm_text = c.get("normalized_text") or preprocess_text(c["description"], c["title"], "")
            res_note = (
                "Field engineering team inspected and resolved the reported issue (synthetic demo record)."
                if c["status"] == "Resolved"
                else ""
            )
            assigned_to = (
                rng.choice(["Ward Engineering Team A", "Sanitation Squad B", "Water Works Unit", "Electrical Maintenance Crew"])
                if c["status"] in ("Assigned", "In Progress", "Resolved")
                else ""
            )

            cur = conn.execute(
                """
                INSERT INTO complaints
                (complaint_code, user_id, title, description, normalized_text, category, language,
                 status, priority_score, priority_level, neighborhood, location_description,
                 latitude, longitude, incident_group_id, ground_truth_label, is_recurring,
                 support_count, resolution_notes, assigned_to, is_synthetic, idempotency_key,
                 created_at, updated_at, resolved_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, 1, ?, ?, ?, ?)
                """,
                (
                    c["complaint_code"],
                    uid,
                    c["title"],
                    c["description"],
                    norm_text,
                    c["category"],
                    c["language"],
                    c["status"],
                    prio["score"],
                    prio["level"],
                    c["neighborhood"],
                    c.get("location_description", ""),
                    c["latitude"],
                    c["longitude"],
                    gid,
                    c.get("ground_truth_label"),
                    1 if c.get("is_recurring") else 0,
                    res_note,
                    assigned_to,
                    f"seed-{c['complaint_code']}",
                    c["created_at"],
                    c["resolved_at"] or c["created_at"],
                    c.get("resolved_at"),
                ),
            )
            cid = cur.lastrowid
            inserted_complaint_codes.add(c["complaint_code"])

            # Attach synthetic demonstration photo if present
            if c.get("photo_url"):
                conn.execute(
                    """
                    INSERT INTO complaint_photos (complaint_id, file_path, original_name, caption, is_synthetic, uploaded_at)
                    VALUES (?, ?, ?, ?, 1, ?)
                    """,
                    (
                        cid,
                        c["photo_url"],
                        Path(c["photo_url"]).name,
                        "Synthetic demonstration illustration (not a real photograph)",
                        c["created_at"],
                    ),
                )

            # Seed realistic status history for newly inserted complaint
            chain = _build_status_chain(c["status"])
            for step_idx, st in enumerate(chain):
                prev_st = chain[step_idx - 1] if step_idx > 0 else None
                note = _status_note(st, c["neighborhood"])
                conn.execute(
                    """
                    INSERT INTO status_history (complaint_id, old_status, new_status, changed_by, note, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        cid,
                        prev_st,
                        st,
                        uid if step_idx == 0 else admin_id,
                        note,
                        c["created_at"],
                    ),
                )

        # 4. Seed Complaint Supports (only if table is empty to stay idempotent)
        existing_supports = conn.execute("SELECT COUNT(*) FROM complaint_supports").fetchone()[0]
        if existing_supports == 0:
            grouped_rows = conn.execute(
                "SELECT id, user_id, incident_group_id, created_at FROM complaints WHERE incident_group_id IS NOT NULL ORDER BY id"
            ).fetchall()
            seen_group_primary: dict[int, int] = {}
            support_counts: dict[int, int] = {}
            for r in grouped_rows:
                gid = r["incident_group_id"]
                if gid not in seen_group_primary:
                    seen_group_primary[gid] = r["id"]
                    support_counts[r["id"]] = 1
                else:
                    primary_cid = seen_group_primary[gid]
                    # Record supporter joining the primary incident
                    res = conn.execute(
                        """
                        INSERT OR IGNORE INTO complaint_supports (complaint_id, incident_group_id, user_id, note, created_at)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (primary_cid, gid, r["user_id"], "Reported same incident / joined group", r["created_at"]),
                    )
                    if res.rowcount > 0:
                        support_counts[primary_cid] = support_counts.get(primary_cid, 1) + 1

            # Add a couple of extra citizen joins on top hotspots
            for primary_cid in list(seen_group_primary.values())[:10]:
                extra_uid = rng.choice(citizen_ids)
                res = conn.execute(
                    """
                    INSERT OR IGNORE INTO complaint_supports (complaint_id, incident_group_id, user_id, note, created_at)
                    VALUES (?, (SELECT incident_group_id FROM complaints WHERE id = ?), ?, ?, ?)
                    """,
                    (primary_cid, primary_cid, extra_uid, "Also affected in this area", now_iso),
                )
                if res.rowcount > 0:
                    support_counts[primary_cid] = support_counts.get(primary_cid, 1) + 1

            for cid, cnt in support_counts.items():
                conn.execute("UPDATE complaints SET support_count = ? WHERE id = ?", (cnt, cid))

        # 5. Seed AI Duplicate Suggestions (only if table is empty — never overwrite admin reviews!)
        existing_dups = conn.execute("SELECT COUNT(*) FROM duplicate_suggestions").fetchone()[0]
        if existing_dups == 0:
            rows = [
                dict(r)
                for r in conn.execute(
                    "SELECT id, complaint_code, title, description, normalized_text, category, latitude, longitude, incident_group_id, ground_truth_label FROM complaints ORDER BY id"
                ).fetchall()
            ]
            # Evaluate grouped & nearby pairs genuinely with the AI engine
            subset = [r for r in rows if r["incident_group_id"] is not None][:120]
            if len(subset) >= 2:
                sim_mat, _ = compute_semantic_similarity_matrix(subset)
                candidates = []
                for i in range(len(subset)):
                    for j in range(i + 1, len(subset)):
                        a, b = subset[i], subset[j]
                        if a["category"] != b["category"]:
                            continue
                        dist = haversine_meters(a["latitude"], a["longitude"], b["latitude"], b["longitude"])
                        if dist > DEFAULT_GEO_RADIUS_METERS:
                            continue
                        sem = float(sim_mat[i, j])
                        g_score = geo_proximity_score(dist, DEFAULT_GEO_RADIUS_METERS)
                        combined = 0.62 * sem + 0.38 * g_score
                        if combined >= 0.50:
                            candidates.append((combined, sem, g_score, dist, a, b))

                # Sort and store a balanced mix: Pending, Approved, Rejected (NOT all auto-approved!)
                candidates.sort(key=lambda x: -x[0])
                selected = candidates[:42]
                for idx, (combined, sem, g_score, dist, a, b) in enumerate(selected):
                    if idx < 22:
                        dup_status = "Pending"
                        rev_by = None
                        rev_at = None
                        rev_note = ""
                    elif idx < 35:
                        dup_status = "Approved"
                        rev_by = admin_id
                        rev_at = now_iso
                        rev_note = "Verified same physical incident via AI & map review."
                    else:
                        dup_status = "Rejected"
                        rev_by = admin_id
                        rev_at = now_iso
                        rev_note = "Separate nearby issue; kept independent."
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO duplicate_suggestions
                        (source_complaint_id, target_complaint_id, incident_group_id,
                         semantic_score, geo_distance_meters, geo_score, combined_score,
                         explanation, status, reviewed_by, reviewed_at, review_note, created_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            b["id"],
                            a["id"],
                            a["incident_group_id"],
                            round(sem, 4),
                            round(dist, 1),
                            round(g_score, 4),
                            round(combined, 4),
                            f"Semantic similarity {int(sem*100)}% • {int(dist)}m apart • Same category",
                            dup_status,
                            rev_by,
                            rev_at,
                            rev_note,
                            now_iso,
                        ),
                    )

        # 6. Seed Citizen Notifications (only if empty)
        existing_notifs = conn.execute("SELECT COUNT(*) FROM notifications").fetchone()[0]
        if existing_notifs == 0:
            sample_rows = conn.execute(
                "SELECT id, complaint_code, user_id, title, status, created_at FROM complaints ORDER BY created_at DESC LIMIT 80"
            ).fetchall()
            for r in sample_rows:
                conn.execute(
                    """
                    INSERT INTO notifications (user_id, complaint_id, title, message, notif_type, is_read, created_at)
                    VALUES (?, ?, ?, ?, 'submission', ?, ?)
                    """,
                    (
                        r["user_id"],
                        r["id"],
                        f"Complaint {r['complaint_code']} Submitted",
                        f"Your report \"{r['title']}\" has been logged in FIXORA.",
                        1 if rng.random() < 0.45 else 0,
                        r["created_at"],
                    ),
                )
                if r["status"] in ("In Progress", "Resolved", "Assigned"):
                    conn.execute(
                        """
                        INSERT INTO notifications (user_id, complaint_id, title, message, notif_type, is_read, created_at)
                        VALUES (?, ?, ?, ?, 'status', ?, ?)
                        """,
                        (
                            r["user_id"],
                            r["id"],
                            f"Status Update: {r['status']}",
                            f"{r['complaint_code']} is now marked as {r['status']}.",
                            1 if rng.random() < 0.35 else 0,
                            r["created_at"],
                        ),
                    )

        # 7. Seed Resolution Feedback (only if empty)
        existing_fb = conn.execute("SELECT COUNT(*) FROM feedback").fetchone()[0]
        if existing_fb == 0:
            resolved_rows = conn.execute(
                "SELECT id, user_id, resolved_at, created_at FROM complaints WHERE status = 'Resolved' LIMIT 45"
            ).fetchall()
            good_comments = [
                "Resolved promptly by the municipal team. Road is safe again.",
                "Good response time! Thank you FIXORA team.",
                "Problem fixed neatly and area cleaned thoroughly.",
                "Issue resolved, though monitoring may be needed during rains.",
                "Satisfied with the repair work.",
            ]
            mixed_comments = [
                "Patch work looks temporary, please inspect again after monsoon.",
                "Resolved after a slight delay, overall helpful.",
                "Cleaning was done but dustbin is still small for the lane.",
            ]
            for r in resolved_rows:
                rating = rng.choices([5, 4, 3, 2], weights=[0.38, 0.36, 0.18, 0.08])[0]
                confirmed = 1 if rating >= 3 else 0
                comment = rng.choice(good_comments if rating >= 4 else mixed_comments)
                conn.execute(
                    """
                    INSERT OR IGNORE INTO feedback (complaint_id, user_id, resolution_confirmed, rating, comments, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        r["id"],
                        r["user_id"],
                        confirmed,
                        rating,
                        comment,
                        r["resolved_at"] or r["created_at"],
                    ),
                )

        conn.execute(
            """
            INSERT INTO app_meta (key, value, updated_at)
            VALUES ('last_seeded_at', ?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
            """,
            (now_iso, now_iso),
        )

    return get_table_counts(target)


def _build_status_chain(final_status: str) -> list[str]:
    chains = {
        "Submitted": ["Submitted"],
        "Under Review": ["Submitted", "Under Review"],
        "Verified": ["Submitted", "Under Review", "Verified"],
        "Assigned": ["Submitted", "Under Review", "Verified", "Assigned"],
        "In Progress": ["Submitted", "Under Review", "Verified", "Assigned", "In Progress"],
        "Resolved": ["Submitted", "Under Review", "Verified", "Assigned", "In Progress", "Resolved"],
        "Reopened": ["Submitted", "Under Review", "Verified", "Assigned", "In Progress", "Resolved", "Reopened"],
        "Rejected": ["Submitted", "Under Review", "Rejected"],
    }
    return chains.get(final_status, ["Submitted"])


def _status_note(status: str, neighborhood: str) -> str:
    notes = {
        "Submitted": f"Complaint registered by citizen for {neighborhood}.",
        "Under Review": "Municipal desk reviewing description and location coordinates.",
        "Verified": "Incident verified and matched with area priority queue.",
        "Assigned": "Assigned to local Vizianagaram ward field crew.",
        "In Progress": "Field team actively working on site resolution.",
        "Resolved": "Work completed and marked resolved (synthetic demo history).",
        "Reopened": "Citizen reported issue persisted; reopened for follow-up.",
        "Rejected": "Marked out-of-scope or duplicate after manual review.",
    }
    return notes.get(status, f"Status changed to {status}.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed FIXORA SQLite database idempotently.")
    parser.add_argument("--reset", action="store_true", help="Drop all existing tables and re-seed from scratch.")
    parser.add_argument("--yes", action="store_true", help="Skip confirmation prompt when using --reset.")
    args = parser.parse_args()

    if args.reset and not args.yes:
        reply = input(
            "WARNING: --reset will DELETE ALL current FIXORA database data and restore the demo dataset.\n"
            "Type 'RESET' to continue: "
        ).strip()
        if reply != "RESET":
            print("Reset cancelled. Database untouched.")
            return

    counts = seed_database(reset=args.reset)
    action = "Reset & re-seeded" if args.reset else "Idempotently seeded"
    print(f"[FIXORA] {action} database at {DB_PATH}")
    for table, count in counts.items():
        print(f"  - {table}: {count}")


if __name__ == "__main__":
    main()
