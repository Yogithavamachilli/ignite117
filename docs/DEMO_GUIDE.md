# FIXORA — Live Hackathon Demonstration Script (5–7 Minutes)

This guided walkthrough demonstrates every core capability using **real APIs and persistent SQLite database writes** — zero hardcoded mocks.

## Preparation (Before Judges Arrive)
1. Double-click `run_fixora.bat` (or run `python run_fixora.py`).
2. Confirm browser opens `http://127.0.0.1:5000/login`.
3. Optionally run `python -m backend.seed --reset` beforehand if you want a completely fresh database.

---

## Step-by-Step 10-Stage End-to-End Demo

| Step | Actor | Action | What Judges See |
|---|---|---|---|
| **1** | Citizen A (`lakshmi.p@fixora.demo` / `Citizen@2026`) | Click **Submit New Issue** → Category: `Roads & Potholes`, Area: `RTC Complex`, paste Telugu text: *"ఆర్టీసీ కాంప్లెక్స్ గేటు వద్ద పెద్ద గుంత"* | Clean responsive portal, EN/తెలుగు toggle, click-to-pin GPS map |
| **2** | Citizen B (`ravi.kumar@fixora.demo` / `Citizen@2026`) | Click **Try Sample RTC Pothole Complaint** (or enter English/Tanglish: *"RTC bus stand pakkana road lo pedda gunta"*) | Multilingual input handling (`TE-EN`) |
| **3** | AI Engine | Click **🤖 Check AI Duplicates First** | Live semantic + Haversine duplicate recommendations with match % & distance |
| **4** | Citizen B | Click **🤝 Join Existing Incident** | Avoids creating a duplicate ticket; redirects to Joined Incidents |
| **5** | Backend Priority Engine | Open the joined incident detail page | Support count incremented & transparent 4-factor priority bar recalculated |
| **6** | Admin (`admin@fixora.demo` / `FixoraAdmin@2026`) | Open **🤖 AI Duplicate Queue** → Click **Approve** | Side-by-side comparison, semantic/geo score breakdown, persistent DB approval |
| **7** | Admin | Open **🎚️ Threshold Explorer**, slide threshold from `0.35` → `0.75` | Live cluster merging/splitting (Problem Statement 1 #06) |
| **8** | Admin | Open **🗺️ GIS Map & DBSCAN**, toggle **Heatmap**, adjust `EPS` | 12 spatial hotspots + isolated noise points across Vizianagaram |
| **9** | Admin | Open **🎯 AI Evaluation** | Live Precision, Recall, F1, Cluster Purity, histogram & false positive analysis |
| **10** | Admin → Citizens | Update RTC incident status to **In Progress → Resolved**, switch back to Citizen A/B | Both citizens receive live notifications, submit star ratings, or reopen if unresolved |

---

## Bonus Talking Points for Judges
- **Zero Paid APIs / Offline Safe:** Works even if hackathon Wi-Fi drops — SQLite, scikit-learn TF-IDF+LSA, DBSCAN, SVG charts, and interactive Canvas GIS map run 100% locally.
- **No Blind Keyword Merging:** Show the distant-location safeguard (pothole at RTC Complex vs. Gajularega > 2km apart are **not** merged).
- **Separate Semantic vs. Geographic Clustering:** Explain why DBSCAN highlights spatial hotspots independently of semantic duplicate incident grouping.
- **Easy Downloads:** Open **Demo Guide & Export** to download live CSV, JSON, Evaluation Report, or `.db` backup.
