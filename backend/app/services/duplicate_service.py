"""
Duplicate Complaint Detection Service for GramSeva.

Identifies potential duplicate active civic grievances using three independent signals:
1. Category matching (exact or closely related categories)
2. Textual description similarity (TF-IDF with cosine similarity + normalized bilingual/civic tokens)
3. Geographical proximity (Haversine distance in metres, with safe structured-location fallback)

Zero paid external APIs are used, and citizen PII (names, phone numbers) is never returned.
"""
from __future__ import annotations

import logging
import math
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from backend.app.database import get_db, get_demo_store

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DuplicateDetectionConfig:
    """Configurable thresholds for duplicate complaint detection."""
    max_distance_metres: float = 100.0
    min_text_similarity: float = 0.75
    min_text_similarity_without_gps: float = 0.80
    min_description_chars: int = 10
    min_meaningful_tokens: int = 2
    max_matches: int = 5
    excluded_statuses: frozenset[str] = frozenset({"resolved", "rejected", "closed"})


DEFAULT_CONFIG = DuplicateDetectionConfig()

# Closely related categories (normalized lowercase pairs)
RELATED_CATEGORY_PAIRS: Dict[frozenset[str], float] = {
    frozenset({"garbage collection", "drainage and sanitation"}): 0.85,
    frozenset({"water supply", "drainage and sanitation"}): 0.75,
}

# English stopwords & generic civic filler words (intentionally keep negations like "no", "not")
STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "have", "has", "had", "do", "does", "did", "will", "would", "can", "could",
    "this", "that", "these", "those", "there", "here", "it", "its", "they", "them",
    "i", "we", "our", "us", "you", "your", "my",
    "in", "on", "at", "by", "for", "from", "of", "to", "with", "into", "onto",
    "and", "or", "but", "so", "as", "if", "than", "then",
    "near", "beside", "opposite", "front", "behind", "around", "outside", "inside",
    "next", "close", "very", "much", "many", "some", "any", "all", "over", "since",
    "last", "past", "day", "days", "week", "weeks", "month", "months", "today", "yesterday",
    "morning", "evening", "night", "problem", "problems", "issue", "issues",
    "complaint", "please", "kindly", "help", "urgent", "urgently", "immediately",
    "causing", "making", "people", "villagers", "citizens", "residents", "families",
    "area", "place", "location", "spot", "side", "having", "facing", "getting",
    "large", "huge", "big", "small", "heavy", "severe", "serious", "bad",
    "worse", "worst", "major", "minor", "entire", "whole", "several",
}

# Domain synonym canonicalization so semantically equivalent civic terms align in TF-IDF
CIVIC_SYNONYMS: Dict[str, str] = {
    # Streetlights / Electricity
    "streetlight": "streetlight",
    "streetlights": "streetlight",
    "lamp": "streetlight",
    "lamps": "streetlight",
    "lamppost": "streetlight",
    "bulb": "streetlight",
    "bulbs": "streetlight",
    "light": "streetlight",
    "lights": "streetlight",
    "lighting": "streetlight",
    "pole": "pole",
    "poles": "pole",
    "wire": "wire",
    "wires": "wire",
    "cable": "wire",
    "cables": "wire",
    "transformer": "transformer",
    # Dysfunctional / Broken states
    "dysfunctional": "broken",
    "nonfunctional": "broken",
    "broken": "broken",
    "damaged": "broken",
    "damage": "broken",
    "faulty": "broken",
    "defective": "broken",
    "unlit": "broken",
    "dead": "broken",
    "burnt": "broken",
    "outage": "broken",
    "failed": "broken",
    "collapsed": "broken",
    "dark": "dark",
    "darkness": "dark",
    # Garbage / Waste
    "garbage": "garbage",
    "waste": "garbage",
    "trash": "garbage",
    "rubbish": "garbage",
    "litter": "garbage",
    "refuse": "garbage",
    "filth": "garbage",
    "debris": "garbage",
    "dustbin": "garbage",
    "bin": "garbage",
    "plastic": "plastic",
    "accumulation": "pile",
    "accumulated": "pile",
    "pile": "pile",
    "piled": "pile",
    "piling": "pile",
    "heap": "pile",
    "heaped": "pile",
    "dump": "pile",
    "dumped": "pile",
    "dumping": "pile",
    "uncollected": "uncollected",
    "uncleared": "uncollected",
    "cleared": "clean",
    "clear": "clean",
    "clean": "clean",
    "cleaned": "clean",
    "cleaning": "clean",
    "collect": "clean",
    "collected": "clean",
    "collection": "clean",
    "odor": "smell",
    "odour": "smell",
    "stink": "smell",
    "stinking": "smell",
    "foul": "smell",
    "smell": "smell",
    # Roads & Potholes
    "pothole": "pothole",
    "potholes": "pothole",
    "pit": "pothole",
    "pits": "pothole",
    "crater": "pothole",
    "craters": "pothole",
    "hole": "pothole",
    "holes": "pothole",
    "road": "road",
    "roads": "road",
    "street": "road",
    "streets": "road",
    "lane": "road",
    "highway": "road",
    "footpath": "road",
    "asphalt": "road",
    # Water Supply
    "water": "water",
    "drinking": "drinking",
    "potable": "drinking",
    "pipe": "pipeline",
    "pipes": "pipeline",
    "pipeline": "pipeline",
    "pipelines": "pipeline",
    "tap": "tap",
    "taps": "tap",
    "borewell": "borewell",
    "handpump": "handpump",
    "tank": "tank",
    "leak": "leak",
    "leaks": "leak",
    "leaking": "leak",
    "leakage": "leak",
    "burst": "leak",
    "bursting": "leak",
    "rupture": "leak",
    "ruptured": "leak",
    "flowing": "leak",
    "flooding": "flood",
    "flooded": "flood",
    "shortage": "shortage",
    "scarcity": "shortage",
    "supply": "supply",
    # Drainage & Sanitation
    "drain": "drainage",
    "drains": "drainage",
    "drainage": "drainage",
    "sewer": "drainage",
    "sewerage": "drainage",
    "sewage": "drainage",
    "gutter": "drainage",
    "culvert": "drainage",
    "manhole": "manhole",
    "block": "blocked",
    "clog": "blocked",
    "clogged": "blocked",
    "blocked": "blocked",
    "blockage": "blocked",
    "choked": "blocked",
    "stagnant": "blocked",
    "overflow": "overflow",
    "overflowing": "overflow",
    "overflowed": "overflow",
    # Common landmarks
    "govt": "government",
    "government": "government",
    "school": "school",
    "schools": "school",
    "college": "college",
    "hospital": "hospital",
    "clinic": "hospital",
    "phc": "hospital",
    "temple": "temple",
    "mosque": "mosque",
    "church": "church",
    "market": "market",
    "shandy": "market",
    "bazaar": "market",
    "bus": "bus",
    "stand": "stop",
    "stop": "stop",
    "junction": "junction",
    "cross": "junction",
    "circle": "junction",
    "gate": "gate",
    "entrance": "gate",
    "main": "main",
    "primary": "primary",
    "community": "community",
    "center": "center",
    "centre": "center",
    "panchayat": "panchayat",
    "angawadi": "anganwadi",
    "anganwadi": "anganwadi",
}

PHRASE_REPLACEMENTS: List[Tuple[str, str]] = [
    ("not working", "broken"),
    ("not glowing", "broken"),
    ("not burning", "broken"),
    ("stopped working", "broken"),
    ("out of order", "broken"),
    ("not been cleared", "uncollected"),
    ("not cleared", "uncollected"),
    ("not collected", "uncollected"),
    ("no water", "water shortage"),
    ("street light", "streetlight"),
    ("street lights", "streetlight"),
]

# Lightweight local Kannada civic dictionary (no external AI API)
KANNADA_CIVIC_CANONICAL: Dict[str, str] = {
    "ಬೀದಿ ದೀಪ": "streetlight",
    "ಬೀದಿದೀಪ": "streetlight",
    "ದೀಪ": "streetlight",
    "ವಿದ್ಯುತ್": "electricity",
    "ತಂತಿ": "wire",
    "ಕಂಬ": "pole",
    "ಕಸ": "garbage",
    "ತ್ಯಾಜ್ಯ": "garbage",
    "ಕೊಳಕು": "garbage",
    "ರಾಶಿ": "pile",
    "ತುಂಬಿದೆ": "overflow",
    "ಗುಂಡಿ": "pothole",
    "ರಸ್ತೆ": "road",
    "ಹಾಳಾಗಿದೆ": "broken",
    "ಮುರಿದಿದೆ": "broken",
    "ಒಡೆದಿದೆ": "leak",
    "ಒಡೆದು": "leak",
    "ಸೋರಿಕೆ": "leak",
    "ನೀರು": "water",
    "ಕುಡಿಯುವ": "drinking",
    "ಪೈಪ್": "pipeline",
    "ಬೋರ್‌ವೆಲ್": "borewell",
    "ಬೋರ್ವೆಲ್": "borewell",
    "ಚರಂಡಿ": "drainage",
    "ಕೊಳಚೆ": "drainage",
    "ಕಟ್ಟಿಕೊಂಡಿದೆ": "blocked",
    "ಶಾಲೆ": "school",
    "ಆಸ್ಪತ್ರೆ": "hospital",
    "ದೇವಸ್ಥಾನ": "temple",
    "ಮಾರುಕಟ್ಟೆ": "market",
    "ಬಸ್": "bus",
    "ನಿಲ್ದಾಣ": "stop",
    "ವಾರ್ಡ್": "ward",
    "ಗ್ರಾಮ": "village",
    "ಸ್ವಚ್ಛ": "clean",
    "ಉರಿಯುತ್ತಿಲ್ಲ": "broken",
    "ಕೆಟ್ಟಿದೆ": "broken",
    "ಬರುತ್ತಿಲ್ಲ": "shortage",
}


def haversine_distance_metres(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """
    Calculates great-circle geographical distance between two coordinates in metres
    using the Haversine formula.
    """
    earth_radius_m = 6371000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * (math.sin(d_lambda / 2.0) ** 2)
    )
    a = min(1.0, max(0.0, a))
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return round(earth_radius_m * c, 2)


def _strip_bilingual_tags(text: str) -> str:
    """Removes internal [Original (KN)] marker headers while keeping both text segments searchable."""
    if not text:
        return ""
    return re.sub(r"\[Original \((?:EN|KN)\)\]:", " ", text, flags=re.IGNORECASE).strip()


def _simple_stem(token: str) -> str:
    """Lightweight suffix stemmer for English tokens."""
    if len(token) <= 4 or any("\u0C80" <= ch <= "\u0CFF" for ch in token):
        return token
    for suffix in ("ings", "ing", "ies", "ied", "ness", "ment", "tion", "ed", "es", "s"):
        if token.endswith(suffix) and len(token) - len(suffix) >= 4:
            if suffix == "ies":
                return token[:-3] + "y"
            if suffix == "ied":
                return token[:-3] + "y"
            return token[: -len(suffix)]
    return token


def normalize_description(text: str) -> List[str]:
    """
    Normalizes a complaint description into canonical tokens for TF-IDF comparison.
    Handles English, Kannada civic keywords, phrase canonicalization, and stopword removal.
    """
    if not text:
        return []

    cleaned = _strip_bilingual_tags(text).lower()

    # Map multi-word Kannada phrases and keywords into canonical English tokens alongside Kannada tokens
    extra_canonical_tokens: List[str] = []
    for kn_phrase, en_canon in KANNADA_CIVIC_CANONICAL.items():
        if kn_phrase in cleaned:
            extra_canonical_tokens.append(en_canon)

    for phrase, replacement in PHRASE_REPLACEMENTS:
        cleaned = cleaned.replace(phrase, f" {replacement} ")

    raw_tokens = re.findall(r"[a-z0-9\u0C80-\u0CFF]+", cleaned)
    normalized: List[str] = []

    for tok in raw_tokens:
        if tok in STOPWORDS or (tok.isdigit() and len(tok) <= 2):
            continue
        mapped = CIVIC_SYNONYMS.get(tok)
        if not mapped:
            stemmed = _simple_stem(tok)
            mapped = CIVIC_SYNONYMS.get(stemmed, stemmed)
        if mapped and mapped not in STOPWORDS:
            normalized.append(mapped)

    # Include Kannada canonical keywords without overwhelming existing English tokens
    for canon in extra_canonical_tokens:
        if canon not in normalized:
            normalized.append(canon)

    return normalized


def compute_text_similarity(text_a: str, text_b: str, corpus_texts: Optional[List[str]] = None) -> float:
    """
    Calculates similarity in [0.0, 1.0] between two complaint descriptions using
    smoothed TF-IDF cosine similarity blended with TF-IDF weighted term containment
    (so short concise reports match detailed narratives of the same incident).
    """
    tokens_a = normalize_description(text_a)
    tokens_b = normalize_description(text_b)

    if not tokens_a or not tokens_b:
        return 0.0

    # Build normalized corpus for smooth IDF weights
    docs_tokens: List[List[str]] = [tokens_a, tokens_b]
    if corpus_texts:
        for t in corpus_texts:
            nt = normalize_description(t)
            if nt:
                docs_tokens.append(nt)

    num_docs = len(docs_tokens)
    df: Dict[str, int] = {}
    for doc in docs_tokens:
        for term in set(doc):
            df[term] = df.get(term, 0) + 1

    # Sklearn-style smooth IDF: ln((1 + N) / (1 + df)) + 1.0 (always >= 1.0)
    idf: Dict[str, float] = {
        term: math.log((1.0 + num_docs) / (1.0 + freq)) + 1.0
        for term, freq in df.items()
    }

    def build_tfidf_vector(tokens: List[str]) -> Dict[str, float]:
        tf: Dict[str, int] = {}
        for tok in tokens:
            tf[tok] = tf.get(tok, 0) + 1
        # Add unique bigrams with light weight (0.35) so word-order similarity helps without punishing phrasing tweaks
        for idx in range(len(tokens) - 1):
            bg = f"{tokens[idx]}_{tokens[idx + 1]}"
            if tokens[idx] != tokens[idx + 1]:
                tf[bg] = tf.get(bg, 0) + 1
        vec: Dict[str, float] = {}
        for term, count in tf.items():
            is_bigram = "_" in term
            weight = 0.20 if is_bigram else 1.0
            term_idf = idf.get(term, math.log(1.0 + num_docs) + 1.0)
            # Sublinear TF prevents synonym repetition (e.g. "garbage and waste") from skewing short sentences
            sublinear_tf = 1.0 + math.log(count)
            vec[term] = sublinear_tf * term_idf * weight
        return vec

    vec_a = build_tfidf_vector(tokens_a)
    vec_b = build_tfidf_vector(tokens_b)

    norm_a = math.sqrt(sum(v * v for v in vec_a.values()))
    norm_b = math.sqrt(sum(v * v for v in vec_b.values()))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0

    shared_terms = set(vec_a.keys()) & set(vec_b.keys())
    dot = sum(vec_a[t] * vec_b[t] for t in shared_terms)
    cosine = dot / (norm_a * norm_b)

    # Asymmetric TF-IDF containment on unigrams handles brief vs verbose descriptions of the exact same issue
    if len(set(tokens_a)) >= 2 and len(set(tokens_b)) >= 2:
        shared_uni = set(tokens_a) & set(tokens_b)
        shared_idf = sum(idf.get(t, 1.0) for t in shared_uni)
        min_uni_idf = min(
            sum(idf.get(t, 1.0) for t in set(tokens_a)),
            sum(idf.get(t, 1.0) for t in set(tokens_b)),
        )
        containment = (shared_idf / min_uni_idf) if min_uni_idf > 0.0 else 0.0
    else:
        containment = cosine

    blended = 0.65 * cosine + 0.35 * containment
    return round(min(1.0, max(0.0, blended)), 4)


def check_category_match(
    incoming_category: str,
    existing_category: str,
    existing_ai_category: Optional[str] = None,
) -> Tuple[bool, float, str]:
    """
    Compares complaint categories.
    Returns (is_match, category_score, match_type: 'exact' | 'related' | 'unrelated').
    """
    inc = (incoming_category or "").strip().lower()
    ext = (existing_category or "").strip().lower()
    ext_ai = (existing_ai_category or "").strip().lower()

    if not inc or not ext:
        return False, 0.0, "unrelated"

    if inc == ext:
        return True, 1.0, "exact"

    pair = frozenset({inc, ext})
    if pair in RELATED_CATEGORY_PAIRS:
        return True, RELATED_CATEGORY_PAIRS[pair], "related"

    # If one side selected 'Other public issues', check whether AI classified the existing one cleanly
    if "other" in (inc, ext) or inc == "other public issues" or ext == "other public issues":
        if ext_ai and ext_ai == inc and ext_ai != "other public issues":
            return True, 0.85, "related"

    return False, 0.0, "unrelated"


def _has_valid_coords(lat: Optional[float], lng: Optional[float]) -> bool:
    if lat is None or lng is None:
        return False
    try:
        f_lat = float(lat)
        f_lng = float(lng)
    except (TypeError, ValueError):
        return False
    if f_lat == 0.0 and f_lng == 0.0:
        return False
    return -90.0 <= f_lat <= 90.0 and -180.0 <= f_lng <= 180.0


def _decode_clean_address(raw_addr: Optional[str]) -> str:
    """Strips internal [District|Taluk|Pincode|Landmark] prefix if present for clean display."""
    if not raw_addr:
        return ""
    match = re.match(r"^\[(.*?)\|(.*?)\|(.*?)\|(.*?)\]\s*(.*)$", raw_addr)
    if match:
        _, _, _, _, remaining = match.groups()
        return remaining.strip() or raw_addr
    return raw_addr.strip()


def _extract_display_description(raw_desc: Optional[str], orig_desc: Optional[str] = None) -> Tuple[str, Optional[str], Optional[str]]:
    """Extracts clean description and optional preserved original Kannada text."""
    text = str(raw_desc or "").strip()
    orig_match = re.search(r"\n\n\[Original \((EN|KN)\)\]:\s*(.+)$", text, re.DOTALL)
    if orig_match:
        lang_code, orig_part = orig_match.groups()
        clean_en = text[: orig_match.start()].strip()
        return clean_en, orig_part.strip(), lang_code.lower()
    return text, orig_desc, ("kn" if any("\u0C80" <= ch <= "\u0CFF" for ch in text) else None)


def _check_structured_location_fallback(
    village_a: Optional[str],
    ward_a: Optional[str],
    address_a: Optional[str],
    pincode_a: Optional[str],
    record: Dict[str, Any],
) -> Tuple[bool, str]:
    """
    Fallback spatial check when GPS coordinates are unavailable on either complaint.
    Requires village match AND (ward match OR pincode match OR significant address overlap).
    """
    va = re.sub(r"[^a-z0-9\u0C80-\u0CFF\s]", "", (village_a or "").lower()).strip()
    vb = re.sub(r"[^a-z0-9\u0C80-\u0CFF\s]", "", str(record.get("village_name") or "").lower()).strip()

    wa = re.sub(r"[^a-z0-9]", "", (ward_a or "").lower())
    wb = re.sub(r"[^a-z0-9]", "", str(record.get("ward_number") or "").lower())

    pa = (pincode_a or "").strip()
    pb = str(record.get("pincode") or "").strip()

    clean_addr_b = _decode_clean_address(record.get("address"))
    addr_tokens_a = set(re.findall(r"[a-z0-9\u0C80-\u0CFF]{3,}", (address_a or "").lower())) - STOPWORDS
    addr_tokens_b = set(re.findall(r"[a-z0-9\u0C80-\u0CFF]{3,}", clean_addr_b.lower())) - STOPWORDS
    addr_overlap = 0.0
    if addr_tokens_a and addr_tokens_b:
        addr_overlap = len(addr_tokens_a & addr_tokens_b) / max(min(len(addr_tokens_a), len(addr_tokens_b)), 1)

    if pa and pb and pa != pb:
        return False, "pincode_mismatch"

    village_match = bool(va and vb and (va == vb or va in vb or vb in va))
    ward_match = bool(wa and wb and wa == wb)

    if village_match and (ward_match or addr_overlap >= 0.5):
        return True, "matched_village_and_ward_or_address"
    if addr_overlap >= 0.75 and (not pa or not pb or pa == pb):
        return True, "matched_address"

    return False, "location_unverified"


class DuplicateDetectionService:
    """Reusable duplicate complaint detector shared across Web Portal, WhatsApp Bot, and API."""

    def __init__(self, config: DuplicateDetectionConfig = DEFAULT_CONFIG):
        self.config = config

    def _fetch_active_complaints(self) -> Tuple[List[Dict[str, Any]], bool]:
        """
        Fetches active/unresolved complaints from Supabase (excluding citizen PII columns),
        falling back safely to the in-memory repository if Supabase is unavailable or offline.
        Returns (records, db_failed).
        """
        safe_columns = (
            "id, tracking_id, category, ai_category, description, "
            "village_name, ward_number, address, latitude, longitude, "
            "status, priority, created_at"
        )
        records: Optional[List[Dict[str, Any]]] = None
        db_failed = False

        sb = get_db()
        if sb:
            try:
                res = sb.table("complaints").select(safe_columns).order("created_at", desc=True).limit(500).execute()
                if res.data is not None:
                    records = res.data
            except Exception as exc:
                logger.warning(f"Duplicate check DB query failed ({exc}); falling back safely.")
                db_failed = True

        if records is None:
            store = get_demo_store()
            records = list(store.get("complaints", []))

        active_records = [
            rec
            for rec in records
            if str(rec.get("status") or "").strip().lower() not in self.config.excluded_statuses
        ]
        return active_records, db_failed

    def check_duplicate(
        self,
        category: str,
        description: str,
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
        original_description: Optional[str] = None,
        village_name: Optional[str] = None,
        ward_number: Optional[str] = None,
        address: Optional[str] = None,
        pincode: Optional[str] = None,
        exclude_tracking_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Evaluates whether an incoming complaint likely duplicates an existing active complaint.
        Enforces multi-signal matching (Category + Location Proximity + Text Similarity).
        """
        combined_query_text = (description or "").strip()
        if original_description and original_description.strip() and original_description.strip() != combined_query_text:
            combined_query_text = f"{combined_query_text} {original_description.strip()}"

        query_tokens = normalize_description(combined_query_text)
        if len((description or "").strip()) < self.config.min_description_chars or len(query_tokens) < self.config.min_meaningful_tokens:
            return {
                "duplicate_found": False,
                "matching_complaints": [],
                "similarity_score": 0.0,
                "distance_in_metres": None,
                "recommendation": "insufficient_description",
                "message": "Description is too short to evaluate duplicates reliably.",
                "thresholds_used": {
                    "max_distance_metres": self.config.max_distance_metres,
                    "min_text_similarity": self.config.min_text_similarity,
                },
            }

        try:
            active_complaints, db_failed = self._fetch_active_complaints()
        except Exception as exc:
            logger.error(f"Unexpected error fetching complaints for duplicate check: {exc}")
            return {
                "duplicate_found": False,
                "matching_complaints": [],
                "similarity_score": 0.0,
                "distance_in_metres": None,
                "recommendation": "service_fallback",
                "message": "Duplicate check temporarily unavailable; proceeding safely.",
                "thresholds_used": {
                    "max_distance_metres": self.config.max_distance_metres,
                    "min_text_similarity": self.config.min_text_similarity,
                },
            }

        corpus_texts = [str(rec.get("description") or "") for rec in active_complaints]
        incoming_has_gps = _has_valid_coords(latitude, longitude)

        matches: List[Dict[str, Any]] = []

        for rec in active_complaints:
            rec_tid = str(rec.get("tracking_id") or "")
            if exclude_tracking_id and rec_tid.upper() == exclude_tracking_id.upper():
                continue

            # Signal 1: Category matching (Never flag unrelated categories)
            cat_matched, cat_score, cat_match_type = check_category_match(
                incoming_category=category,
                existing_category=str(rec.get("category") or ""),
                existing_ai_category=rec.get("ai_category"),
            )
            if not cat_matched:
                continue

            # Signal 2: Location proximity (Haversine or structured address fallback)
            rec_lat = rec.get("latitude")
            rec_lng = rec.get("longitude")
            existing_has_gps = _has_valid_coords(rec_lat, rec_lng)

            distance_m: Optional[float] = None
            loc_score = 0.0

            if incoming_has_gps and existing_has_gps:
                distance_m = haversine_distance_metres(
                    float(latitude), float(longitude), float(rec_lat), float(rec_lng)
                )
                if distance_m > self.config.max_distance_metres:
                    continue
                loc_score = max(0.0, 1.0 - (distance_m / max(self.config.max_distance_metres * 2.0, 1.0)))
                required_similarity = self.config.min_text_similarity
            else:
                loc_ok, _ = _check_structured_location_fallback(
                    village_a=village_name,
                    ward_a=ward_number,
                    address_a=address,
                    pincode_a=pincode,
                    record=rec,
                )
                if not loc_ok:
                    continue
                loc_score = 0.75
                required_similarity = self.config.min_text_similarity_without_gps

            # Signal 3: Textual similarity (TF-IDF Cosine + Weighted Containment)
            # Compare against clean primary description AND preserved original language separately to prevent bilingual dilution
            raw_rec_desc = str(rec.get("description") or "")
            rec_orig_desc = rec.get("original_description")
            clean_desc, extracted_orig, extracted_lang = _extract_display_description(raw_rec_desc, rec_orig_desc)

            primary_query = (description or "").strip()
            candidate_sims: List[float] = []
            for q_text in {t for t in (primary_query, original_description) if t and t.strip()}:
                for r_text in {t for t in (clean_desc, extracted_orig) if t and t.strip()}:
                    candidate_sims.append(compute_text_similarity(q_text, r_text, corpus_texts=corpus_texts))
            text_sim = max(candidate_sims) if candidate_sims else 0.0
            if text_sim < required_similarity:
                continue

            combined_score = round(0.45 * text_sim + 0.35 * loc_score + 0.20 * cat_score, 4)

            clean_addr = _decode_clean_address(rec.get("address"))
            loc_parts = [
                part
                for part in [clean_addr, rec.get("ward_number"), rec.get("village_name")]
                if part and str(part).strip()
            ]
            reported_location = ", ".join(dict.fromkeys(str(p).strip() for p in loc_parts))

            # Strictly exclude PII (citizen_name, citizen_phone)
            matches.append({
                "complaint_id": str(rec.get("id") or ""),
                "tracking_id": rec_tid,
                "category": str(rec.get("category") or ""),
                "description": clean_desc,
                "original_description": extracted_orig,
                "original_language": extracted_lang,
                "reported_location": reported_location,
                "village_name": str(rec.get("village_name") or ""),
                "ward_number": str(rec.get("ward_number") or ""),
                "address": clean_addr,
                "latitude": float(rec_lat) if existing_has_gps else None,
                "longitude": float(rec_lng) if existing_has_gps else None,
                "status": str(rec.get("status") or "Submitted"),
                "priority": str(rec.get("priority") or "Medium"),
                "created_at": str(rec.get("created_at") or ""),
                "similarity_score": round(text_sim, 4),
                "distance_in_metres": distance_m,
                "category_match_type": cat_match_type,
                "combined_score": combined_score,
            })

        matches.sort(
            key=lambda m: (
                m["combined_score"],
                m["similarity_score"],
                -(m["distance_in_metres"] if m["distance_in_metres"] is not None else 9999.0),
            ),
            reverse=True,
        )
        top_matches = matches[: self.config.max_matches]

        if top_matches:
            best = top_matches[0]
            return {
                "duplicate_found": True,
                "matching_complaints": top_matches,
                "similarity_score": best["similarity_score"],
                "distance_in_metres": best["distance_in_metres"],
                "recommendation": "possible_duplicate",
                "message": (
                    f"Possible duplicate found: {best['tracking_id']} "
                    f"({int(round(best['similarity_score'] * 100))}% match)"
                ),
                "thresholds_used": {
                    "max_distance_metres": self.config.max_distance_metres,
                    "min_text_similarity": self.config.min_text_similarity,
                    "fallback_used": db_failed,
                },
            }

        return {
            "duplicate_found": False,
            "matching_complaints": [],
            "similarity_score": 0.0,
            "distance_in_metres": None,
            "recommendation": "no_duplicate" if not db_failed else "no_duplicate_fallback",
            "message": "No active duplicate complaints found nearby.",
            "thresholds_used": {
                "max_distance_metres": self.config.max_distance_metres,
                "min_text_similarity": self.config.min_text_similarity,
                "fallback_used": db_failed,
            },
        }


duplicate_service = DuplicateDetectionService()
