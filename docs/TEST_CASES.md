# FIXORA — Automated & Manual Test Cases Matrix

Run all automated tests with:
```bash
python -m unittest discover -s tests -v
```
(Or double-click **`run_tests.bat`** on Windows.)

| ID | Category | Test Case Description | Expected Result | Automated? |
|---|---|---|---|---|
| **TC-01** | Database | Verify seeded record counts across all 9 relational tables | ≥500 complaints (520), ≥10 citizens (12), 1 admin, 32 incident groups, duplicate suggestions, supports, notifications, feedback & status history populated | Yes (`test_01`) |
| **TC-02** | Idempotency | Run `backend.seed` multiple times after simulating an admin edit | Row counts unchanged; admin status/note edits are preserved | Yes (`test_02`) |
| **TC-03** | Auth | Login & logout with all 13 synthetic demo accounts (1 admin + 12 citizens) | HTTP 200 for every account, correct role assigned, no `password_hash` leaked | Yes (`test_03`) |
| **TC-04** | Auth Security | Attempt login with invalid password or unknown email | HTTP 401 rejected | Yes (`test_04`) |
| **TC-05** | Secret Hygiene | Call `/api/demo/accounts` | Zero password hashes or plaintext admin credentials exposed | Yes (`test_05`) |
| **TC-06** | RBAC | Unauthenticated & citizen requests to `/api/admin/*` endpoints | 401 unauthenticated, 403 for ordinary citizens (including demo reset & exports) | Yes (`test_06`) |
| **TC-07** | Privacy | Citizen A requests Citizen B's complaint detail | Private phone, email, and internal ground-truth label stripped | Yes (`test_07`) |
| **TC-08** | Escalation | Public signup passes `"role": "admin"` | Backend forces `role = "citizen"` | Yes (`test_08`) |
| **TC-09** | Upload & Idempotency | Upload `.txt` disguised file, valid `.png`, and repeat submission key | `.txt` rejected (400), `.png` accepted (201), duplicate key deduplicated (200) | Yes (`test_09`) |
| **TC-10** | Multilingual AI | Match Telugu, Tanglish & English pothole near RTC; reject distant Gajularega pothole (>2km) | Nearby semantic match recommended; distant location excluded | Yes (`test_10`) |
| **TC-11** | AI & GIS | Execute DBSCAN, Threshold Explorer (0.35 vs 0.80), Evaluation metrics & CSV/JSON exports | Valid clusters + noise points; lower threshold clusters ≥ higher; Precision/Recall/F1/Purity computed from ground truth | Yes (`test_11`) |
| **TC-12** | E2E Workflow | Complete 10-step scenario: Telugu submit → English submit → AI detect → Join → Admin Approve → GIS verify → In Progress → Resolved → Both notified → Both submit feedback | Every step succeeds via live REST APIs & persists in SQLite | Yes (`test_12`) |
| **TC-13** | Manual UI | Open `/login` on mobile width (375px) and desktop (1440px); toggle EN / తెలుగు | Clean responsive layout, all visible strings switch cleanly | Manual |
| **TC-14** | Manual UI | Admin GIS tab: toggle Heatmap & DBSCAN clusters, click a complaint marker | Marker popup shows code, category, status, GPS, and View Details link | Manual |
| **TC-15** | Manual Reset | Admin Demo tab: try reset without typing `RESET`, then type `RESET` | Wrong input blocked; valid confirmation cleanly restores 520 demo records | Manual |
