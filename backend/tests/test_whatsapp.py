"""
Integration tests for WhatsApp Webhook & Conversational Intake Flow
"""
import pytest
from fastapi.testclient import TestClient
from backend.app.main import app

client = TestClient(app)


def test_meta_webhook_verification():
    # Success case with correct verify token
    resp = client.get(
        "/api/whatsapp/webhook",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "gramseva_webhook_secret_token_2026",
            "hub.challenge": "11559955"
        }
    )
    assert resp.status_code == 200
    assert resp.text == "11559955"

    # Unauthorized case with incorrect token
    bad_resp = client.get(
        "/api/whatsapp/webhook",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "wrong_token",
            "hub.challenge": "11559955"
        }
    )
    assert bad_resp.status_code == 403


def test_whatsapp_complete_conversation_flow():
    phone = "+919999888877"

    # Step 1: Citizen says "Hi" -> receives welcome buttons, then taps Register a complaint
    r0 = client.post("/api/whatsapp/simulate", json={"phone_number": phone, "message_text": "Hi"})
    assert r0.status_code == 200
    assert r0.json()["current_step"] == "WELCOME"
    assert len(r0.json()["interactive_options"]) >= 2

    r1 = client.post("/api/whatsapp/simulate", json={"phone_number": phone, "message_text": "CMD_REGISTER"})
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["current_step"] == "SELECT_CATEGORY"
    assert "Streetlight" in d1["bot_reply"]

    # Step 2: Citizen chooses category 4 (Water supply)
    r2 = client.post("/api/whatsapp/simulate", json={"phone_number": phone, "message_text": "4"})
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["current_step"] == "ENTER_DESCRIPTION"
    assert "Water supply" in d2["bot_reply"]

    # Step 3: Citizen enters description -> bot asks optional GPS share
    r3 = client.post("/api/whatsapp/simulate", json={
        "phone_number": phone,
        "message_text": "Borewell motor burnt out, no water in entire street for two days."
    })
    assert r3.status_code == 200
    d3 = r3.json()
    assert d3["current_step"] == "SHARE_GPS_LOCATION"

    # Step 3b: Citizen skips optional GPS or sends address directly
    r3b = client.post("/api/whatsapp/simulate", json={
        "phone_number": phone,
        "message_text": "CMD_SKIP"
    })
    assert r3b.status_code == 200
    assert r3b.json()["current_step"] == "ENTER_LOCATION"

    # Step 4: Citizen enters location + pincode
    r4 = client.post("/api/whatsapp/simulate", json={
        "phone_number": phone,
        "message_text": "Harohalli, Ward 1, Behind Primary Health Center, 562112"
    })
    assert r4.status_code == 200
    d4 = r4.json()
    assert d4["current_step"] == "ENTER_NAME"

    # Step 5: Citizen enters name
    r5 = client.post("/api/whatsapp/simulate", json={
        "phone_number": phone,
        "message_text": "Shivanna K"
    })
    assert r5.status_code == 200
    d5 = r5.json()
    assert d5["current_step"] == "ATTACH_PHOTO"

    # Step 6: Citizen skips photo
    r6 = client.post("/api/whatsapp/simulate", json={
        "phone_number": phone,
        "message_text": "SKIP"
    })
    assert r6.status_code == 200
    d6 = r6.json()
    if d6["current_step"] == "DUPLICATE_WARNING":
        d6 = client.post("/api/whatsapp/simulate", json={
            "phone_number": phone,
            "message_text": "CMD_DIFF_ISSUE"
        }).json()
    assert d6["current_step"] == "CONFIRM_SUBMISSION"
    assert "Shivanna K" in d6["bot_reply"]

    # Step 7: Citizen confirms with YES
    r7 = client.post("/api/whatsapp/simulate", json={
        "phone_number": phone,
        "message_text": "YES"
    })
    assert r7.status_code == 200
    d7 = r7.json()
    assert d7["complaint_created"] is True
    assert d7["tracking_id"].startswith("GS-")
    tracking_id = d7["tracking_id"]

    # Verify tracking via WhatsApp TRACK command
    r_track = client.post("/api/whatsapp/simulate", json={
        "phone_number": phone,
        "message_text": f"TRACK {tracking_id}"
    })
    assert r_track.status_code == 200
    assert "Submitted" in r_track.json()["bot_reply"]


def test_whatsapp_help_and_reset_options():
    """Verify Help & Reset options are present in interactive menus and handle mid-flow reset/help."""
    phone = "9845099887"

    # 1. Welcome menu includes Help and Reset
    r_hi = client.post("/api/whatsapp/simulate", json={
        "phone_number": phone,
        "message_text": "Hi",
    })
    assert r_hi.status_code == 200
    d_hi = r_hi.json()
    option_ids = [opt["id"] for opt in d_hi["interactive_options"]]
    assert "CMD_HELP" in option_ids
    assert "CMD_RESET" in option_ids

    # 2. Trigger Help command
    r_help = client.post("/api/whatsapp/simulate", json={
        "phone_number": phone,
        "message_text": "CMD_HELP",
    })
    assert r_help.status_code == 200
    d_help = r_help.json()
    assert d_help["current_step"] == "WELCOME"
    assert "Help" in d_help["bot_reply"]
    help_option_ids = [opt["id"] for opt in d_help["interactive_options"]]
    assert "CMD_HELP" in help_option_ids
    assert "CMD_RESET" in help_option_ids

    # 3. Start registration then trigger mid-flow Reset (preserving language)
    client.post("/api/whatsapp/simulate", json={
        "phone_number": phone,
        "message_text": "CMD_REGISTER",
    })
    r_reset = client.post("/api/whatsapp/simulate", json={
        "phone_number": phone,
        "message_text": "CMD_RESET",
    })
    assert r_reset.status_code == 200
    d_reset = r_reset.json()
    assert d_reset["current_step"] == "WELCOME"
    assert "Reset" in d_reset["bot_reply"]
    reset_option_ids = [opt["id"] for opt in d_reset["interactive_options"]]
    assert "CMD_HELP" in reset_option_ids
    assert "CMD_RESET" in reset_option_ids
