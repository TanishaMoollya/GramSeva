"""
Multilingual Speech-to-Text & Voice Complaint Extraction Service for GramSeva.
Supports Kannada (kn) and English (en) audio transcription, translation,
and structured complaint extraction via Google Gemini Multimodal Audio / Whisper.
"""
import os
import json
import logging
import tempfile
from typing import Dict, Any, Optional

from backend.app.config import settings
from backend.app.services.gemini_service import (
    ALLOWED_CATEGORIES,
    ALLOWED_DEPARTMENTS,
    ALLOWED_PRIORITIES,
    _keyword_heuristic_classifier,
)

logger = logging.getLogger(__name__)


def _normalize_mime_type(mime_type: Optional[str], filename: Optional[str] = None) -> str:
    raw = (mime_type or "").split(";")[0].strip().lower()
    if raw in ("audio/webm", "audio/ogg", "audio/wav", "audio/x-wav", "audio/mp3", "audio/mpeg", "audio/mp4", "audio/m4a", "audio/aac", "audio/flac"):
        return "audio/wav" if raw == "audio/x-wav" else ("audio/mpeg" if raw == "audio/mp3" else raw)
    if filename:
        ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        ext_map = {
            "webm": "audio/webm",
            "ogg": "audio/ogg",
            "opus": "audio/ogg",
            "wav": "audio/wav",
            "mp3": "audio/mpeg",
            "m4a": "audio/mp4",
            "mp4": "audio/mp4",
            "aac": "audio/aac",
            "flac": "audio/flac",
        }
        if ext in ext_map:
            return ext_map[ext]
    return "audio/webm"


def _detect_script_language(text: str) -> str:
    if any("\u0C80" <= ch <= "\u0CFF" for ch in text):
        return "kn"
    return "en"


async def _try_whisper_transcription(audio_bytes: bytes, mime_type: str, language_hint: str) -> Optional[Dict[str, Any]]:
    """
    Optional Whisper speech recognition hook:
    1. Uses local faster-whisper if installed in the environment.
    2. Or uses OpenAI Whisper API if OPENAI_API_KEY is configured.
    Returns None if neither is available so Gemini Multimodal STT handles transcription.
    """
    # 1. Local faster-whisper (if installed)
    try:
        from faster_whisper import WhisperModel  # type: ignore
        suffix = ".ogg" if "ogg" in mime_type else (".wav" if "wav" in mime_type else ".webm")
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            tmp.write(audio_bytes)
            tmp_path = tmp.name
        try:
            model = WhisperModel("small", device="cpu", compute_type="int8")
            lang_arg = language_hint if language_hint in ("kn", "en") else None
            segments, info = model.transcribe(tmp_path, language=lang_arg)
            transcript = " ".join(seg.text.strip() for seg in segments).strip()
            detected_lang = getattr(info, "language", None) or _detect_script_language(transcript)
            return {
                "transcript": transcript,
                "detected_language": "kn" if detected_lang.startswith("kn") else "en",
                "provider": "faster-whisper",
            }
        finally:
            try:
                os.remove(tmp_path)
            except OSError:
                pass
    except ImportError:
        pass
    except Exception as fw_err:
        logger.warning(f"faster-whisper transcription failed, falling back: {fw_err}")

    # 2. OpenAI Whisper API (if OPENAI_API_KEY is configured)
    openai_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if openai_key:
        try:
            import httpx
            ext = "ogg" if "ogg" in mime_type else ("wav" if "wav" in mime_type else ("mp3" if "mpeg" in mime_type else "webm"))
            files = {"file": (f"voice.{ext}", audio_bytes, mime_type)}
            data: Dict[str, Any] = {"model": "whisper-1"}
            if language_hint in ("kn", "en"):
                data["language"] = language_hint
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    "https://api.openai.com/v1/audio/transcriptions",
                    headers={"Authorization": f"Bearer {openai_key}"},
                    data=data,
                    files=files,
                )
                if resp.status_code == 200:
                    transcript = resp.json().get("text", "").strip()
                    return {
                        "transcript": transcript,
                        "detected_language": _detect_script_language(transcript),
                        "provider": "openai-whisper",
                    }
        except Exception as oai_err:
            logger.warning(f"OpenAI Whisper API failed, falling back to Gemini audio STT: {oai_err}")

    return None


async def transcribe_and_process_audio(
    audio_bytes: bytes,
    mime_type: Optional[str] = "audio/webm",
    filename: Optional[str] = None,
    language_hint: str = "auto",
    extract_complaint: bool = False,
) -> Dict[str, Any]:
    """
    Converts Kannada or English audio into text, translates Kannada to English
    while preserving the original transcript, and optionally extracts structured
    civic complaint fields (category, priority, department, location, citizen_name).
    """
    if not audio_bytes or len(audio_bytes) < 100:
        return {
            "success": False,
            "original_transcript": "",
            "english_translation": "",
            "detected_language": "en" if language_hint != "kn" else "kn",
            "provider": "none",
            "message": "Audio recording is empty or too short. Please speak clearly and try again.",
        }

    norm_mime = _normalize_mime_type(mime_type, filename)
    hint_label = (
        "Kannada (ಕನ್ನಡ)"
        if language_hint == "kn"
        else ("English" if language_hint == "en" else "Kannada or English (auto-detect)")
    )

    # Optional Whisper pass first if installed/configured
    whisper_res = await _try_whisper_transcription(audio_bytes, norm_mime, language_hint)
    if whisper_res and whisper_res.get("transcript"):
        orig_text = whisper_res["transcript"]
        det_lang = whisper_res["detected_language"]
        # Enrich with translation + complaint extraction via existing text classifier/translator
        from backend.app.services.gemini_service import translate_and_classify_text
        enriched = await translate_and_classify_text(orig_text)
        return {
            "success": True,
            "original_transcript": orig_text,
            "english_translation": enriched.get("english_translation") or orig_text,
            "detected_language": enriched.get("detected_language") or det_lang,
            "provider": whisper_res["provider"],
            "extracted_category": enriched.get("category"),
            "extracted_priority": enriched.get("priority"),
            "extracted_department": enriched.get("department"),
            "extracted_summary": enriched.get("summary"),
            "village_name": enriched.get("village_name"),
            "ward_number": enriched.get("ward_number"),
            "address": enriched.get("address"),
            "citizen_name": enriched.get("citizen_name"),
        }

    # Primary: Google Gemini Multimodal Audio Speech-to-Text + Translation
    if settings.is_gemini_configured:
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=settings.GEMINI_API_KEY)

            extraction_fields = ""
            if extract_complaint:
                extraction_fields = (
                    f"- 'category': MUST be one of {ALLOWED_CATEGORIES}\n"
                    f"- 'priority': MUST be one of {ALLOWED_PRIORITIES}\n"
                    f"- 'department': MUST be one of {ALLOWED_DEPARTMENTS}\n"
                    "- 'summary': Concise 1-2 sentence English summary of the civic grievance.\n"
                    "- 'village_name': Village or Panchayat name mentioned in speech, or null if not mentioned.\n"
                    "- 'ward_number': Ward number mentioned in speech (e.g. 'Ward 3'), or null if not mentioned.\n"
                    "- 'address': Street, landmark, or area mentioned in speech, or null if not mentioned.\n"
                    "- 'citizen_name': Speaker's name if stated in the audio, or null if not mentioned.\n"
                )

            instruction = (
                "You are a multilingual Speech-to-Text and Civic Grievance Assistant for GramSeva (Karnataka Gram Panchayat Portal).\n"
                f"Expected speech language hint: {hint_label}.\n"
                "Listen carefully to the audio and return ONLY valid JSON with these keys:\n"
                "- 'original_transcript': Exact verbatim transcription of what the speaker said. "
                "If spoken in Kannada, transcribe accurately in Kannada script (ಕನ್ನಡ). If spoken in English, transcribe in English.\n"
                "- 'detected_language': 'kn' if spoken primarily in Kannada (or Kannada-English mix), else 'en'.\n"
                "- 'english_translation': Natural, accurate English translation of the full transcript (if already English, return the cleaned English text).\n"
                f"{extraction_fields}"
                "If the audio has no intelligible speech or only silence/noise, return 'original_transcript': '' and 'english_translation': ''."
            )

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

            last_err = None
            for model_name in unique_models:
                try:
                    response = client.models.generate_content(
                        model=model_name,
                        contents=[
                            instruction,
                            types.Part.from_bytes(data=audio_bytes, mime_type=norm_mime),
                        ],
                        config={
                            "response_mime_type": "application/json",
                            "temperature": 0.1,
                        },
                    )
                    data = json.loads(response.text.strip())
                    orig_text = (data.get("original_transcript") or "").strip()
                    eng_text = (data.get("english_translation") or orig_text).strip()
                    det_lang = data.get("detected_language")
                    if det_lang not in ("kn", "en"):
                        det_lang = _detect_script_language(orig_text)

                    if not orig_text:
                        return {
                            "success": False,
                            "original_transcript": "",
                            "english_translation": "",
                            "detected_language": det_lang,
                            "provider": f"gemini-audio ({model_name})",
                            "message": "No clear speech detected in the recording. Please speak closer to the microphone.",
                        }

                    heuristic = _keyword_heuristic_classifier(eng_text or orig_text)
                    category = data.get("category") if data.get("category") in ALLOWED_CATEGORIES else heuristic["category"]
                    priority = data.get("priority") if data.get("priority") in ALLOWED_PRIORITIES else heuristic["priority"]
                    department = data.get("department") if data.get("department") in ALLOWED_DEPARTMENTS else heuristic["department"]

                    return {
                        "success": True,
                        "original_transcript": orig_text,
                        "english_translation": eng_text,
                        "detected_language": det_lang,
                        "provider": f"gemini-audio ({model_name})",
                        "extracted_category": category,
                        "extracted_priority": priority,
                        "extracted_department": department,
                        "extracted_summary": data.get("summary") or eng_text[:160],
                        "village_name": data.get("village_name"),
                        "ward_number": data.get("ward_number"),
                        "address": data.get("address"),
                        "citizen_name": data.get("citizen_name"),
                    }
                except Exception as model_err:
                    last_err = model_err
                    logger.info(f"Audio STT model '{model_name}' unavailable ({model_err}); trying next candidate...")

            logger.warning(f"All Gemini audio STT models failed: {last_err}")
        except Exception as e:
            logger.warning(f"Gemini audio STT exception: {e}")

    return {
        "success": False,
        "original_transcript": "",
        "english_translation": "",
        "detected_language": "kn" if language_hint == "kn" else "en",
        "provider": "fallback",
        "fallback_required": True,
        "message": "Cloud speech recognition is temporarily busy. Please use browser speech dictation or type your complaint.",
    }
