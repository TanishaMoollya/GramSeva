"""
Tests for Multilingual (Kannada & English), Voice Accessibility,
and Citizen Input Validation in GramSeva.
"""
import io
import re
import wave
from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.services.email_service import get_email_outbox

client = TestClient(app)


def _get_citizen_headers(email: str, full_name: str, phone: str) -> dict:
    r_req = client.post(
        "/api/auth/citizen/request-otp",
        json={"mode": "register", "email": email, "full_name": full_name, "phone": phone},
    )
    assert r_req.status_code == 200
    m = re.search(r"\b(\d{6})\b", get_email_outbox()[-1]["text"])
    assert m
    r_ver = client.post("/api/auth/citizen/verify-otp", json={"email": email, "otp": m.group(1)})
    assert r_ver.status_code == 200
    return {"Authorization": f"Bearer {r_ver.json()['access_token']}"}


def _make_wav_bytes() -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b"\x01\x00" * 4000)
    return buf.getvalue()


def test_citizen_name_and_phone_validation():
    headers = _get_citizen_headers("validation.tester@gmail.com", "Tanisha M", "9845123456")

    # Reject numeric citizen name
    resp_bad_name = client.post(
        "/api/complaints",
        headers=headers,
        json={
            "citizen_name": "9373884",
            "citizen_phone": "+919845123456",
            "category": "Streetlight issues",
            "description": "Streetlight bulb broken near the primary school.",
            "village_name": "Harohalli",
            "ward_number": "Ward 1",
            "address": "Near Bus Stand",
        },
    )
    assert resp_bad_name.status_code == 422

    # Reject alphabetic / non-10-digit phone
    resp_bad_phone = client.post(
        "/api/complaints",
        headers=headers,
        json={
            "citizen_name": "Tanisha",
            "citizen_phone": "+91tanisha",
            "category": "Streetlight issues",
            "description": "Streetlight bulb broken near the primary school.",
            "village_name": "Harohalli",
            "ward_number": "Ward 1",
            "address": "Near Bus Stand",
        },
    )
    assert resp_bad_phone.status_code == 422

    # Reject 8-digit phone even with +91 prefix
    resp_short_phone = client.post(
        "/api/complaints",
        headers=headers,
        json={
            "citizen_name": "Tanisha",
            "citizen_phone": "+9198451234",
            "category": "Streetlight issues",
            "description": "Streetlight bulb broken near the primary school.",
            "village_name": "Harohalli",
            "ward_number": "Ward 1",
            "address": "Near Bus Stand",
        },
    )
    assert resp_short_phone.status_code == 422


def test_kannada_ai_classification():
    resp = client.post(
        "/api/ai/classify",
        json={
            "description": "ನಮ್ಮ ಗ್ರಾಮದ ಶಾಲೆಯ ಹತ್ತಿರ ಕುಡಿಯುವ ನೀರಿನ ಪೈಪ್ ಒಡೆದು ನೀರು ವ್ಯರ್ಥವಾಗುತ್ತಿದೆ.",
            "category": "Other public issues",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["category"] == "Water supply"
    assert data["department"] == "Water Supply"
    assert data["detected_language"] == "kn"


def test_kannada_whatsapp_conversation_flow():
    phone = "+919900112233"

    # Reset & switch to Kannada
    client.post("/api/whatsapp/simulate", json={"phone_number": phone, "message_text": "RESET"})
    r_lang = client.post("/api/whatsapp/simulate", json={"phone_number": phone, "message_text": "ಕನ್ನಡ"})
    assert r_lang.status_code == 200
    assert r_lang.json()["language"] == "kn"

    # Start complaint in Kannada via interactive button/command
    r0 = client.post("/api/whatsapp/simulate", json={"phone_number": phone, "message_text": "ನಮಸ್ಕಾರ"})
    assert r0.json()["current_step"] == "WELCOME"

    r1 = client.post("/api/whatsapp/simulate", json={"phone_number": phone, "message_text": "ದೂರು ದಾಖಲಿಸಿ"})
    assert r1.json()["current_step"] == "SELECT_CATEGORY"

    # Pick category 1 (Streetlight)
    r2 = client.post("/api/whatsapp/simulate", json={"phone_number": phone, "message_text": "CAT_1"})
    assert r2.json()["current_step"] == "ENTER_DESCRIPTION"

    # Send Kannada description -> prompts optional GPS share
    kannada_desc = "ಮುಖ್ಯ ರಸ್ತೆಯಲ್ಲಿ ಬೀದಿ ದೀಪಗಳು ಮೂರು ದಿನಗಳಿಂದ ಉರಿಯುತ್ತಿಲ್ಲ."
    r3 = client.post("/api/whatsapp/simulate", json={"phone_number": phone, "message_text": kannada_desc})
    assert r3.json()["current_step"] == "SHARE_GPS_LOCATION"
    assert r3.json()["collected_data"]["original_description"] == kannada_desc

    # Enter location + pincode directly (also skips optional GPS cleanly)
    r4 = client.post("/api/whatsapp/simulate", json={"phone_number": phone, "message_text": "ಕಾಪು, ವಾರ್ಡ್ 2, ದೇವಸ್ಥಾನದ ಹತ್ತಿರ, 574106"})
    assert r4.json()["current_step"] == "ENTER_NAME"
    assert r4.json()["collected_data"]["pincode"] == "574106"

    r5 = client.post("/api/whatsapp/simulate", json={"phone_number": phone, "message_text": "ರಮೇಶ್ ಗೌಡ"})
    assert r5.json()["current_step"] == "ATTACH_PHOTO"

    r6 = client.post("/api/whatsapp/simulate", json={"phone_number": phone, "message_text": "ಸ್ಕಿಪ್"})
    if r6.json()["current_step"] == "DUPLICATE_WARNING":
        r6 = client.post("/api/whatsapp/simulate", json={"phone_number": phone, "message_text": "CMD_DIFF_ISSUE"})
    assert r6.json()["current_step"] == "CONFIRM_SUBMISSION"

    r7 = client.post("/api/whatsapp/simulate", json={"phone_number": phone, "message_text": "ಹೌದು"})
    assert r7.status_code == 200
    body = r7.json()
    assert body["complaint_created"] is True
    assert body["tracking_id"].startswith("GS-")

    # Verify original Kannada message preserved when tracking
    tr = client.get(f"/api/complaints/track/{body['tracking_id']}")
    assert tr.status_code == 200
    assert tr.json()["original_description"] == kannada_desc
    assert tr.json()["original_language"] == "kn"


def test_whatsapp_voice_note_keeps_description_and_collects_location_ward_pincode():
    phone = "+919900887766"
    client.post("/api/whatsapp/simulate", json={"phone_number": phone, "message_text": "RESET"})
    mocked_stt = {
        "success": True,
        "original_transcript": "ನಮ್ಮ ವಾರ್ಡ್‌ನಲ್ಲಿ ಕಸದ ರಾಶಿ ತುಂಬಿದೆ, ದಯವಿಟ್ಟು ಸ್ವಚ್ಛಗೊಳಿಸಿ.",
        "english_translation": "Garbage has piled up in our ward, please clean it.",
        "detected_language": "kn",
        "provider": "gemini-audio (gemini-3.5-flash-lite)",
        "extracted_category": "Garbage collection",
        "extracted_priority": "High",
        "extracted_department": "Sanitation",
        "extracted_summary": "Garbage pile-up reported in ward.",
    }

    with patch("backend.app.services.whatsapp_service.transcribe_and_process_audio", new=AsyncMock(return_value=mocked_stt)):
        wav_bytes = _make_wav_bytes()
        resp = client.post(
            "/api/whatsapp/simulate-voice",
            data={"phone_number": phone, "language_hint": "kn"},
            files={"file": ("voice.wav", wav_bytes, "audio/wav")},
        )
        assert resp.status_code == 200
        data = resp.json()
        # Voice note MUST be kept in description and ask for location/GPS instead of auto-completing prematurely
        assert data["complaint_created"] is False
        assert data["current_step"] == "SHARE_GPS_LOCATION"
        assert data["allow_location_share"] is True
        assert data["language"] == "kn"
        assert data["transcript"] == mocked_stt["original_transcript"]
        assert data["collected_data"]["original_description"] == mocked_stt["original_transcript"]

    # Citizen shares WhatsApp built-in GPS location
    loc_resp = client.post(
        "/api/whatsapp/simulate",
        json={
            "phone_number": phone,
            "message_text": "",
            "latitude": 13.23868,
            "longitude": 74.7484,
            "location_name": "Kaup",
        },
    )
    assert loc_resp.status_code == 200
    assert loc_resp.json()["current_step"] == "ENTER_LOCATION"
    assert loc_resp.json()["collected_data"]["latitude"] == 13.23868

    # Citizen enters Village, Ward, Address & Pincode
    addr_resp = client.post(
        "/api/whatsapp/simulate",
        json={"phone_number": phone, "message_text": "ಕಾಪು, ವಾರ್ಡ್ 4, ಮಾರುಕಟ್ಟೆ ರಸ್ತೆ, 574106"},
    )
    assert addr_resp.json()["current_step"] == "ENTER_NAME"

    name_resp = client.post("/api/whatsapp/simulate", json={"phone_number": phone, "message_text": "ಸುರೇಶ್"})
    assert name_resp.json()["current_step"] == "ATTACH_PHOTO"

    photo_resp = client.post("/api/whatsapp/simulate", json={"phone_number": phone, "message_text": "CMD_SKIP"})
    if photo_resp.json()["current_step"] == "DUPLICATE_WARNING":
        photo_resp = client.post("/api/whatsapp/simulate", json={"phone_number": phone, "message_text": "CMD_DIFF_ISSUE"})
    assert photo_resp.json()["current_step"] == "CONFIRM_SUBMISSION"

    final_resp = client.post("/api/whatsapp/simulate", json={"phone_number": phone, "message_text": "CMD_YES"})
    assert final_resp.status_code == 200
    final_data = final_resp.json()
    assert final_data["complaint_created"] is True
    assert final_data["tracking_id"].startswith("GS-")


def test_ai_transcribe_endpoint():
    mocked_stt = {
        "success": True,
        "original_transcript": "The streetlight near the bus stop is broken.",
        "english_translation": "The streetlight near the bus stop is broken.",
        "detected_language": "en",
        "provider": "gemini-audio (gemini-3.5-flash-lite)",
        "extracted_category": "Streetlight issues",
        "extracted_priority": "High",
        "extracted_department": "Electricity",
        "extracted_summary": "Broken streetlight near bus stop.",
    }
    with patch("backend.app.routers.ai.transcribe_and_process_audio", new=AsyncMock(return_value=mocked_stt)):
        wav_bytes = _make_wav_bytes()
        resp = client.post(
            "/api/ai/transcribe",
            data={"language_hint": "en", "extract_complaint": "true"},
            files={"file": ("voice.wav", wav_bytes, "audio/wav")},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert data["detected_language"] == "en"
        assert data["extracted_category"] == "Streetlight issues"
