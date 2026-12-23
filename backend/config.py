"""FIXORA configuration module.

Reads configuration from environment variables with safe local defaults so the
hackathon demo runs immediately without external services or paid APIs.
"""
from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATASETS_DIR = BASE_DIR / "datasets"
UPLOADS_DIR = BASE_DIR / "uploads"
DEMO_PHOTOS_DIR = BASE_DIR / "static" / "demo_photos"

DB_PATH = Path(os.environ.get("FIXORA_DB_PATH", str(DATA_DIR / "fixora.db")))
SECRET_KEY = os.environ.get("FIXORA_SECRET_KEY", "fixora-local-dev-secret-change-in-production-v1")
DEBUG_MODE = os.environ.get("FIXORA_DEBUG", "false").lower() in ("1", "true", "yes")
HOST = os.environ.get("FIXORA_HOST", "127.0.0.1")
PORT = int(os.environ.get("FIXORA_PORT", "5000"))

ALLOWED_CORS_ORIGINS = [
    o.strip()
    for o in os.environ.get(
        "FIXORA_CORS_ORIGINS",
        "http://127.0.0.1:5000,http://localhost:5000",
    ).split(",")
    if o.strip()
]

# File upload constraints
ALLOWED_IMAGE_EXTENSIONS = {"jpg", "jpeg", "png"}
MAX_UPLOAD_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB

# Configurable AI & clustering defaults (tuned via offline benchmark on seeded set)
DEFAULT_SIMILARITY_THRESHOLD = float(os.environ.get("FIXORA_SIMILARITY_THRESHOLD", "0.45"))
DEFAULT_GEO_RADIUS_METERS = float(os.environ.get("FIXORA_GEO_RADIUS_METERS", "350"))
DEFAULT_DBSCAN_EPS_METERS = float(os.environ.get("FIXORA_DBSCAN_EPS_METERS", "200"))
DEFAULT_DBSCAN_MIN_SAMPLES = int(os.environ.get("FIXORA_DBSCAN_MIN_SAMPLES", "5"))

# Vizianagaram bounding box (approximate plausible urban/peri-urban bounds)
VZM_CENTER_LAT = 18.1067
VZM_CENTER_LON = 83.3956

CATEGORIES = [
    "Roads & Potholes",
    "Garbage Accumulation",
    "Drainage & Sewage",
    "Water Leakage",
    "Streetlight Failures",
    "Public Sanitation",
    "Other Infrastructure",
]

CATEGORY_COLORS = {
    "Roads & Potholes": "#e11d48",
    "Garbage Accumulation": "#d97706",
    "Drainage & Sewage": "#7c3aed",
    "Water Leakage": "#0284c7",
    "Streetlight Failures": "#eab308",
    "Public Sanitation": "#059669",
    "Other Infrastructure": "#475569",
}

CATEGORY_URGENCY = {
    "Drainage & Sewage": 0.90,
    "Water Leakage": 0.85,
    "Roads & Potholes": 0.80,
    "Streetlight Failures": 0.72,
    "Public Sanitation": 0.78,
    "Garbage Accumulation": 0.65,
    "Other Infrastructure": 0.55,
}

STATUSES = [
    "Submitted",
    "Under Review",
    "Verified",
    "Assigned",
    "In Progress",
    "Resolved",
    "Reopened",
    "Rejected",
]

ALLOWED_TRANSITIONS = {
    "Submitted": ["Under Review", "Verified", "Assigned", "In Progress", "Resolved", "Rejected"],
    "Under Review": ["Verified", "Assigned", "In Progress", "Resolved", "Rejected"],
    "Verified": ["Assigned", "In Progress", "Resolved", "Rejected"],
    "Assigned": ["In Progress", "Resolved", "Rejected", "Under Review"],
    "In Progress": ["Resolved", "Assigned", "Under Review", "Rejected"],
    "Resolved": ["Reopened", "In Progress"],
    "Reopened": ["Under Review", "Verified", "Assigned", "In Progress", "Resolved", "Rejected"],
    "Rejected": ["Under Review", "Reopened"],
}

# Ensure runtime directories exist
for _d in (DATA_DIR, DATASETS_DIR, UPLOADS_DIR, DEMO_PHOTOS_DIR):
    _d.mkdir(parents=True, exist_ok=True)
