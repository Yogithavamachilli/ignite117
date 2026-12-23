"""AI-Powered Duplicate Detection, Priority Scoring, DBSCAN Clustering & Evaluation.

Runs 100% locally with zero paid or external API dependencies using:
- Multilingual (English + Telugu Unicode + Transliterated Telugu/Tanglish) canonical preprocessing
- Hybrid Word TF-IDF + Character N-Gram TF-IDF + LSA (TruncatedSVD) semantic embeddings
- Haversine great-circle geographic proximity scoring
- DBSCAN (Haversine metric) geographic density clustering
- Transparent multi-factor priority scoring
- Ground-truth evaluation (TP, FP, TN, FN, Precision, Recall, F1, Cluster Purity)
"""
from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any

import numpy as np
from sklearn.cluster import DBSCAN
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.preprocessing import normalize

from backend.config import (
    CATEGORY_URGENCY,
    DEFAULT_DBSCAN_EPS_METERS,
    DEFAULT_DBSCAN_MIN_SAMPLES,
    DEFAULT_GEO_RADIUS_METERS,
    DEFAULT_SIMILARITY_THRESHOLD,
)

EARTH_RADIUS_METERS = 6_371_000.0

# ---------------------------------------------------------------------------
# Multilingual (Telugu Unicode + Tanglish + English) Canonical Concept Map
# ---------------------------------------------------------------------------
MULTILINGUAL_MAP: dict[str, str] = {
    # Telugu Unicode terms
    "రోడ్డు": "road",
    "రోడ్డుపై": "road",
    "రోడ్డులో": "road",
    "గుంత": "pothole",
    "గుంతలు": "pothole",
    "పెద్ద": "large",
    "పాడైంది": "damaged",
    "దెబ్బతింది": "damaged",
    "చెత్త": "garbage",
    "చెత్తకుప్ప": "garbage dump",
    "దుర్వాసన": "bad smell foul odor",
    "మురుగు": "drainage sewage",
    "డ్రైనేజీ": "drainage",
    "డ్రైనేజ్": "drainage",
    "నీరు": "water",
    "నీళ్లు": "water",
    "లీక్": "leakage",
    "లీకేజీ": "leakage",
    "పైప్": "pipeline pipe",
    "పైపు": "pipeline pipe",
    "పగిలింది": "burst broken",
    "స్ట్రీట్ లైట్": "streetlight",
    "లైట్": "streetlight light",
    "లైట్లు": "streetlight light",
    "వీధి దీపాలు": "streetlight",
    "వీధిదీపాలు": "streetlight",
    "చీకటి": "dark",
    "పనిచేయడం లేదు": "not working broken",
    "పని చేయట్లేదు": "not working broken",
    "పారిశుధ్యం": "sanitation",
    "మరుగుదొడ్డి": "toilet public sanitation",
    "టాయిలెట్": "toilet public sanitation",
    "బస్ స్టాండ్": "bus stand rtc complex",
    "బస్టాండ్": "bus stand rtc complex",
    "ఆర్టీసీ": "rtc complex",
    "కాంప్లెక్స్": "complex",
    "రైల్వే స్టేషన్": "railway station",
    "రైల్వే": "railway station",
    "స్టేషన్": "station",
    "ఆసుపత్రి": "hospital",
    "హాస్పిటల్": "hospital",
    "పాఠశాల": "school",
    "స్కూల్": "school",
    "మార్కెట్": "market",
    "పార్క్": "park",
    "గుడి": "temple",
    "దగ్గర": "near",
    "పక్కన": "beside near",
    "వద్ద": "near",
    "ప్రమాదం": "danger accident",
    "అత్యవసరం": "urgent danger",
    "నిండిపోయింది": "overflowing full",
    "పొంగుతోంది": "overflowing",
    "పాడైపోయింది": "broken damaged",
    "ఫుట్ పాత్": "footpath pavement",
    "ఫుట్పాత్": "footpath pavement",
    "వంతెన": "bridge flyover",
    "కల్వర్ట్": "culvert drain",
    "మ్యాన్ హోల్": "manhole",
    "మ్యాన్హోల్": "manhole",
    "తెరిచి": "open",
    "అందివ్వాలి": "repair fix",
    "బాగు": "repair fix",
    "చేయండి": "please fix",
    "సమస్య": "problem issue",
    "శుభ్రం": "clean sanitation",
    "వాసన": "smell odor",
    "దోమలు": "mosquitoes health hazard",
    # Transliterated Telugu (Tanglish)
    "gunta": "pothole",
    "guntalu": "pothole",
    "guntal": "pothole",
    "goyya": "pothole",
    "pedda": "large deep",
    "chinna": "small",
    "padipoyindi": "damaged broken",
    "padaindi": "damaged broken",
    "dabbathindi": "damaged broken",
    "pagilindi": "burst broken",
    "virigindi": "broken",
    "chetha": "garbage waste",
    "chetta": "garbage waste",
    "chethakupp": "garbage dump",
    "kuppaga": "dump pile",
    "vasana": "bad smell odor",
    "durvasana": "bad smell foul odor",
    "murugu": "sewage drainage",
    "neeru": "water",
    "neellu": "water",
    "nillu": "water",
    "pongutundi": "overflowing",
    "nindipoyindi": "overflowing full",
    "leakege": "leakage",
    "likage": "leakage",
    "leek": "leakage",
    "cheekati": "dark",
    "chikatiga": "dark",
    "panicheyatledu": "not working broken",
    "panicheyadam": "not working",
    "veedhi": "street",
    "deepalu": "streetlight",
    "dippam": "streetlight",
    "daggara": "near",
    "pakkana": "beside near",
    "vadda": "near",
    "mundu": "front near",
    "venuka": "behind near",
    "pramadam": "danger accident",
    "domalu": "mosquitoes health hazard",
    "shramam": "difficulty",
    "ibbandi": "difficulty hazard",
    "chala": "very large severe",
    "bagu": "repair",
    "cheyandi": "please fix",
    "samasya": "issue problem",
    "undi": "is there",
    "unnayi": "are there",
    "unna": "is",
    "lo": "in",
    "pai": "on",
    "mida": "on",
    "meeda": "on",
    "roadu": "road",
    "rasta": "road",
    "margam": "road",
    "gali": "drain lane",
    "kalva": "drain canal",
    "kaalva": "drain canal",
    "kaluva": "drain canal",
    "morigi": "sewage drain",
    "manhol": "manhole",
    "terichi": "open uncovered",
    "teracharu": "open uncovered",
    "tailet": "toilet sanitation",
    "shauchalayam": "toilet sanitation",
    "paresudhyam": "sanitation",
    "subhram": "clean",
    "aakasha": "open",
    "paatashala": "school",
    "asupatri": "hospital",
    "gudi": "temple",
    "kalava": "drain canal",
    "vastundi": "coming flowing",
    "pravahistundi": "flowing leaking",
    "kaarutundi": "leaking",
    "karutundi": "leaking",
    "vasthundi": "flowing",
    "velagadam": "glowing working",
    "velagadu": "not working dark",
    "velagatledu": "not working dark",
    "aaripoyindi": "turned off dark",
    "aripoyindi": "turned off dark",
    "busstand": "bus stand rtc complex",
    "rtc": "rtc complex",
}

ENGLISH_SYNONYM_MAP: dict[str, str] = {
    "potholes": "pothole",
    "pot hole": "pothole",
    "pot holes": "pothole",
    "pothol": "pothole",
    "crater": "pothole",
    "pit": "pothole",
    "pits": "pothole",
    "craters": "pothole",
    "broken road": "road damaged",
    "bad road": "road damaged",
    "damaged road": "road damaged",
    "cracked road": "road damaged",
    "uneven road": "road damaged",
    "trash": "garbage",
    "rubbish": "garbage",
    "waste": "garbage",
    "litter": "garbage",
    "dump": "garbage dump",
    "dumping": "garbage dump",
    "stink": "bad smell odor",
    "stinking": "bad smell odor",
    "foul": "bad smell odor",
    "odor": "smell odor",
    "odour": "smell odor",
    "drain": "drainage",
    "drains": "drainage",
    "sewer": "sewage drainage",
    "sewerage": "sewage drainage",
    "gutter": "drainage sewage",
    "clogged": "blocked overflowing",
    "choked": "blocked overflowing",
    "stagnant": "stagnant standing",
    "overflow": "overflowing",
    "leaking": "leakage",
    "leak": "leakage",
    "leaks": "leakage",
    "waterleak": "water leakage",
    "burst": "burst broken",
    "ruptured": "burst broken",
    "broken pipe": "pipeline burst broken",
    "pipe leak": "pipeline leakage",
    "pipeline": "pipeline pipe",
    "street light": "streetlight",
    "street lights": "streetlight",
    "streetlights": "streetlight",
    "lamp": "streetlight",
    "lamps": "streetlight",
    "lamppost": "streetlight",
    "darkness": "dark",
    "blackout": "dark not working",
    "outage": "not working",
    "faulty": "not working broken",
    "defective": "not working broken",
    "nonfunctional": "not working",
    "washroom": "toilet public sanitation",
    "restroom": "toilet public sanitation",
    "urinal": "toilet public sanitation",
    "latrine": "toilet public sanitation",
    "toilets": "toilet public sanitation",
    "unhygienic": "dirty sanitation",
    "filthy": "dirty sanitation",
    "dirty": "dirty",
    "pavement": "footpath",
    "sidewalk": "footpath",
    "bus station": "bus stand rtc complex",
    "busstop": "bus stand",
    "bus stop": "bus stand",
    "huge": "large",
    "big": "large",
    "massive": "large",
    "deep": "deep large",
    "severe": "severe urgent",
    "emergency": "urgent danger",
    "hazardous": "danger hazard",
    "hazard": "danger hazard",
    "dangerous": "danger",
    "accident": "accident danger",
    "accidents": "accident danger",
    "kids": "school children",
    "children": "school children",
    "elderly": "senior citizens",
    "manholes": "manhole",
    "uncovered": "open uncovered",
    "divider": "road divider median",
    "median": "road divider median",
    "speedbreaker": "speed breaker",
    "zebra": "zebra crossing",
    "traffic signal": "signal light traffic",
    "junction": "junction crossing",
}

STOPWORDS = {
    "the", "is", "are", "was", "were", "a", "an", "and", "or", "of", "to", "in",
    "on", "at", "for", "with", "this", "that", "there", "has", "have", "been",
    "from", "it", "its", "be", "very", "please", "kindly", "sir", "madam",
    "since", "days", "day", "here", "our", "we", "they", "their", "need",
    "needs", "facing", "lot", "many", "some", "also", "not", "no", "really",
    "causing", "getting", "becoming", "area", "people", "residents", "everyone",
}

URGENCY_KEYWORDS = {
    "accident", "danger", "urgent", "emergency", "hazard", "hospital",
    "school", "children", "open", "manhole", "uncovered", "electric",
    "shock", "wire", "spark", "sewage", "overflowing", "burst", "flood",
    "dark", "mosquitoes", "disease", "severe", "deep", "large", "collapse",
    "blocked", "fire", "health", "contamination", "drinking",
}

HIGH_FOOTFALL_LANDMARKS = [
    "rtc", "complex", "bus stand", "railway", "station", "hospital",
    "government hospital", "school", "college", "market", "collectorate",
    "main road", "clock tower", "kota", "fort", "three lantern",
]

# Pre-compile regexes for phrase replacement
_TELUGU_PHRASES = sorted(
    [(k, v) for k, v in MULTILINGUAL_MAP.items() if any("\u0c00" <= ch <= "\u0c7f" for ch in k)],
    key=lambda kv: -len(kv[0]),
)
_EN_PHRASES = sorted(
    [(k, v) for k, v in ENGLISH_SYNONYM_MAP.items() if " " in k],
    key=lambda kv: -len(kv[0]),
)


def preprocess_text(text: str, title: str = "", location: str = "") -> str:
    """Normalize English, Telugu Unicode, and Tanglish text into canonical tokens."""
    combined = f"{title} {text} {location}".lower().strip()
    if not combined:
        return ""

    # Map multi-word Telugu phrases first
    for src, tgt in _TELUGU_PHRASES:
        if src in combined:
            combined = combined.replace(src, f" {tgt} ")

    # Normalize punctuation while retaining alphanumeric & Telugu chars
    combined = re.sub(r"[^\w\s\u0c00-\u0c7f]", " ", combined)
    combined = re.sub(r"\s+", " ", combined).strip()

    # Map English multi-word synonyms
    for src, tgt in _EN_PHRASES:
        if src in combined:
            combined = combined.replace(src, f" {tgt} ")

    tokens: list[str] = []
    for tok in combined.split():
        # Replace Tanglish or single-word synonym
        mapped = MULTILINGUAL_MAP.get(tok) or ENGLISH_SYNONYM_MAP.get(tok)
        if mapped:
            for mt in mapped.split():
                if mt not in STOPWORDS and len(mt) > 1:
                    tokens.append(mt)
        else:
            if tok not in STOPWORDS and len(tok) > 1:
                tokens.append(tok)

    return " ".join(tokens)


def detect_language(text: str) -> str:
    """Lightweight heuristic language detector: 'te', 'mixed', or 'en'."""
    has_telugu = any("\u0c00" <= ch <= "\u0c7f" for ch in text)
    ascii_letters = sum(1 for ch in text if "a" <= ch.lower() <= "z")
    low = text.lower()
    tanglish_hits = sum(
        1
        for k in (
            "gunta", "guntalu", "chetha", "chetta", "murugu", "neeru",
            "neellu", "pakkana", "daggara", "vadda", "pedda", "cheekati",
            "panicheyatledu", "vasana", "padipoyindi", "pagilindi", "undi",
            "cheyandi", "velagatledu", "pongutundi", "pramadam", "ibbandi",
            "roadu", "kalva", "kaluva", "karutundi",
        )
        if re.search(rf"\b{k}\b", low)
    )
    if has_telugu and ascii_letters > 8:
        return "mixed"
    if has_telugu:
        return "te"
    if tanglish_hits >= 1:
        return "mixed"
    return "en"


def haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in meters between two GPS coordinates."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    )
    return 2.0 * EARTH_RADIUS_METERS * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


def geo_proximity_score(distance_meters: float, radius_meters: float = DEFAULT_GEO_RADIUS_METERS) -> float:
    """Convert distance in meters to a smooth [0, 1] proximity score."""
    if distance_meters <= 30.0:
        return 1.0
    score = math.exp(-distance_meters / max(150.0, radius_meters * 0.75))
    return float(max(0.0, min(1.0, score)))


def calculate_priority(
    description: str,
    category: str,
    neighborhood: str,
    location_description: str = "",
    support_count: int = 1,
    cluster_size: int = 1,
    created_at: str | None = None,
    is_recurring: bool = False,
) -> dict[str, Any]:
    """Transparent multi-factor priority score (0-100) with explainable breakdown."""
    norm = preprocess_text(description, "", f"{neighborhood} {location_description}")
    tokens = set(norm.split())

    # 1. Frequency / Community support factor (0-30 pts)
    effective_reports = max(support_count, cluster_size)
    freq_raw = min(1.0, math.log1p(effective_reports) / math.log1p(12))
    freq_pts = round(freq_raw * 30.0, 1)

    # 2. Urgency / Safety severity factor (0-35 pts)
    cat_base = CATEGORY_URGENCY.get(category, 0.6)
    urgency_hits = sorted(tokens & URGENCY_KEYWORDS)
    kw_boost = min(0.28, len(urgency_hits) * 0.07)
    urgency_raw = min(1.0, cat_base * 0.75 + kw_boost)
    urgency_pts = round(urgency_raw * 35.0, 1)

    # 3. High-footfall Location factor (0-20 pts)
    loc_text = f"{neighborhood} {location_description} {description}".lower()
    landmark_hits = [lm for lm in HIGH_FOOTFALL_LANDMARKS if lm in loc_text]
    loc_raw = min(1.0, 0.35 + len(landmark_hits) * 0.25 + (0.20 if is_recurring else 0.0))
    loc_pts = round(loc_raw * 20.0, 1)

    # 4. Persistence / Age factor (0-15 pts)
    days_open = 1.0
    if created_at:
        try:
            dt = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            days_open = max(0.0, (datetime.now(timezone.utc) - dt).total_seconds() / 86400.0)
        except Exception:
            days_open = 1.0
    age_raw = min(1.0, days_open / 30.0)
    age_pts = round(age_raw * 15.0, 1)

    total = round(min(100.0, max(5.0, freq_pts + urgency_pts + loc_pts + age_pts)), 1)
    if total >= 72:
        level = "Critical"
    elif total >= 54:
        level = "High"
    elif total >= 36:
        level = "Medium"
    else:
        level = "Low"

    return {
        "score": total,
        "level": level,
        "factors": {
            "frequency_pts": freq_pts,
            "frequency_max": 30,
            "effective_reports": effective_reports,
            "urgency_pts": urgency_pts,
            "urgency_max": 35,
            "urgency_keywords": urgency_hits[:6],
            "location_pts": loc_pts,
            "location_max": 20,
            "landmark_hits": landmark_hits[:4],
            "is_recurring": bool(is_recurring),
            "age_pts": age_pts,
            "age_max": 15,
            "days_open": round(days_open, 1),
        },
    }


def compute_semantic_similarity_matrix(records: list[dict[str, Any]]) -> tuple[np.ndarray, dict[str, Any]]:
    """Build hybrid Word TF-IDF + Char N-gram TF-IDF + LSA similarity matrix."""
    n = len(records)
    if n == 0:
        return np.zeros((0, 0), dtype=np.float32), {"word_features": 0, "char_features": 0, "lsa_components": 0}
    if n == 1:
        return np.ones((1, 1), dtype=np.float32), {"word_features": 0, "char_features": 0, "lsa_components": 0}

    # Note: we intentionally focus semantic vectors on issue description/title/category
    # rather than neighborhood name alone, so geo matching stays cleanly separated!
    corpus = [
        r.get("normalized_text")
        or preprocess_text(r.get("description", ""), r.get("title", ""), "")
        for r in records
    ]
    # Fallback guard if any doc became empty
    corpus = [c if c.strip() else (r.get("category", "issue").lower()) for c, r in zip(corpus, records)]

    word_vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, min_df=1, max_features=3500)
    X_word = word_vec.fit_transform(corpus)

    char_vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True, min_df=1, max_features=4500)
    X_char = char_vec.fit_transform(corpus)

    sim_word = cosine_similarity(X_word)
    sim_char = cosine_similarity(X_char)

    # LSA semantic embedding for capturing paraphrased / indirect synonyms
    max_comp = min(48, X_word.shape[1] - 1, n - 1)
    if max_comp >= 4:
        svd = TruncatedSVD(n_components=max_comp, random_state=42)
        X_lsa = normalize(svd.fit_transform(X_word))
        sim_lsa = np.clip(cosine_similarity(X_lsa), 0.0, 1.0)
    else:
        max_comp = 0
        sim_lsa = sim_word

    combined = 0.45 * sim_word + 0.25 * sim_char + 0.30 * sim_lsa
    np.clip(combined, 0.0, 1.0, out=combined)
    np.fill_diagonal(combined, 1.0)

    meta = {
        "word_features": int(X_word.shape[1]),
        "char_features": int(X_char.shape[1]),
        "lsa_components": int(max_comp),
    }
    return combined.astype(np.float32), meta


def _haversine_matrix_meters(lats: np.ndarray, lons: np.ndarray) -> np.ndarray:
    """Vectorized pairwise Haversine distance matrix in meters."""
    rad_lat = np.radians(lats)
    rad_lon = np.radians(lons)
    dlat = rad_lat[:, None] - rad_lat[None, :]
    dlon = rad_lon[:, None] - rad_lon[None, :]
    a = (
        np.sin(dlat / 2.0) ** 2
        + np.cos(rad_lat[:, None]) * np.cos(rad_lat[None, :]) * np.sin(dlon / 2.0) ** 2
    )
    a = np.clip(a, 0.0, 1.0)
    return 2.0 * EARTH_RADIUS_METERS * np.arctan2(np.sqrt(a), np.sqrt(1.0 - a))


def find_duplicate_candidates(
    new_complaint: dict[str, Any],
    existing_complaints: list[dict[str, Any]],
    threshold: float = DEFAULT_SIMILARITY_THRESHOLD,
    geo_radius_meters: float = DEFAULT_GEO_RADIUS_METERS,
    top_k: int = 6,
) -> list[dict[str, Any]]:
    """Compare a newly submitted complaint against existing complaints.

    Returns ranked duplicate candidates with semantic score, geographic distance,
    combined score, and human-readable explanation. Distant complaints (> geo_radius)
    are excluded from merge recommendations.
    """
    if not existing_complaints:
        return []

    query_record = dict(new_complaint)
    query_record["normalized_text"] = preprocess_text(
        new_complaint.get("description", ""),
        new_complaint.get("title", ""),
        "",
    )
    all_records = [query_record] + existing_complaints
    sim_matrix, _ = compute_semantic_similarity_matrix(all_records)
    sem_scores = sim_matrix[0, 1:]

    q_lat = float(new_complaint.get("latitude", 18.1067))
    q_lon = float(new_complaint.get("longitude", 83.3956))
    q_cat = new_complaint.get("category", "")

    candidates: list[dict[str, Any]] = []
    for idx, ex in enumerate(existing_complaints):
        sem = float(sem_scores[idx])
        dist_m = haversine_meters(q_lat, q_lon, float(ex["latitude"]), float(ex["longitude"]))
        g_score = geo_proximity_score(dist_m, geo_radius_meters)
        same_cat = (ex.get("category") == q_cat)

        # Penalize cross-category and distant complaints so we don't blindly merge keywords
        cat_factor = 1.0 if same_cat else 0.72
        dist_penalty = 1.0 if dist_m <= geo_radius_meters else max(0.12, 0.45 * math.exp(-(dist_m - geo_radius_meters) / 600.0))

        combined = float(max(0.0, min(1.0, (0.62 * sem + 0.38 * g_score) * cat_factor * dist_penalty)))

        # Surface strong candidates within radius (or close semantic match near boundary)
        if combined >= threshold and dist_m <= geo_radius_meters * 1.15:
            reasons = []
            if same_cat:
                reasons.append("Same category")
            if sem >= 0.45:
                reasons.append(f"High semantic similarity ({int(round(sem * 100))}%)")
            elif sem >= 0.25:
                reasons.append(f"Moderate wording overlap ({int(round(sem * 100))}%)")
            reasons.append(f"{int(round(dist_m))}m away")
            candidates.append({
                "complaint_id": ex["id"],
                "complaint_code": ex["complaint_code"],
                "incident_group_id": ex.get("incident_group_id"),
                "title": ex["title"],
                "description": ex["description"],
                "category": ex["category"],
                "status": ex["status"],
                "neighborhood": ex["neighborhood"],
                "latitude": ex["latitude"],
                "longitude": ex["longitude"],
                "language": ex.get("language", "en"),
                "support_count": ex.get("support_count", 1),
                "semantic_score": round(sem, 4),
                "geo_distance_meters": round(dist_m, 1),
                "geo_score": round(g_score, 4),
                "combined_score": round(combined, 4),
                "explanation": " • ".join(reasons),
            })

    candidates.sort(key=lambda c: c["combined_score"], reverse=True)
    return candidates[:top_k]


def cluster_by_threshold(
    complaints: list[dict[str, Any]],
    threshold: float = DEFAULT_SIMILARITY_THRESHOLD,
    geo_radius_meters: float = DEFAULT_GEO_RADIUS_METERS,
) -> dict[str, Any]:
    """Dynamic threshold explorer: group complaints via connected components.

    Demonstrates how cluster membership merges/splits as the user adjusts the
    similarity threshold slider (Problem Statement 1 Requirement #06).
    """
    n = len(complaints)
    if n == 0:
        return {
            "threshold": threshold,
            "geo_radius_meters": geo_radius_meters,
            "total_complaints": 0,
            "cluster_count": 0,
            "multi_member_clusters": 0,
            "singleton_count": 0,
            "largest_cluster_size": 0,
            "avg_cluster_size": 0.0,
            "clusters": [],
        }

    sim_matrix, model_meta = compute_semantic_similarity_matrix(complaints)
    lats = np.array([float(c["latitude"]) for c in complaints], dtype=np.float64)
    lons = np.array([float(c["longitude"]) for c in complaints], dtype=np.float64)
    dist_matrix = _haversine_matrix_meters(lats, lons)

    # Disjoint set (Union-Find)
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    cats = [c.get("category", "") for c in complaints]
    edges_count = 0
    for i in range(n):
        for j in range(i + 1, n):
            if cats[i] != cats[j]:
                continue
            d = float(dist_matrix[i, j])
            if d > geo_radius_meters:
                continue
            sem = float(sim_matrix[i, j])
            g_score = geo_proximity_score(d, geo_radius_meters)
            combined = 0.62 * sem + 0.38 * g_score
            if combined >= threshold:
                union(i, j)
                edges_count += 1

    groups: dict[int, list[int]] = defaultdict(list)
    for i in range(n):
        groups[find(i)].append(i)

    multi_clusters = []
    singleton_count = 0
    for members in groups.values():
        if len(members) == 1:
            singleton_count += 1
            continue
        sub = [complaints[idx] for idx in members]
        cat_counts = Counter(c["category"] for c in sub)
        nb_counts = Counter(c["neighborhood"] for c in sub)
        dom_cat = cat_counts.most_common(1)[0][0]
        dom_nb = nb_counts.most_common(1)[0][0]

        # Average intra-cluster semantic similarity
        pair_sims = []
        for a_i in range(len(members)):
            for b_i in range(a_i + 1, len(members)):
                pair_sims.append(float(sim_matrix[members[a_i], members[b_i]]))
        avg_sim = float(np.mean(pair_sims)) if pair_sims else 1.0

        # Representative summary from most-supported or earliest item
        rep = max(sub, key=lambda c: (c.get("support_count", 1), len(c.get("title", ""))))
        multi_clusters.append({
            "cluster_label": f"{dom_cat} — {dom_nb}",
            "representative_title": rep["title"],
            "category": dom_cat,
            "neighborhood": dom_nb,
            "size": len(sub),
            "avg_semantic_similarity": round(avg_sim, 3),
            "languages": dict(Counter(c.get("language", "en") for c in sub)),
            "centroid_lat": round(float(np.mean([c["latitude"] for c in sub])), 6),
            "centroid_lon": round(float(np.mean([c["longitude"] for c in sub])), 6),
            "sample_members": [
                {
                    "id": c["id"],
                    "complaint_code": c["complaint_code"],
                    "title": c["title"],
                    "language": c.get("language", "en"),
                    "status": c["status"],
                    "neighborhood": c["neighborhood"],
                }
                for c in sub[:8]
            ],
        })

    multi_clusters.sort(key=lambda cl: cl["size"], reverse=True)
    sizes = [cl["size"] for cl in multi_clusters]
    return {
        "threshold": round(threshold, 2),
        "geo_radius_meters": round(geo_radius_meters, 0),
        "total_complaints": n,
        "edges_above_threshold": edges_count,
        "cluster_count": len(groups),
        "multi_member_clusters": len(multi_clusters),
        "singleton_count": singleton_count,
        "clustered_complaints": int(sum(sizes)),
        "largest_cluster_size": int(max(sizes)) if sizes else 1,
        "avg_cluster_size": round(float(np.mean(sizes)), 2) if sizes else 1.0,
        "model_meta": model_meta,
        "clusters": multi_clusters[:30],
    }


def run_dbscan_clustering(
    complaints: list[dict[str, Any]],
    eps_meters: float = DEFAULT_DBSCAN_EPS_METERS,
    min_samples: int = DEFAULT_DBSCAN_MIN_SAMPLES,
) -> dict[str, Any]:
    """Run geographic density clustering with DBSCAN using Haversine distance.

    Note: Geographic clustering is intentionally kept separate from semantic
    duplicate grouping to highlight municipal hotspot areas without merging
    unrelated complaints solely due to proximity.
    """
    if not complaints:
        return {
            "eps_meters": eps_meters,
            "min_samples": min_samples,
            "total_points": 0,
            "cluster_count": 0,
            "noise_count": 0,
            "clusters": [],
            "assignments": {},
        }

    coords_rad = np.radians([[float(c["latitude"]), float(c["longitude"])] for c in complaints])
    eps_rad = float(eps_meters) / EARTH_RADIUS_METERS

    db = DBSCAN(eps=eps_rad, min_samples=int(min_samples), metric="haversine", algorithm="ball_tree")
    labels = db.fit_predict(coords_rad)

    grouped: dict[int, list[dict[str, Any]]] = defaultdict(list)
    assignments: dict[int, int] = {}
    for c, lbl in zip(complaints, labels):
        lbl_int = int(lbl)
        assignments[int(c["id"])] = lbl_int
        grouped[lbl_int].append(c)

    noise_count = len(grouped.pop(-1, []))
    clusters_out: list[dict[str, Any]] = []

    for lbl_int, members in sorted(grouped.items(), key=lambda kv: -len(kv[1])):
        lats = [float(m["latitude"]) for m in members]
        lons = [float(m["longitude"]) for m in members]
        cat_counts = Counter(m["category"] for m in members)
        nb_counts = Counter(m["neighborhood"] for m in members)
        status_counts = Counter(m["status"] for m in members)
        recurring_count = sum(1 for m in members if m.get("is_recurring"))

        # Compute approximate cluster radius in meters from centroid
        c_lat = float(np.mean(lats))
        c_lon = float(np.mean(lons))
        dists = [haversine_meters(c_lat, c_lon, lat, lon) for lat, lon in zip(lats, lons)]
        radius_m = float(max(dists)) if dists else 0.0
        area_km2 = max(0.05, math.pi * ((radius_m / 1000.0) ** 2))
        density_per_km2 = round(len(members) / area_km2, 1)

        dom_nb = nb_counts.most_common(1)[0][0]
        dom_cat = cat_counts.most_common(1)[0][0]

        clusters_out.append({
            "cluster_id": lbl_int,
            "name": f"Hotspot #{lbl_int + 1}: {dom_nb}",
            "neighborhood": dom_nb,
            "dominant_category": dom_cat,
            "complaint_count": len(members),
            "recurring_count": recurring_count,
            "unresolved_count": sum(1 for m in members if m["status"] not in ("Resolved", "Rejected")),
            "centroid_lat": round(c_lat, 6),
            "centroid_lon": round(c_lon, 6),
            "radius_meters": round(max(120.0, radius_m), 1),
            "density_per_km2": density_per_km2,
            "category_breakdown": dict(cat_counts.most_common()),
            "status_breakdown": dict(status_counts),
            "is_hotspot": len(members) >= max(min_samples + 4, 10),
            "members": [
                {
                    "id": m["id"],
                    "complaint_code": m["complaint_code"],
                    "title": m["title"],
                    "category": m["category"],
                    "status": m["status"],
                    "neighborhood": m["neighborhood"],
                    "latitude": m["latitude"],
                    "longitude": m["longitude"],
                }
                for m in members[:25]
            ],
        })

    return {
        "algorithm": "DBSCAN (Haversine metric)",
        "eps_meters": float(eps_meters),
        "min_samples": int(min_samples),
        "total_points": len(complaints),
        "cluster_count": len(clusters_out),
        "clustered_points": len(complaints) - noise_count,
        "noise_count": noise_count,
        "hotspot_count": sum(1 for cl in clusters_out if cl["is_hotspot"]),
        "clusters": clusters_out,
        "assignments": assignments,
    }


def evaluate_duplicate_detection(
    complaints: list[dict[str, Any]],
    threshold: float = DEFAULT_SIMILARITY_THRESHOLD,
    geo_radius_meters: float = DEFAULT_GEO_RADIUS_METERS,
) -> dict[str, Any]:
    """Evaluate semantic + geographic duplicate detection against ground-truth labels.

    Computes TP, FP, TN, FN, Precision, Recall, F1-score, Cluster Purity,
    similarity distribution histogram, and sample correct/incorrect pairs.
    """
    labeled = [c for c in complaints if c.get("ground_truth_label")]
    n = len(labeled)
    if n < 2:
        return {"error": "Not enough labeled records for evaluation.", "labeled_count": n}

    sim_matrix, model_meta = compute_semantic_similarity_matrix(labeled)
    lats = np.array([float(c["latitude"]) for c in labeled], dtype=np.float64)
    lons = np.array([float(c["longitude"]) for c in labeled], dtype=np.float64)
    dist_matrix = _haversine_matrix_meters(lats, lons)

    gt_labels = [str(c["ground_truth_label"]) for c in labeled]
    cats = [str(c.get("category", "")) for c in labeled]

    tp = fp = tn = fn = 0
    same_incident_scores: list[float] = []
    diff_incident_scores: list[float] = []
    correct_examples: list[dict[str, Any]] = []
    fp_examples: list[dict[str, Any]] = []
    fn_examples: list[dict[str, Any]] = []

    # Predicted clusters for purity calculation
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    # Note: Records with prefix "UNIQ_" represent ungrouped singleton incidents
    def is_same_incident(i: int, j: int) -> bool:
        li, lj = gt_labels[i], gt_labels[j]
        if li.startswith("UNIQ_") or lj.startswith("UNIQ_"):
            return False
        return li == lj

    bins = [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.01]
    hist_same = [0] * 10
    hist_diff = [0] * 10

    for i in range(n):
        for j in range(i + 1, n):
            same_gt = is_same_incident(i, j)
            sem = float(sim_matrix[i, j])
            dist_m = float(dist_matrix[i, j])
            g_score = geo_proximity_score(dist_m, geo_radius_meters)
            same_cat = (cats[i] == cats[j])
            cat_factor = 1.0 if same_cat else 0.72
            dist_penalty = 1.0 if dist_m <= geo_radius_meters else max(0.12, 0.45 * math.exp(-(dist_m - geo_radius_meters) / 600.0))
            combined = float(max(0.0, min(1.0, (0.62 * sem + 0.38 * g_score) * cat_factor * dist_penalty)))

            pred_dup = (same_cat and dist_m <= geo_radius_meters and (0.62 * sem + 0.38 * g_score) >= threshold)
            if pred_dup:
                union(i, j)

            # Histogram bin
            b_idx = min(9, max(0, int(combined * 10)))
            if same_gt:
                hist_same[b_idx] += 1
                same_incident_scores.append(combined)
            else:
                hist_diff[b_idx] += 1
                if len(diff_incident_scores) < 20000:
                    diff_incident_scores.append(combined)

            if same_gt and pred_dup:
                tp += 1
                if len(correct_examples) < 8:
                    correct_examples.append({
                        "a_code": labeled[i]["complaint_code"],
                        "a_title": labeled[i]["title"],
                        "a_lang": labeled[i].get("language", "en"),
                        "b_code": labeled[j]["complaint_code"],
                        "b_title": labeled[j]["title"],
                        "b_lang": labeled[j].get("language", "en"),
                        "semantic_score": round(sem, 3),
                        "distance_m": round(dist_m, 1),
                        "combined_score": round(combined, 3),
                        "ground_truth": gt_labels[i],
                    })
            elif (not same_gt) and pred_dup:
                fp += 1
                if len(fp_examples) < 6:
                    fp_examples.append({
                        "a_code": labeled[i]["complaint_code"],
                        "a_title": labeled[i]["title"],
                        "a_gt": gt_labels[i],
                        "b_code": labeled[j]["complaint_code"],
                        "b_title": labeled[j]["title"],
                        "b_gt": gt_labels[j],
                        "semantic_score": round(sem, 3),
                        "distance_m": round(dist_m, 1),
                        "combined_score": round(combined, 3),
                    })
            elif same_gt and (not pred_dup):
                fn += 1
                if len(fn_examples) < 6:
                    fn_examples.append({
                        "a_code": labeled[i]["complaint_code"],
                        "a_title": labeled[i]["title"],
                        "a_lang": labeled[i].get("language", "en"),
                        "b_code": labeled[j]["complaint_code"],
                        "b_title": labeled[j]["title"],
                        "b_lang": labeled[j].get("language", "en"),
                        "semantic_score": round(sem, 3),
                        "distance_m": round(dist_m, 1),
                        "combined_score": round(combined, 3),
                        "ground_truth": gt_labels[i],
                    })
            else:
                tn += 1

    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    accuracy = (tp + tn) / (tp + tn + fp + fn) if (tp + tn + fp + fn) > 0 else 0.0

    # Cluster Purity over predicted clusters
    pred_clusters: dict[int, list[str]] = defaultdict(list)
    for i in range(n):
        pred_clusters[find(i)].append(gt_labels[i])
    purity_sum = sum(Counter(lbls).most_common(1)[0][1] for lbls in pred_clusters.values())
    cluster_purity = purity_sum / n if n > 0 else 0.0

    # Count ground-truth groups
    gt_multi_groups = {
        lbl: cnt for lbl, cnt in Counter(gt_labels).items() if (not lbl.startswith("UNIQ_")) and cnt > 1
    }

    return {
        "evaluation_note": (
            "Offline benchmark computed dynamically on synthetic demonstration complaints "
            "using ground-truth incident labels (kept strictly separate from AI predictions). "
            "Do not treat as real-world municipal production accuracy."
        ),
        "methodology": (
            "Pairwise evaluation across all labeled complaints. Text is preprocessed using "
            "Telugu/Tanglish-to-English canonical normalization + synonym expansion, then scored "
            "with hybrid Word TF-IDF (45%), Character N-gram TF-IDF (25%), and TruncatedSVD LSA (30%). "
            "Combined score blends semantic similarity (62%) and Haversine proximity (38%) with "
            "hard geographic radius filtering."
        ),
        "threshold": round(threshold, 2),
        "geo_radius_meters": round(geo_radius_meters, 0),
        "labeled_count": n,
        "total_pairs": tp + fp + tn + fn,
        "ground_truth_incident_groups": len(gt_multi_groups),
        "confusion_matrix": {
            "true_positives": tp,
            "false_positives": fp,
            "true_negatives": tn,
            "false_negatives": fn,
        },
        "metrics": {
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1_score": round(f1, 4),
            "accuracy": round(accuracy, 4),
            "cluster_purity": round(cluster_purity, 4),
        },
        "avg_scores": {
            "same_incident_mean": round(float(np.mean(same_incident_scores)), 3) if same_incident_scores else 0.0,
            "different_incident_mean": round(float(np.mean(diff_incident_scores)), 3) if diff_incident_scores else 0.0,
        },
        "similarity_histogram": {
            "labels": ["0.0-0.1", "0.1-0.2", "0.2-0.3", "0.3-0.4", "0.4-0.5", "0.5-0.6", "0.6-0.7", "0.7-0.8", "0.8-0.9", "0.9-1.0"],
            "same_incident": hist_same,
            "different_incident": hist_diff,
        },
        "model_meta": model_meta,
        "correct_duplicate_examples": correct_examples,
        "false_positive_examples": fp_examples,
        "false_negative_examples": fn_examples,
    }
