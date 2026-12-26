"""
Comprehensive Test Suite for Citizen Gmail OTP Authentication,
Gated Complaint Filing, Ownership Isolation (/api/complaints/mine),
and Admin/Officer RBAC Isolation.
"""
import re
from datetime import datetime, timedelta
from unittest.mock import patch
import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.config import settings
from backend.app.database import get_demo_store
from backend.app.services.security import decode_access_token
from backend.app.services.email_service import get_email_outbox, clear_email_outbox

client = TestClient(app)


@pytest.fixture(autouse=True)
def isolated_citizen_auth_state():
    """Resets citizen OTP store and email outbox between tests."""
    clear_email_outbox()
    store = get_demo_store()
    orig_citizens = list(store.get("citizens", []))
    orig_otps = list(store.get("citizen_otp_challenges", []))
    orig_complaints = list(store.get("complaints", []))
    store["citizens"] = []
    store["citizen_otp_challenges"] = []
    yield store
    store["citizens"] = orig_citizens
    store["citizen_otp_challenges"] = orig_otps
    store["complaints"] = orig_complaints


def _extract_last_otp() -> str:
    text = get_email_outbox()[-1]["text"]
    m = re.search(r"\b(\d{6})\b", text)
    assert m, f"Expected 6-digit OTP in email text: {text}"
    return m.group(1)


def _register_and_verify_citizen(email: str, full_name: str, phone: str) -> dict:
    r1 = client.post(
        "/api/auth/citizen/request-otp",
        json={"mode": "register", "email": email, "full_name": full_name, "phone": phone},
    )
    assert r1.status_code == 200
    otp = _extract_last_otp()
    r2 = client.post("/api/auth/citizen/verify-otp", json={"email": email, "otp": otp})
    assert r2.status_code == 200
    return r2.json()


def test_citizen_register_and_login_otp_flow():
    # 1. Register mode normalizes phone (+91) & sends 6-digit OTP
    r_reg = client.post(
        "/api/auth/citizen/request-otp",
        json={
            "mode": "register",
            "email": "Ramesh.Gowda@gmail.com",
            "full_name": "Ramesh Gowda",
            "phone": "9845112233",
        },
    )
    assert r_reg.status_code == 200
    reg_body = r_reg.json()
    assert reg_body["status"] == "OTP_SENT"
    assert reg_body["email"] == "ramesh.gowda@gmail.com"
    assert "demo_otp" not in reg_body  # Hidden by default when OTP_DEMO_PREVIEW=False

    otp = _extract_last_otp()
    r_ver = client.post(
        "/api/auth/citizen/verify-otp",
        json={"email": "ramesh.gowda@gmail.com", "otp": otp},
    )
    assert r_ver.status_code == 200
    ver_data = r_ver.json()
    assert ver_data["citizen"]["phone"] == "+919845112233"
    assert ver_data["citizen"]["full_name"] == "Ramesh Gowda"
    assert ver_data["citizen"]["role"] == "citizen"
    assert ver_data["citizen"]["is_verified"] is True

    claims = decode_access_token(ver_data["access_token"])
    assert claims is not None
    assert claims["role"] == "citizen"
    assert claims["verified"] is True

    # 2. Re-registering verified email returns 409 Conflict
    r_dup_reg = client.post(
        "/api/auth/citizen/request-otp",
        json={
            "mode": "register",
            "email": "ramesh.gowda@gmail.com",
            "full_name": "Ramesh Gowda",
            "phone": "9845112233",
        },
    )
    assert r_dup_reg.status_code == 409

    # 3. Unknown login returns 404 Not Found
    r_unknown = client.post(
        "/api/auth/citizen/request-otp",
        json={"mode": "login", "email": "unknown.citizen@gmail.com"},
    )
    assert r_unknown.status_code == 404

    # 4. Login mode succeeds after clearing cooldown
    store = get_demo_store()
    store["citizen_otp_challenges"][0]["created_at"] = (datetime.utcnow() - timedelta(seconds=90)).isoformat()
    r_login = client.post(
        "/api/auth/citizen/request-otp",
        json={"mode": "login", "email": "ramesh.gowda@gmail.com"},
    )
    assert r_login.status_code == 200
    login_otp = _extract_last_otp()
    r_login_ver = client.post(
        "/api/auth/citizen/verify-otp",
        json={"email": "ramesh.gowda@gmail.com", "otp": login_otp},
    )
    assert r_login_ver.status_code == 200
    assert r_login_ver.json()["citizen"]["email"] == "ramesh.gowda@gmail.com"


def test_otp_cooldown_rate_limit_expiry_and_lockout(isolated_citizen_auth_state):
    email = "security.citizen@gmail.com"
    r1 = client.post(
        "/api/auth/citizen/request-otp",
        json={"mode": "register", "email": email, "full_name": "Kavitha Rao", "phone": "9845001122"},
    )
    assert r1.status_code == 200
    correct_otp = _extract_last_otp()

    # Immediate second request blocked by 60s cooldown (HTTP 429)
    r2 = client.post(
        "/api/auth/citizen/request-otp",
        json={"mode": "register", "email": email, "full_name": "Kavitha Rao", "phone": "9845001122"},
    )
    assert r2.status_code == 429

    # 5 wrong attempts trigger lockout (HTTP 429) even if correct OTP is supplied afterward
    wrong_otp = "000000" if correct_otp != "000000" else "999999"
    for i in range(4):
        bad = client.post("/api/auth/citizen/verify-otp", json={"email": email, "otp": wrong_otp})
        assert bad.status_code == 400
    fifth = client.post("/api/auth/citizen/verify-otp", json={"email": email, "otp": wrong_otp})
    assert fifth.status_code == 429

    after_lock = client.post("/api/auth/citizen/verify-otp", json={"email": email, "otp": correct_otp})
    assert after_lock.status_code == 429

    # Request a fresh OTP after simulating cooldown passed, then force expiry (5+ mins ago) -> HTTP 400
    isolated_citizen_auth_state["citizen_otp_challenges"][0]["created_at"] = (
        datetime.utcnow() - timedelta(minutes=2)
    ).isoformat()
    r3 = client.post(
        "/api/auth/citizen/request-otp",
        json={"mode": "register", "email": email, "full_name": "Kavitha Rao", "phone": "9845001122"},
    )
    assert r3.status_code == 200
    expired_otp = _extract_last_otp()
    isolated_citizen_auth_state["citizen_otp_challenges"][0]["expires_at"] = (
        datetime.utcnow() - timedelta(seconds=10)
    ).isoformat()
    r_exp = client.post("/api/auth/citizen/verify-otp", json={"email": email, "otp": expired_otp})
    assert r_exp.status_code == 400
    assert "expired" in r_exp.json()["detail"].lower()


def test_otp_demo_preview_flag():
    with patch.object(settings, "OTP_DEMO_PREVIEW", True):
        r = client.post(
            "/api/auth/citizen/request-otp",
            json={
                "mode": "register",
                "email": "preview.citizen@gmail.com",
                "full_name": "Preview User",
                "phone": "9845778899",
            },
        )
        assert r.status_code == 200
        data = r.json()
        assert "demo_otp" in data
        assert re.match(r"^\d{6}$", data["demo_otp"])


def test_unauthenticated_complaints_and_citizen_rbac_isolation(isolated_citizen_auth_state):
    sample_payload = {
        "citizen_name": "Spoofed Name",
        "citizen_phone": "+919000000000",
        "category": "Water supply",
        "description": "Main water tap near community hall has been leaking continuously.",
        "village_name": "Harohalli",
        "ward_number": "Ward 2",
        "address": "Near Community Hall",
        "latitude": 12.6601,
        "longitude": 77.4501,
    }

    # Unauthenticated POST /api/complaints and GET /api/complaints/mine -> 401
    assert client.post("/api/complaints", json=sample_payload).status_code == 401
    assert client.get("/api/complaints/mine").status_code == 401

    # Authenticate Citizen A and Citizen B
    auth_a = _register_and_verify_citizen("citizen.a@gmail.com", "Asha Nayak", "9845111001")
    headers_a = {"Authorization": f"Bearer {auth_a['access_token']}"}
    citizen_a_id = auth_a["citizen"]["id"]

    auth_b = _register_and_verify_citizen("citizen.b@gmail.com", "Bharath Hegde", "9845111002")
    headers_b = {"Authorization": f"Bearer {auth_b['access_token']}"}
    citizen_b_id = auth_b["citizen"]["id"]

    # Citizen A submits 2 complaints (note spoofed name/phone overridden server-side!)
    r_a1 = client.post("/api/complaints", json=sample_payload, headers=headers_a)
    assert r_a1.status_code == 201
    c_a1 = r_a1.json()
    assert c_a1["citizen_id"] == citizen_a_id
    assert c_a1["citizen_name"] == "Asha Nayak"
    assert c_a1["citizen_phone"] == "+919845111001"

    payload_a2 = dict(sample_payload)
    payload_a2["category"] = "Streetlight issues"
    payload_a2["description"] = "Three streetlights near library junction are completely dark."
    payload_a2["latitude"] = 12.6688
    r_a2 = client.post("/api/complaints", json=payload_a2, headers=headers_a)
    assert r_a2.status_code == 201
    c_a2 = r_a2.json()

    # Citizen B submits 1 complaint
    payload_b1 = dict(sample_payload)
    payload_b1["category"] = "Potholes and road damage"
    payload_b1["description"] = "Large road crater near bus stand causing two-wheeler accidents."
    payload_b1["latitude"] = 12.6750
    r_b1 = client.post("/api/complaints", json=payload_b1, headers=headers_b)
    assert r_b1.status_code == 201
    c_b1 = r_b1.json()
    assert c_b1["citizen_id"] == citizen_b_id

    # Strict ownership isolation & newest-first order on GET /api/complaints/mine
    mine_a = client.get("/api/complaints/mine", headers=headers_a)
    assert mine_a.status_code == 200
    a_ids = [c["tracking_id"] for c in mine_a.json()]
    assert a_ids == [c_a2["tracking_id"], c_a1["tracking_id"]]
    assert c_b1["tracking_id"] not in a_ids

    mine_b = client.get("/api/complaints/mine", headers=headers_b)
    assert mine_b.status_code == 200
    b_ids = [c["tracking_id"] for c in mine_b.json()]
    assert b_ids == [c_b1["tracking_id"]]

    # Citizen token MUST return HTTP 403 on every Admin & Officer endpoint
    staff_get_routes = [
        "/api/auth/me",
        "/api/auth/administrators",
        "/api/auth/audit-logs",
        "/api/auth/department-officers",
        "/api/complaints",
        f"/api/complaints/{c_a1['id']}/duplicate-check",
        "/api/analytics/summary",
        "/api/analytics/export-csv",
    ]
    for route in staff_get_routes:
        resp = client.get(route, headers=headers_a)
        assert resp.status_code == 403, f"Expected 403 on GET {route}, got {resp.status_code}"

    assert client.patch(
        f"/api/complaints/{c_a1['id']}/status",
        headers=headers_a,
        json={"status": "Resolved", "notify_citizen": False},
    ).status_code == 403

    assert client.patch(
        f"/api/complaints/{c_a1['id']}/assign",
        headers=headers_a,
        json={"department_id": "d0000003-0000-0000-0000-000000000003", "department_name": "Water Supply"},
    ).status_code == 403

    assert client.patch(
        f"/api/complaints/{c_a1['id']}/ai-override",
        headers=headers_a,
        json={"priority": "Critical"},
    ).status_code == 403

    # Non-PII duplicate detection still flags Citizen A's active complaint for Citizen B without leaking Citizen A's PII
    dup_resp = client.post(
        "/api/complaints/check-duplicate",
        json={
            "category": "Water supply",
            "description": "Main water tap near community hall has been leaking continuously.",
            "latitude": 12.6601,
            "longitude": 77.4501,
        },
    )
    assert dup_resp.status_code == 200
    dup_data = dup_resp.json()
    assert dup_data["duplicate_found"] is True
    assert "Asha Nayak" not in str(dup_data)
    assert "9845111001" not in str(dup_data)
