"""Comprehensive automated test suite for FIXORA.

Runs against an isolated temporary SQLite database so live demo data is never
corrupted by test execution. Covers:
- Authentication & password hashing (all 13 demo accounts + invalid login + logout)
- Role-based access control & citizen privacy isolation
- Privilege escalation prevention on signup
- Database seeding completeness & idempotency (preserving admin edits!)
- Complaint creation, idempotency key, photo upload validation
- Multilingual (EN + TE + Tanglish) semantic duplicate detection
- Distant-location non-merging safeguard
- Haversine DBSCAN clustering & similarity threshold explorer
- Ground-truth evaluation metrics (TP, FP, TN, FN, Precision, Recall, F1, Purity)
- Complete 10-step End-to-End Hackathon Demonstration Workflow
"""
from __future__ import annotations

import io
import os
import tempfile
import unittest
from pathlib import Path

from PIL import Image

# Isolate test DB path BEFORE importing app
_TMP_DIR = tempfile.TemporaryDirectory()
_TEST_DB = Path(_TMP_DIR.name) / "test_fixora.db"
os.environ["FIXORA_DB_PATH"] = str(_TEST_DB)

import app as fixora_app_module
from backend.ai_engine import (
    cluster_by_threshold,
    detect_language,
    evaluate_duplicate_detection,
    find_duplicate_candidates,
    haversine_meters,
    run_dbscan_clustering,
)
from backend.database import db_session, get_table_counts
from backend.generate_dataset import DEMO_USERS
from backend.seed import SEED_ADMIN_PW, SEED_CITIZEN_PW, seed_database


class FixoraIntegrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        seed_database(_TEST_DB, reset=True)
        cls.app = fixora_app_module.create_app()
        cls.app.config["TESTING"] = True

    def setUp(self) -> None:
        self.client = self.app.test_client()

    def _login(self, email: str, password: str):
        return self.client.post("/api/auth/login", json={"email": email, "password": password})

    def _logout(self):
        return self.client.post("/api/auth/logout")

    # 1. Database & Seed Verification
    def test_01_seeded_counts_and_tables(self) -> None:
        counts = get_table_counts(_TEST_DB)
        self.assertGreaterEqual(counts["complaints"], 500)
        self.assertGreaterEqual(counts["users"], 11)
        self.assertGreaterEqual(counts["incident_groups"], 25)
        self.assertGreater(counts["duplicate_suggestions"], 10)
        self.assertGreater(counts["complaint_supports"], 10)
        self.assertGreater(counts["notifications"], 20)
        self.assertGreater(counts["feedback"], 15)
        self.assertGreater(counts["status_history"], 500)

    def test_02_seed_idempotency_and_preserves_admin_edits(self) -> None:
        before = get_table_counts(_TEST_DB)
        # Simulate an admin modifying a complaint status
        with db_session(_TEST_DB) as conn:
            conn.execute(
                "UPDATE complaints SET status = 'In Progress', resolution_notes = 'Admin Edit Check' WHERE complaint_code = 'FXR-0010'"
            )
        # Run seed again (without reset)
        after = seed_database(_TEST_DB, reset=False)
        self.assertEqual(before["users"], after["users"])
        self.assertEqual(before["complaints"], after["complaints"])
        self.assertEqual(before["incident_groups"], after["incident_groups"])
        # Confirm admin edit survived repeated seeding!
        with db_session(_TEST_DB) as conn:
            row = conn.execute(
                "SELECT status, resolution_notes FROM complaints WHERE complaint_code = 'FXR-0010'"
            ).fetchone()
        self.assertEqual(row["status"], "In Progress")
        self.assertEqual(row["resolution_notes"], "Admin Edit Check")

    # 2. Authentication & All Demo Accounts
    def test_03_all_demo_accounts_can_login_and_logout(self) -> None:
        for u in DEMO_USERS:
            pw = SEED_ADMIN_PW if u["role"] == "admin" else SEED_CITIZEN_PW
            resp = self._login(u["email"], pw)
            self.assertEqual(resp.status_code, 200, f"Login failed for {u['email']}")
            body = resp.get_json()
            self.assertEqual(body["user"]["role"], u["role"])
            self.assertNotIn("password_hash", body["user"])
            out = self._logout()
            self.assertEqual(out.status_code, 200)

    def test_04_invalid_login_rejected(self) -> None:
        resp = self._login("admin@fixora.demo", "WrongPassword!")
        self.assertEqual(resp.status_code, 401)
        resp2 = self._login("nonexistent@fixora.demo", "Citizen@2026")
        self.assertEqual(resp2.status_code, 401)

    def test_05_demo_accounts_endpoint_hides_secrets(self) -> None:
        resp = self.client.get("/api/demo/accounts")
        self.assertEqual(resp.status_code, 200)
        raw = resp.get_data(as_text=True)
        self.assertNotIn("password_hash", raw)
        self.assertNotIn(SEED_ADMIN_PW, raw)
        self.assertNotIn("scrypt:", raw)

    # 3. RBAC & Security
    def test_06_rbac_blocks_unauthenticated_and_citizen_admin_access(self) -> None:
        self.assertEqual(self.client.get("/api/admin/stats").status_code, 401)
        self.assertEqual(self.client.get("/api/citizen/dashboard").status_code, 401)

        self._login("ravi.kumar@fixora.demo", SEED_CITIZEN_PW)
        for admin_ep in (
            "/api/admin/stats",
            "/api/admin/complaints",
            "/api/admin/duplicates",
            "/api/admin/clustering",
            "/api/admin/evaluation",
            "/api/admin/users",
            "/api/admin/export/complaints.csv",
        ):
            r = self.client.get(admin_ep)
            self.assertEqual(r.status_code, 403, f"Citizen should NOT access {admin_ep}")
        self.assertEqual(self.client.post("/api/admin/demo/reset", json={"confirm": "RESET"}).status_code, 403)
        self._logout()

    def test_07_citizen_privacy_isolation(self) -> None:
        with db_session(_TEST_DB) as conn:
            other = conn.execute(
                """
                SELECT c.id FROM complaints c JOIN users u ON u.id = c.user_id
                WHERE u.email = 'ananya.challa@fixora.demo' LIMIT 1
                """
            ).fetchone()
        self._login("ravi.kumar@fixora.demo", SEED_CITIZEN_PW)
        r = self.client.get(f"/api/complaints/{other['id']}")
        self.assertEqual(r.status_code, 200)
        comp = r.get_json()["complaint"]
        # Private contact details must be stripped for other citizens
        self.assertNotIn("reporter_phone", comp)
        self.assertNotIn("reporter_email", comp)
        self.assertNotIn("ground_truth_label", comp)
        self._logout()

    def test_08_signup_prevents_role_escalation(self) -> None:
        r = self.client.post("/api/auth/signup", json={
            "full_name": "Test Citizen",
            "email": "escalate.test@example.com",
            "phone": "+91-99999-88888",
            "password": "SafePassword123",
            "role": "admin",  # attempted escalation!
        })
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.get_json()["user"]["role"], "citizen")
        self._logout()

    # 4. Photo Upload Validation
    def test_09_photo_validation_rejects_bad_file_and_accepts_png(self) -> None:
        self._login("ravi.kumar@fixora.demo", SEED_CITIZEN_PW)
        # Reject fake .txt file
        bad = self.client.post(
            "/api/complaints",
            data={
                "title": "Test bad photo upload",
                "description": "Testing invalid file rejection on complaint form.",
                "category": "Roads & Potholes",
                "neighborhood": "RTC Complex",
                "latitude": "18.1124",
                "longitude": "83.4018",
                "photo": (io.BytesIO(b"not an image"), "malware.txt"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(bad.status_code, 400)

        # Accept genuine PNG image generated with Pillow
        buf = io.BytesIO()
        Image.new("RGB", (64, 64), (18, 88, 184)).save(buf, format="PNG")
        buf.seek(0)
        good = self.client.post(
            "/api/complaints",
            data={
                "title": "Valid PNG evidence test",
                "description": "Small test complaint with valid PNG image attachment.",
                "category": "Other Infrastructure",
                "neighborhood": "Balaji Nagar",
                "latitude": "18.1155",
                "longitude": "83.3910",
                "idempotency_key": "test-valid-png-001",
                "photo": (buf, "evidence.png"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(good.status_code, 201)
        # Duplicate idempotency key should NOT create a second record
        dup_idem = self.client.post(
            "/api/complaints",
            data={
                "title": "Valid PNG evidence test",
                "description": "Small test complaint with valid PNG image attachment.",
                "category": "Other Infrastructure",
                "neighborhood": "Balaji Nagar",
                "latitude": "18.1155",
                "longitude": "83.3910",
                "idempotency_key": "test-valid-png-001",
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(dup_idem.status_code, 200)
        self.assertTrue(dup_idem.get_json().get("duplicate_request"))
        self._logout()

    # 5. AI Multilingual Duplicate Detection, Distant Safeguard, DBSCAN & Evaluation
    def test_10_multilingual_detection_and_distant_non_merge(self) -> None:
        self.assertEqual(detect_language("ఆర్టీసీ బస్ స్టాండ్ పక్కన రోడ్డులో పెద్ద గుంత"), "te")
        self.assertEqual(detect_language("RTC bus stand pakkana road lo pedda gunta undi"), "mixed")
        self.assertEqual(detect_language("Large pothole near the RTC bus stand"), "en")

        existing = [
            {
                "id": 1, "complaint_code": "FXR-0001",
                "title": "Large pothole near the RTC bus stand",
                "description": "Deep crater on road right beside RTC Complex bus station.",
                "category": "Roads & Potholes", "status": "Submitted",
                "neighborhood": "RTC Complex", "latitude": 18.1124, "longitude": 83.4018,
                "language": "en", "support_count": 2, "incident_group_id": 1,
            },
            {
                "id": 2, "complaint_code": "FXR-0002",
                "title": "Large pothole near bus stop in Gajularega",
                "description": "Deep crater on road right beside Gajularega bus stop.",
                "category": "Roads & Potholes", "status": "Submitted",
                "neighborhood": "Gajularega", "latitude": 18.1008, "longitude": 83.3842,
                "language": "en", "support_count": 1, "incident_group_id": 2,
            },
        ]
        # Verify distance between RTC and Gajularega is > 2km
        self.assertGreater(haversine_meters(18.1124, 83.4018, 18.1008, 83.3842), 2000)

        # Tanglish query near RTC should match #1 and NOT #2!
        cands = find_duplicate_candidates(
            new_complaint={
                "title": "RTC bus stand pakkana pedda gunta",
                "description": "Road lo pedda gunta undi beside RTC complex bus stand.",
                "category": "Roads & Potholes",
                "latitude": 18.1125, "longitude": 83.4017,
            },
            existing_complaints=existing,
            threshold=0.45,
            geo_radius_meters=600,
        )
        matched_ids = [c["complaint_id"] for c in cands]
        self.assertIn(1, matched_ids)
        self.assertNotIn(2, matched_ids)

    def test_11_dbscan_threshold_and_evaluation_apis(self) -> None:
        self._login("admin@fixora.demo", SEED_ADMIN_PW)

        # Stats
        st = self.client.get("/api/admin/stats")
        self.assertEqual(st.status_code, 200)
        self.assertGreaterEqual(st.get_json()["totals"]["complaints"], 500)

        # DBSCAN
        db = self.client.get("/api/admin/clustering?eps_meters=450&min_samples=4")
        self.assertEqual(db.status_code, 200)
        db_json = db.get_json()
        self.assertGreater(db_json["cluster_count"], 0)
        self.assertEqual(db_json["clustered_points"] + db_json["noise_count"], db_json["total_points"])

        # Threshold Explorer monotonic sanity: lower threshold >= higher threshold clusters merged
        low_t = self.client.get("/api/admin/threshold-explorer?threshold=0.35&geo_radius_meters=600").get_json()
        high_t = self.client.get("/api/admin/threshold-explorer?threshold=0.80&geo_radius_meters=600").get_json()
        self.assertGreaterEqual(low_t["clustered_complaints"], high_t["clustered_complaints"])

        # Ground-truth evaluation
        ev = self.client.get("/api/admin/evaluation")
        self.assertEqual(ev.status_code, 200)
        ev_json = ev.get_json()
        m = ev_json["metrics"]
        self.assertGreater(m["precision"], 0.5)
        self.assertGreater(m["recall"], 0.4)
        self.assertGreater(m["cluster_purity"], 0.8)
        self.assertGreater(ev_json["confusion_matrix"]["true_positives"], 0)

        # Export endpoints
        self.assertEqual(self.client.get("/api/admin/export/complaints.csv").status_code, 200)
        self.assertEqual(self.client.get("/api/admin/export/complaints.json").status_code, 200)
        self.assertEqual(self.client.get("/api/admin/export/users.csv").status_code, 200)
        self.assertEqual(self.client.get("/api/admin/export/evaluation.json").status_code, 200)
        self._logout()

    # 6. Complete 10-Step End-to-End Hackathon Demonstration Workflow!
    def test_12_complete_10_step_e2e_demo_workflow(self) -> None:
        # Step 1: Citizen A submits Telugu pothole complaint near RTC Complex
        self._login("lakshmi.p@fixora.demo", SEED_CITIZEN_PW)
        r1 = self.client.post("/api/complaints", json={
            "title": "ఆర్టీసీ కాంప్లెక్స్ గేటు వద్ద పెద్ద గుంత",
            "description": "ఆర్టీసీ బస్ స్టాండ్ ప్రధాన గేటు పక్కన రోడ్డులో చాలా పెద్ద గుంత ఉంది, ప్రమాదం జరుగుతోంది.",
            "category": "Roads & Potholes",
            "neighborhood": "RTC Complex",
            "latitude": 18.11252,
            "longitude": 83.40178,
        })
        self.assertEqual(r1.status_code, 201)
        cid_a = r1.get_json()["complaint"]["id"]
        self._logout()

        # Step 2 & 3: Citizen B submits similar English complaint & AI flags duplicate
        self._login("ravi.kumar@fixora.demo", SEED_CITIZEN_PW)
        r2 = self.client.post("/api/complaints", json={
            "title": "Huge pothole at RTC Complex main gate",
            "description": "Large dangerous pothole right beside RTC bus stand main gate causing accidents.",
            "category": "Roads & Potholes",
            "neighborhood": "RTC Complex",
            "latitude": 18.11255,
            "longitude": 83.40180,
        })
        self.assertEqual(r2.status_code, 201)
        cands = r2.get_json()["duplicate_candidates"]
        cid_b = r2.get_json()["complaint"]["id"]
        self.assertGreater(len(cands), 0, "Expected AI to detect duplicate candidate!")

        # Step 4 & 5: Citizen B joins Citizen A's incident -> support count increases
        rj = self.client.post(f"/api/complaints/{cid_a}/join", json={
            "source_complaint_id": cid_b,
            "note": "I saw the same pothole this morning.",
        })
        self.assertEqual(rj.status_code, 200)
        self.assertGreaterEqual(rj.get_json()["support_count"], 2)
        self._logout()

        # Step 6: Admin approves the duplicate suggestion
        self._login("admin@fixora.demo", SEED_ADMIN_PW)
        dups = self.client.get("/api/admin/duplicates?status=Pending").get_json()["suggestions"]
        match = next((d for d in dups if d["source_complaint_id"] == cid_b), None)
        self.assertIsNotNone(match, "Expected pending duplicate suggestion for Citizen B's complaint")
        rev = self.client.post(f"/api/admin/duplicates/{match['id']}/review", json={"decision": "approve"})
        self.assertEqual(rev.status_code, 200)

        # Step 7: Admin checks GIS map data includes the incident
        mdata = self.client.get("/api/admin/map?neighborhood=RTC%20Complex").get_json()
        self.assertIn(cid_a, [m["id"] for m in mdata["markers"]])

        # Step 8: Admin moves complaint In Progress -> Resolved
        st1 = self.client.post(f"/api/admin/complaints/{cid_a}/status", json={"status": "In Progress", "note": "Team dispatched."})
        self.assertEqual(st1.status_code, 200)
        st2 = self.client.post(f"/api/admin/complaints/{cid_a}/status", json={"status": "Resolved", "note": "Pothole filled and leveled."})
        self.assertEqual(st2.status_code, 200)
        self.assertGreaterEqual(st2.get_json()["notified_users"], 2)
        self._logout()

        # Step 9 & 10: Both citizens receive notifications & submit feedback
        self._login("lakshmi.p@fixora.demo", SEED_CITIZEN_PW)
        notifs_a = self.client.get("/api/notifications").get_json()["notifications"]
        self.assertTrue(any("Resolved" in n["title"] for n in notifs_a))
        fb_a = self.client.post(f"/api/complaints/{cid_a}/feedback", json={
            "resolution_confirmed": True, "rating": 5, "comments": "Quickly repaired, thank you!",
        })
        self.assertEqual(fb_a.status_code, 200)
        self._logout()

        self._login("ravi.kumar@fixora.demo", SEED_CITIZEN_PW)
        notifs_b = self.client.get("/api/notifications").get_json()["notifications"]
        self.assertTrue(any("Resolved" in n["title"] for n in notifs_b))
        fb_b = self.client.post(f"/api/complaints/{cid_a}/feedback", json={
            "resolution_confirmed": True, "rating": 4, "comments": "Road is smooth now.",
        })
        self.assertEqual(fb_b.status_code, 200)
        self._logout()


if __name__ == "__main__":
    unittest.main(verbosity=2)
