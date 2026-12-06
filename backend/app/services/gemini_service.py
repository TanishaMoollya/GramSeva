"""
Google Gemini AI Classification Service for GramSeva.
Analyzes grievance descriptions, classifies category, determines priority,
recommends department, and generates a concise summary.
"""
import json
import logging
from typing import Dict, Any
from backend.app.config import settings

logger = logging.getLogger(__name__)

ALLOWED_CATEGORIES = [
    "Streetlight issues",
    "Garbage collection",
    "Potholes and road damage",
    "Water supply",
    "Drainage and sanitation",
    "Other public issues"
]

ALLOWED_DEPARTMENTS = [
    "Sanitation",
    "Public Works",
    "Water Supply",
    "Electricity",
    "General Administration"
]

ALLOWED_PRIORITIES = ["Low", "Medium", "High", "Critical"]


def _detect_language(text: str) -> str:
    return "kn" if any("\u0C80" <= ch <= "\u0CFF" for ch in text) else "en"


def _keyword_heuristic_classifier(description: str, fallback_category: str = "Other public issues") -> Dict[str, Any]:
    """
    Intelligent rule-based fallback when Gemini API key is not configured or network is unreachable.
    Supports both English and Kannada grievance keywords.
    """
    text = description.lower()
    
    # Priority indicators (English + Kannada)
    priority = "Medium"
    if any(k in text for k in [
        "accident", "burst", "electric shock", "danger", "urgent", "immediate", "flood", "emergency", "dead animal",
        "ತುರ್ತು", "ಅಪಾಯ", "ಅಪಘಾತ", "ಶಾಕ್", "ಪ್ರವಾಹ", "ಒಡೆದಿದೆ", "ತಕ್ಷಣ"
    ]):
        priority = "Critical"
    elif any(k in text for k in [
        "hospital", "school", "children", "unsafe", "dark", "3 days", "week", "overflow", "crater", "severe",
        "ಶಾಲೆ", "ಆಸ್ಪತ್ರೆ", "ಮಕ್ಕಳು", "ಕತ್ತಲೆ", "ಹರಿಯುತ್ತಿದೆ", "ತುಂಬಾ", "ದಿನಗಳಿಂದ"
    ]):
        priority = "High"
    elif any(k in text for k in ["minor", "request", "suggestion", "slow", "ಸಣ್ಣ", "ಮನವಿ"]):
        priority = "Low"

    # Category and Department matching (English + Kannada + common transliterations)
    if any(k in text for k in [
        "light", "streetlight", "bulb", "pole", "wire", "spark", "darkness", "transformer", "electricity", "current",
        "ಬೀದಿ ದೀಪ", "ದೀಪ", "ಬಲ್ಬ್", "ಕಂಬ", "ವಿದ್ಯುತ್", "ಕರೆಂಟ್", "ತಂತಿ", "beedi deepa", "deepa"
    ]):
        return {
            "category": "Streetlight issues",
            "priority": priority if priority != "Medium" else "High",
            "department": "Electricity",
            "summary": description[:120].strip() + ("..." if len(description) > 120 else ""),
            "confidence": 0.91
        }
    elif any(k in text for k in [
        "water", "pipe", "pipeline", "leak", "borewell", "tanker", "drinking water", "tap", "motor", "pump",
        "ನೀರು", "ಕುಡಿಯುವ ನೀರು", "ಪೈಪ್", "ನಲ್ಲಿ", "ಬೋರ್", "ಟ್ಯಾಂಕ್", "neeru", "pipe"
    ]):
        return {
            "category": "Water supply",
            "priority": priority if priority != "Medium" else "High",
            "department": "Water Supply",
            "summary": description[:120].strip() + ("..." if len(description) > 120 else ""),
            "confidence": 0.94
        }
    elif any(k in text for k in [
        "garbage", "trash", "waste", "dustbin", "litter", "smell", "odor", "dump", "cleaning", "hygiene",
        "ಕಸ", "ತ್ಯಾಜ್ಯ", "ಕಸದ", "ದುರ್ವಾಸನೆ", "ಸ್ವಚ್ಛತೆ", "ಗಲೀಜು", "kasa"
    ]):
        return {
            "category": "Garbage collection",
            "priority": priority,
            "department": "Sanitation",
            "summary": description[:120].strip() + ("..." if len(description) > 120 else ""),
            "confidence": 0.92
        }
    elif any(k in text for k in [
        "pothole", "road", "tar", "asphalt", "crater", "speed breaker", "bridge", "culvert",
        "ರಸ್ತೆ", "ಗುಂಡಿ", "ಹೊಂಡ", "ಡಾಂಬರು", "ಸೇತುವೆ", "raste", "gundi"
    ]):
        return {
            "category": "Potholes and road damage",
            "priority": priority if priority != "Medium" else "High",
            "department": "Public Works",
            "summary": description[:120].strip() + ("..." if len(description) > 120 else ""),
            "confidence": 0.93
        }
    elif any(k in text for k in [
        "drain", "drainage", "gutter", "sewer", "sewage", "clogged", "overflow", "stagnant",
        "ಚರಂಡಿ", "ಮೋರಿ", "ಕೊಳಚೆ", "ಹೂಳು", "charandi", "mori"
    ]):
        return {
            "category": "Drainage and sanitation",
            "priority": priority,
            "department": "Sanitation",
            "summary": description[:120].strip() + ("..." if len(description) > 120 else ""),
            "confidence": 0.90
        }
    
    # Default fallback
    cat = fallback_category if fallback_category in ALLOWED_CATEGORIES else "Other public issues"
    dept_map = {
        "Streetlight issues": "Electricity",
        "Water supply": "Water Supply",
        "Garbage collection": "Sanitation",
        "Potholes and road damage": "Public Works",
        "Drainage and sanitation": "Sanitation",
        "Other public issues": "General Administration"
    }
    return {
        "category": cat,
        "priority": priority,
        "department": dept_map.get(cat, "General Administration"),
        "summary": description[:120].strip() + ("..." if len(description) > 120 else ""),
        "confidence": 0.85
    }


async def classify_complaint_ai(description: str, citizen_category: str = "Other public issues") -> Dict[str, Any]:
    """
    Uses Google Gemini API to analyze grievance text (supports English, Kannada, and Kanglish).
    Validates output and falls back cleanly if key is unconfigured or call fails.
    """
    detected_lang = _detect_language(description)
    if not settings.is_gemini_configured:
        logger.info("Gemini API key not configured; using heuristic AI classifier.")
        res = _keyword_heuristic_classifier(description, citizen_category)
        res["detected_language"] = detected_lang
        res["english_translation"] = description
        return res

    try:
        from google import genai
        client = genai.Client(api_key=settings.GEMINI_API_KEY)
        
        system_instruction = (
            "You are an AI assistant for GramSeva, an Indian rural Gram Panchayat grievance management system (Karnataka). "
            "The citizen's complaint may be in English, Kannada (ಕನ್ನಡ), or Kannada transliterated in English script. "
            "Analyze the complaint and return a JSON object with:\n"
            f"- 'category': MUST be exactly one of: {ALLOWED_CATEGORIES}\n"
            f"- 'priority': MUST be exactly one of: {ALLOWED_PRIORITIES}\n"
            f"- 'department': MUST be exactly one of: {ALLOWED_DEPARTMENTS}\n"
            "- 'detected_language': 'kn' if written in Kannada or Kannada-English mix, else 'en'.\n"
            "- 'english_translation': Accurate English translation of the complaint description (if already English, return cleaned English text).\n"
            "- 'summary': A concise 1-2 sentence professional English summary of the problem.\n"
            "- 'confidence': A float between 0.70 and 0.99 indicating classification certainty.\n"
            "Return valid JSON only, no markdown markers or extra text."
        )

        prompt = f"Grievance Description: \"{description}\"\nCitizen Selected Category: \"{citizen_category}\""
        
        # Resilient candidate model list with auto-failover
        candidate_models = [
            settings.GEMINI_MODEL,
            "gemini-3.5-flash-lite",
            "gemini-3.6-flash",
            "gemini-3.8-flash",
        ]
        unique_models = []
        for m in candidate_models:
            if m and m not in unique_models:
                unique_models.append(m)

        last_error = None
        for model_name in unique_models:
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config={
                        "system_instruction": system_instruction,
                        "response_mime_type": "application/json",
                        "temperature": 0.1
                    }
                )

                raw_text = response.text.strip()
                data = json.loads(raw_text)

                # Validate fields
                category = data.get("category")
                if category not in ALLOWED_CATEGORIES:
                    category = citizen_category if citizen_category in ALLOWED_CATEGORIES else "Other public issues"

                priority = data.get("priority")
                if priority not in ALLOWED_PRIORITIES:
                    priority = "Medium"

                department = data.get("department")
                if department not in ALLOWED_DEPARTMENTS:
                    department = "General Administration"

                summary = data.get("summary") or description[:120]
                confidence = float(data.get("confidence", 0.92))
                out_lang = data.get("detected_language") if data.get("detected_language") in ("kn", "en") else detected_lang
                eng_trans = (data.get("english_translation") or description).strip()

                return {
                    "category": category,
                    "priority": priority,
                    "department": department,
                    "summary": summary,
                    "confidence": min(max(confidence, 0.5), 0.99),
                    "detected_language": out_lang,
                    "english_translation": eng_trans,
                }
            except Exception as model_err:
                last_error = model_err
                logger.info(f"Gemini candidate '{model_name}' busy or unavailable ({model_err}); attempting next candidate...")

        raise last_error or RuntimeError("All candidate Gemini models failed")

    except Exception as e:
        logger.warning(f"Gemini API call failed or timed out: {e}. Falling back to heuristic classifier.")
        res = _keyword_heuristic_classifier(description, citizen_category)
        res["detected_language"] = detected_lang
        res["english_translation"] = description
        return res


async def translate_and_classify_text(raw_text: str) -> Dict[str, Any]:
    """
    Translates Kannada/English complaint text into English (if non-English),
    extracts optional location/name cues if present, and classifies via AI.
    Preserves original text for reference.
    """
    detected_lang = _detect_language(raw_text)
    if not settings.is_gemini_configured:
        cls = _keyword_heuristic_classifier(raw_text)
        cls["detected_language"] = detected_lang
        cls["english_translation"] = raw_text
        return cls

    try:
        from google import genai
        client = genai.Client(api_key=settings.GEMINI_API_KEY)
        instruction = (
            "You are a bilingual (Kannada & English) civic grievance processor for GramSeva.\n"
            "Given the citizen message, return ONLY valid JSON with:\n"
            "- 'detected_language': 'kn' if Kannada/Kanglish, else 'en'\n"
            "- 'english_translation': Natural English translation of the full complaint message\n"
            f"- 'category': One of {ALLOWED_CATEGORIES}\n"
            f"- 'priority': One of {ALLOWED_PRIORITIES}\n"
            f"- 'department': One of {ALLOWED_DEPARTMENTS}\n"
            "- 'summary': 1-2 sentence English summary\n"
            "- 'village_name': Village name if mentioned, else null\n"
            "- 'ward_number': Ward number if mentioned, else null\n"
            "- 'address': Street/landmark if mentioned, else null\n"
            "- 'citizen_name': Citizen name if mentioned, else null\n"
        )
        for model_name in [settings.GEMINI_MODEL, "gemini-3.5-flash-lite", "gemini-3.6-flash"]:
            if not model_name:
                continue
            try:
                resp = client.models.generate_content(
                    model=model_name,
                    contents=raw_text,
                    config={
                        "system_instruction": instruction,
                        "response_mime_type": "application/json",
                        "temperature": 0.1,
                    },
                )
                data = json.loads(resp.text.strip())
                cls = _keyword_heuristic_classifier(data.get("english_translation") or raw_text)
                return {
                    "detected_language": data.get("detected_language") if data.get("detected_language") in ("kn", "en") else detected_lang,
                    "english_translation": (data.get("english_translation") or raw_text).strip(),
                    "category": data.get("category") if data.get("category") in ALLOWED_CATEGORIES else cls["category"],
                    "priority": data.get("priority") if data.get("priority") in ALLOWED_PRIORITIES else cls["priority"],
                    "department": data.get("department") if data.get("department") in ALLOWED_DEPARTMENTS else cls["department"],
                    "summary": data.get("summary") or cls["summary"],
                    "village_name": data.get("village_name"),
                    "ward_number": data.get("ward_number"),
                    "address": data.get("address"),
                    "citizen_name": data.get("citizen_name"),
                }
            except Exception:
                continue
    except Exception as e:
        logger.warning(f"translate_and_classify_text fallback triggered: {e}")

    cls = _keyword_heuristic_classifier(raw_text)
    cls["detected_language"] = detected_lang
    cls["english_translation"] = raw_text
    return cls
