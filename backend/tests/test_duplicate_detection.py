"""
Comprehensive Unit & Integration Tests for GramSeva Duplicate Complaint Detection System.

Covers all 7 core scenarios, edge cases (missing GPS, short descriptions, DB errors, PII removal),
FastAPI endpoints (/api/complaints/check-duplicate & ?check_duplicate=true), and WhatsApp flow.
"""
import copy
import re
from datetime import datetime
from unittest.mock import patch, MagicMock
import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.database import get_demo_store
from backend.app.services.duplicate_service import (
    duplicate_service,
    haversine_distance_metres,
)
from backend.app.services.email_service import get_email_outbox

client = TestClient(app)


@pytest.fixture
def isolated_complaints():
    """Provides clean isolated complaint store records without mutating live Supabase."""
    store = get_demo_store()
    orig_complaints = copy.deepcopy(store["complaints"])
    orig_history = copy.deepcopy(store["status_history"])

    base_complaints = [
        {
            "id": "dup-test-001",
            "tracking_id": "GS-2026-9001",
            "citizen_name": "Secret Citizen Alpha",
            "citizen_phone": "+919999000001",
            "category": "Garbage collection",
            "ai_category": "Garbage collection",
            "description": "Large garbage pile and plastic waste dumped near the Government School gate causing foul smell.",
            "village_name": "Harohalli",
            "ward_number": "Ward 3",
            "address": "Near Government School Gate, Main Road",
            "latitude": 12.65820,
            "longitude": 77.45210,
            "source": "web",
            "status": "Assigned",
            "priority": "High",
            "created_at": datetime.utcnow().isoformat(),
            "updated_at": datetime.utcnow().isoformat(),
        },
        {
            "id": "dup-test-002",
            "tracking_id": "GS-2026-9002",
            "citizen_name": "Secret Citizen Beta",
            "citizen_phone": "+919999000002",
            "category": "Streetlight issues",
            "ai_category": "Streetlight issues",
            "description": "Four streetlights outside the primary school entrance are broken and dark at night.",
            "village_name": "Harohalli",
            "ward_number": "Ward 3",
            "address": "Primary School Entrance",
            "latitude": 12.65830,
            "longitude": 77.45220,
            "source": "web",
            "status": "Submitted",
            "priority": "High",
            "created_at": datetime.utcnow().isoformat(),
            "updated_at": datetime.utcnow().isoformat(),
        },
        {
            "id": "dup-test-003",
            "tracking_id": "GS-2026-9003",
            "citizen_name": "Secret Citizen Gamma",
            "citizen_phone": "+919999000003",
            "category": "Water supply",
            "ai_category": "Water supply",
            "description": "Main drinking water pipeline burst near temple square wasting potable water.",
            "village_name": "Bidadi",
            "ward_number": "Ward 2",
            "address": "Near Temple Square",
            "latitude": 12.67100,
            "longitude": 77.44350,
            "source": "whatsapp",
            "status": "Resolved",  # Resolved -> must NEVER be flagged as active duplicate!
            "priority": "Critical",
            "created_at": datetime.utcnow().isoformat(),
            "updated_at": datetime.utcnow().isoformat(),
        },
        {
            "id": "dup-test-004",
            "tracking_id": "GS-2026-9004",
            "citizen_name": "Secret Citizen Delta",
            "citizen_phone": "+919999000004",
            "category": "Garbage collection",
            "ai_category": "Garbage collection",
            "description": "Uncollected garbage heap outside Kaup market bus stand causing stray dogs.",
            "village_name": "Kaup",
            "ward_number": "Ward 4",
            "address": "Near Market Bus Stand",
            "latitude": None,
            "longitude": None,
            "source": "whatsapp",
            "status": "In Progress",
            "priority": "Medium",
            "created_at": datetime.utcnow().isoformat(),
            "updated_at": datetime.utcnow().isoformat(),
        },
    ]

    store["complaints"] = base_complaints
    with patch("backend.app.services.duplicate_service.get_db", return_value=None):
        yield store
    store["complaints"] = orig_complaints
    store["status_history"] = orig_history


def test_haversine_formula_accuracy():
    # Exact same point -> 0m
    assert haversine_distance_metres(12.6582, 77.4521, 12.6582, 77.4521) == 0.0
    # ~11m north
    dist_close = haversine_distance_metres(12.6582, 77.4521, 12.6583, 77.4521)
    assert 5.0 <= dist_close <= 20.0
    # ~1.5 km away
    dist_far = haversine_distance_metres(12.6582, 77.4521, 12.6710, 77.4435)
    assert dist_far > 1000.0


def test_scenario_1_same_category_similar_desc_same_location(isolated_complaints):
    resp = client.post(
        "/api/complaints/check-duplicate",
        json={
            "category": "Garbage collection",
            "description": "Garbage accumulation problem near the school gate with plastic waste smell.",
            "latitude": 12.65825,  # ~8m away
            "longitude": 77.45215,
            "village_name": "Harohalli",
            "ward_number": "Ward 3",
            "address": "School Gate",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["duplicate_found"] is True
    assert data["recommendation"] == "possible_duplicate"
    assert data["similarity_score"] >= 0.75
    assert data["distance_in_metres"] is not None
    assert data["distance_in_metres"] <= 100.0
    assert len(data["matching_complaints"]) >= 1
    top = data["matching_complaints"][0]
    assert top["tracking_id"] == "GS-2026-9001"
    assert top["status"] == "Assigned"
    # Verify ZERO PII leaked!
    raw_str = str(data)
    assert "Secret Citizen Alpha" not in raw_str
    assert "9999000001" not in raw_str


def test_scenario_2_same_category_different_desc_same_location(isolated_complaints):
    resp = client.post(
        "/api/complaints/check-duplicate",
        json={
            "category": "Garbage collection",
            "description": "Compost tractor driver missed door-to-door wet kitchen bin pickup for elderly residents.",
            "latitude": 12.65820,
            "longitude": 77.45210,
            "village_name": "Harohalli",
            "ward_number": "Ward 3",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["duplicate_found"] is False
    assert data["matching_complaints"] == []


def test_scenario_3_same_description_different_location(isolated_complaints):
    resp = client.post(
        "/api/complaints/check-duplicate",
        json={
            "category": "Garbage collection",
            "description": "Large garbage pile and plastic waste dumped near the Government School gate causing foul smell.",
            "latitude": 12.69000,  # > 3 km away
            "longitude": 77.49000,
            "village_name": "Far Village",
            "ward_number": "Ward 8",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["duplicate_found"] is False


def test_scenario_4_different_category_same_location(isolated_complaints):
    resp = client.post(
        "/api/complaints/check-duplicate",
        json={
            "category": "Water supply",  # Unrelated to Garbage or Streetlight
            "description": "School gate street pipe water leakage near main road.",
            "latitude": 12.65820,
            "longitude": 77.45210,
            "village_name": "Harohalli",
            "ward_number": "Ward 3",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["duplicate_found"] is False


def test_scenario_5_and_7_submit_new_and_confirm_different_incident(isolated_complaints):
    # Scenario 5: No match -> check-duplicate returns false and registers cleanly
    no_dup = client.post(
        "/api/complaints/check-duplicate",
        json={
            "category": "Potholes and road damage",
            "description": "Deep dangerous pothole formed beside panchayat library culvert.",
            "latitude": 12.68100,
            "longitude": 77.47200,
        },
    )
    assert no_dup.status_code == 200
    assert no_dup.json()["duplicate_found"] is False

    # Enforce check_duplicate=true on POST /api/complaints blocks without confirmation
    r_req = client.post(
        "/api/auth/citizen/request-otp",
        json={"mode": "register", "email": "kiran.rao.dup@gmail.com", "full_name": "Kiran Rao", "phone": "+919845112233"},
    )
    assert r_req.status_code == 200
    otp_match = re.search(r"\b(\d{6})\b", get_email_outbox()[-1]["text"])
    assert otp_match
    r_ver = client.post("/api/auth/citizen/verify-otp", json={"email": "kiran.rao.dup@gmail.com", "otp": otp_match.group(1)})
    assert r_ver.status_code == 200
    cit_headers = {"Authorization": f"Bearer {r_ver.json()['access_token']}"}

    with patch("backend.app.services.complaint_service.get_db", return_value=None):
        conflict_resp = client.post(
            "/api/complaints?check_duplicate=true",
            headers=cit_headers,
            json={
                "citizen_name": "Kiran Rao",
                "citizen_phone": "+919845112233",
                "category": "Garbage collection",
                "description": "Garbage accumulation problem near the school gate with plastic waste smell.",
                "village_name": "Harohalli",
                "ward_number": "Ward 3",
                "address": "School Gate",
                "latitude": 12.65825,
                "longitude": 77.45215,
                "source": "web",
                "confirm_not_duplicate": False,
            },
        )
        assert conflict_resp.status_code == 409
        assert conflict_resp.json()["detail"]["duplicate_found"] is True

        # Scenario 7: Citizen confirms different incident -> succeeds & gets unique tracking ID
        confirm_resp = client.post(
            "/api/complaints?check_duplicate=true",
            headers=cit_headers,
            json={
                "citizen_name": "Kiran Rao",
                "citizen_phone": "+919845112233",
                "category": "Garbage collection",
                "description": "Garbage accumulation problem near the school gate with plastic waste smell.",
                "village_name": "Harohalli",
                "ward_number": "Ward 3",
                "address": "School Gate",
                "latitude": 12.65825,
                "longitude": 77.45215,
                "source": "web",
                "confirm_not_duplicate": True,
            },
        )
        assert confirm_resp.status_code == 201
        created = confirm_resp.json()
        assert created["tracking_id"].startswith("GS-")
        assert created["tracking_id"] != "GS-2026-9001"


def test_scenario_6_resolved_complaint_not_flagged(isolated_complaints):
    # Matches GS-2026-9003 in category, description, and exact GPS — but status is Resolved!
    resp = client.post(
        "/api/complaints/check-duplicate",
        json={
            "category": "Water supply",
            "description": "Main drinking water pipeline burst near temple square wasting potable water.",
            "latitude": 12.67100,
            "longitude": 77.44350,
            "village_name": "Bidadi",
            "ward_number": "Ward 2",
        },
    )
    assert resp.status_code == 200
    assert resp.json()["duplicate_found"] is False


def test_edge_cases_missing_gps_short_desc_and_db_failure(isolated_complaints):
    # 1. Missing GPS with matching Village + Ward + high text similarity -> detects duplicate cleanly
    res_no_gps_match = client.post(
        "/api/complaints/check-duplicate",
        json={
            "category": "Garbage collection",
            "description": "Garbage heap not collected outside Kaup market bus stand causing stray dogs.",
            "village_name": "Kaup",
            "ward_number": "Ward 4",
            "address": "Market Bus Stand",
        },
    )
    assert res_no_gps_match.status_code == 200
    d1 = res_no_gps_match.json()
    assert d1["duplicate_found"] is True
    assert d1["distance_in_metres"] is None
    assert d1["matching_complaints"][0]["tracking_id"] == "GS-2026-9004"

    # 2. Missing GPS with DIFFERENT Village/Ward -> MUST NOT match on description alone
    res_no_gps_diff_village = client.post(
        "/api/complaints/check-duplicate",
        json={
            "category": "Garbage collection",
            "description": "Uncollected garbage heap outside market bus stand causing stray dogs.",
            "village_name": "Udupi Town",
            "ward_number": "Ward 9",
        },
    )
    assert res_no_gps_diff_village.status_code == 200
    assert res_no_gps_diff_village.json()["duplicate_found"] is False

    # 3. Very short / unclear description -> ignored gracefully
    res_short = client.post(
        "/api/complaints/check-duplicate",
        json={
            "category": "Garbage collection",
            "description": "bad",
            "latitude": 12.65820,
            "longitude": 77.45210,
        },
    )
    assert res_short.status_code == 200
    assert res_short.json()["duplicate_found"] is False
    assert res_short.json()["recommendation"] == "insufficient_description"

    # 4. Database failure during fetch -> falls back gracefully instead of crashing
    broken_sb = MagicMock()
    broken_sb.table.side_effect = RuntimeError("Simulated Supabase outage")
    with patch("backend.app.services.duplicate_service.get_db", return_value=broken_sb):
        res_fallback = client.post(
            "/api/complaints/check-duplicate",
            json={
                "category": "Garbage collection",
                "description": "Garbage accumulation problem near the school gate with plastic waste smell.",
                "latitude": 12.65820,
                "longitude": 77.45210,
            },
        )
        assert res_fallback.status_code == 200
        assert res_fallback.json()["thresholds_used"]["fallback_used"] is True


def test_whatsapp_duplicate_detection_same_vs_different(isolated_complaints):
    with patch("backend.app.services.complaint_service.get_db", return_value=None), \
         patch("backend.app.services.whatsapp_service.get_db", return_value=None):
        phone = "+919876501122"
        client.post("/api/whatsapp/simulate", json={"phone_number": phone, "message_text": "RESET"})

        # Register Garbage complaint matching GS-2026-9001 via GPS + text
        client.post("/api/whatsapp/simulate", json={"phone_number": phone, "message_text": "CMD_REGISTER"})
        client.post("/api/whatsapp/simulate", json={"phone_number": phone, "message_text": "CAT_2"})
        client.post(
            "/api/whatsapp/simulate",
            json={
                "phone_number": phone,
                "message_text": "Large garbage pile and plastic waste dumped near the Government School gate.",
            },
        )
        client.post(
            "/api/whatsapp/simulate",
            json={
                "phone_number": phone,
                "message_text": "",
                "latitude": 12.65822,
                "longitude": 77.45212,
                "location_name": "Harohalli",
            },
        )
        client.post("/api/whatsapp/simulate", json={"phone_number": phone, "message_text": "Harohalli, Ward 3, Near School, 562112"})
        client.post("/api/whatsapp/simulate", json={"phone_number": phone, "message_text": "Mahesh Shetty"})
        dup_step = client.post("/api/whatsapp/simulate", json={"phone_number": phone, "message_text": "CMD_SKIP"}).json()

        assert dup_step["current_step"] == "DUPLICATE_WARNING"
        assert dup_step["complaint_created"] is False
        assert "GS-2026-9001" in dup_step["bot_reply"]
        opt_ids = [o["id"] for o in dup_step["interactive_options"]]
        assert "CMD_SAME_ISSUE" in opt_ids
        assert "CMD_DIFF_ISSUE" in opt_ids

        # Option 1: Citizen picks CMD_SAME_ISSUE -> no complaint created, shows existing tracking status
        same_resp = client.post("/api/whatsapp/simulate", json={"phone_number": phone, "message_text": "CMD_SAME_ISSUE"}).json()
        assert same_resp["complaint_created"] is False
        assert "GS-2026-9001" in same_resp["bot_reply"]
        assert "Assigned" in same_resp["bot_reply"]

        # Option 2: Repeat and choose CMD_DIFF_ISSUE -> moves to CONFIRM_SUBMISSION and creates new complaint
        client.post("/api/whatsapp/simulate", json={"phone_number": phone, "message_text": "CMD_REGISTER"})
        client.post("/api/whatsapp/simulate", json={"phone_number": phone, "message_text": "CAT_2"})
        client.post(
            "/api/whatsapp/simulate",
            json={
                "phone_number": phone,
                "message_text": "Large garbage pile and plastic waste dumped near the Government School gate.",
            },
        )
        client.post(
            "/api/whatsapp/simulate",
            json={"phone_number": phone, "message_text": "", "latitude": 12.65822, "longitude": 77.45212},
        )
        client.post("/api/whatsapp/simulate", json={"phone_number": phone, "message_text": "Harohalli, Ward 3, Near School, 562112"})
        client.post("/api/whatsapp/simulate", json={"phone_number": phone, "message_text": "Mahesh Shetty"})
        client.post("/api/whatsapp/simulate", json={"phone_number": phone, "message_text": "CMD_SKIP"})

        diff_resp = client.post("/api/whatsapp/simulate", json={"phone_number": phone, "message_text": "CMD_DIFF_ISSUE"}).json()
        assert diff_resp["current_step"] == "CONFIRM_SUBMISSION"

        final_resp = client.post("/api/whatsapp/simulate", json={"phone_number": phone, "message_text": "CMD_YES"}).json()
        assert final_resp["complaint_created"] is True
        assert final_resp["tracking_id"].startswith("GS-")
        assert final_resp["tracking_id"] != "GS-2026-9001"


def test_related_category_kannada_and_multiple_matches(isolated_complaints):
    # Add a second matching Garbage complaint slightly further away (45m away) and test related category
    isolated_complaints["complaints"].append({
        "id": "dup-test-005",
        "tracking_id": "GS-2026-9005",
        "citizen_name": "Hidden Name",
        "citizen_phone": "+919999000005",
        "category": "Drainage and sanitation",
        "ai_category": "Drainage and sanitation",
        "description": "Garbage waste and plastic pile blocking school gate drain causing bad smell.",
        "original_description": "ಶಾಲೆಯ ಗೇಟ್ ಬಳಿ ಕಸದ ರಾಶಿ ಮತ್ತು ಪ್ಲಾಸ್ಟಿಕ್ ತುಂಬಿ ದುರ್ವಾಸನೆ ಬರುತ್ತಿದೆ.",
        "original_language": "kn",
        "village_name": "Harohalli",
        "ward_number": "Ward 3",
        "address": "School Gate Drain",
        "latitude": 12.65855,  # ~40m away from 12.65820
        "longitude": 77.45210,
        "source": "web",
        "status": "Under Review",
        "priority": "Medium",
        "created_at": datetime.utcnow().isoformat(),
        "updated_at": datetime.utcnow().isoformat(),
    })

    resp = client.post(
        "/api/complaints/check-duplicate",
        json={
            "category": "Garbage collection",
            "description": "Garbage pile and plastic waste near school gate drain causing smell.",
            "latitude": 12.65822,
            "longitude": 77.45212,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["duplicate_found"] is True
    matched_ids = [m["tracking_id"] for m in data["matching_complaints"]]
    assert "GS-2026-9001" in matched_ids
    assert "GS-2026-9005" in matched_ids
    # Verify related category tag works properly
    rel_match = next(m for m in data["matching_complaints"] if m["tracking_id"] == "GS-2026-9005")
    assert rel_match["category_match_type"] == "related"


def test_admin_and_officer_per_complaint_duplicate_check(isolated_complaints):
    from backend.app.dependencies import get_optional_admin

    # Add an assigned Sanitation duplicate of GS-2026-9001
    isolated_complaints["complaints"][0]["assigned_department_name"] = "Sanitation"
    isolated_complaints["complaints"].append({
        "id": "dup-test-006",
        "tracking_id": "GS-2026-9006",
        "citizen_name": "Secret Citizen Epsilon",
        "citizen_phone": "+919999000006",
        "category": "Garbage collection",
        "ai_category": "Garbage collection",
        "description": "Garbage pile and plastic waste dumped near the Government School gate with bad smell.",
        "village_name": "Harohalli",
        "ward_number": "Ward 3",
        "address": "School Gate Main Road",
        "latitude": 12.65824,
        "longitude": 77.45214,
        "assigned_department_name": "Sanitation",
        "source": "web",
        "status": "Submitted",
        "priority": "High",
        "created_at": datetime.utcnow().isoformat(),
        "updated_at": datetime.utcnow().isoformat(),
    })

    with patch("backend.app.services.complaint_service.get_db", return_value=None):
        # 1. Check unique streetlight complaint (dup-test-002) -> Verified New Issue (never matches itself!)
        r_new = client.get("/api/complaints/dup-test-002/duplicate-check")
        assert r_new.status_code == 200
        d_new = r_new.json()
        assert d_new["duplicate_found"] is False
        assert d_new["matching_complaints"] == []

        # 2. Check GS-2026-9006 (dup-test-006) -> Flags GS-2026-9001 as duplicate and excludes GS-2026-9006 itself
        r_dup = client.get("/api/complaints/dup-test-006/duplicate-check")
        assert r_dup.status_code == 200
        d_dup = r_dup.json()
        assert d_dup["duplicate_found"] is True
        ids = [m["tracking_id"] for m in d_dup["matching_complaints"]]
        assert "GS-2026-9001" in ids
        assert "GS-2026-9006" not in ids

        # 3. Department Officer isolation check: Sanitation officer allowed (200), Electricity officer blocked (403)
        try:
            app.dependency_overrides[get_optional_admin] = lambda: {
                "role": "department_officer",
                "department_name": "Sanitation",
            }
            assert client.get("/api/complaints/dup-test-006/duplicate-check").status_code == 200

            app.dependency_overrides[get_optional_admin] = lambda: {
                "role": "department_officer",
                "department_name": "Electricity",
            }
            assert client.get("/api/complaints/dup-test-006/duplicate-check").status_code == 403
        finally:
            app.dependency_overrides.pop(get_optional_admin, None)


def test_short_exact_phrase_and_arbitrary_map_pin(isolated_complaints):
    """Verify arbitrary (non-default) GPS coordinates and short valid 10+ char phrases like 'not working' match exact duplicates."""
    isolated_complaints["complaints"].append({
        "id": "dup-test-007",
        "tracking_id": "GS-2026-9007",
        "citizen_name": "Test User",
        "citizen_phone": "+919999000007",
        "category": "Streetlight issues",
        "ai_category": "Streetlight issues",
        "description": "not working",
        "village_name": "Kuthyaru",
        "ward_number": "Ward 1",
        "address": "Main Cross",
        "latitude": 13.2584079,
        "longitude": 74.7336440,
        "source": "web",
        "status": "Submitted",
        "priority": "Medium",
        "created_at": datetime.utcnow().isoformat(),
        "updated_at": datetime.utcnow().isoformat(),
    })

    # Same arbitrary non-default pin + exact phrase 'not working' -> duplicate_found=True
    resp = client.post(
        "/api/complaints/check-duplicate",
        json={
            "category": "Streetlight issues",
            "description": "not working",
            "latitude": 13.2584079,
            "longitude": 74.7336440,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["duplicate_found"] is True
    assert data["similarity_score"] == 1.0
    assert data["distance_in_metres"] == 0.0
    assert data["matching_complaints"][0]["tracking_id"] == "GS-2026-9007"



