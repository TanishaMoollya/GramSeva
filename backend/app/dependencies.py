"""
GramSeva FastApi Dependencies & RBAC Protection
Ensures that protected administrative endpoints strictly require an active,
email-verified administrator JWT session.
"""
from typing import Dict, Any, Optional
from fastapi import Depends, HTTPException, status, Header, Request

from backend.app.services.security import decode_access_token
from backend.app.services.admin_auth_service import admin_auth_service
from backend.app.services.citizen_auth_service import citizen_auth_service

CITIZEN_AUTH_COOKIE_NAME = "gramseva_citizen_token"
STAFF_ROLES = {"primary_admin", "main_admin", "department_officer", "admin"}


def get_current_verified_admin(
    authorization: Optional[str] = Header(None, alias="Authorization")
) -> Dict[str, Any]:
    """
    Extracts, verifies, and decodes the Bearer token from the request.
    Verifies that the session belongs to an active, email-verified administrator.
    """
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Administrative authorization header is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authorization format. Must be 'Bearer <token>'.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = parts[1]
    payload = decode_access_token(token)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has expired or token is invalid. Please log in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not payload.get("verified"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email verification challenge has not been satisfied for this session."
        )

    if payload.get("role") not in STAFF_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: Administrative credentials required."
        )

    # Verify status in membership registry
    admin = admin_auth_service.get_admin_by_email(payload.get("email", ""))
    if not admin or admin.get("status") == "suspended":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrative account is suspended or no longer exists."
        )

    return payload


def require_primary_admin(
    admin: Dict[str, Any] = Depends(get_current_verified_admin)
) -> Dict[str, Any]:
    """
    Guarantees that only a Primary / Main Administrator (Panchayat Officer) can perform
    system-wide administrative management such as officer approvals and audit logs.
    """
    if admin.get("role") not in ["primary_admin", "main_admin"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access restricted: Requires Main Admin (Panchayat Officer) privileges."
        )
    return admin


def require_department_officer(
    admin: Dict[str, Any] = Depends(get_current_verified_admin)
) -> Dict[str, Any]:
    """
    Ensures the user is an authorized Department Officer or Main Admin.
    """
    if admin.get("role") not in ["department_officer", "primary_admin", "main_admin"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access restricted: Requires Department Officer privileges."
        )
    return admin


def get_optional_admin(
    authorization: Optional[str] = Header(None, alias="Authorization")
) -> Optional[Dict[str, Any]]:
    """
    Extracts staff admin claims if present, otherwise returns None.
    Explicitly rejects citizen tokens with HTTP 403 on staff routes.
    """
    if not authorization:
        return None
    parts = authorization.split()
    if len(parts) == 2 and parts[0].lower() == "bearer":
        payload = decode_access_token(parts[1])
        if payload:
            if payload.get("role") == "citizen":
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access denied: Citizen sessions cannot access staff endpoints.",
                )
            if payload.get("verified") and payload.get("role") in STAFF_ROLES:
                return payload
    return None


def get_current_citizen(
    request: Request,
    authorization: Optional[str] = Header(None, alias="Authorization"),
) -> Dict[str, Any]:
    """
    Authenticates a verified Citizen session via Bearer token or HttpOnly cookie.
    Strictly requires role='citizen' and verified=True.
    """
    token: Optional[str] = None
    if authorization:
        parts = authorization.split()
        if len(parts) == 2 and parts[0].lower() == "bearer":
            token = parts[1]
    if not token:
        token = request.cookies.get(CITIZEN_AUTH_COOKIE_NAME)

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Citizen authentication is required. Please sign in with your Gmail OTP.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_access_token(token)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Citizen session expired or invalid. Please log in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if payload.get("role") != "citizen" or not payload.get("verified"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Valid verified citizen credentials are required.",
        )

    citizen_id = payload.get("citizen_id") or payload.get("sub")
    citizen = citizen_auth_service.get_citizen_by_id(citizen_id) if citizen_id else None
    if not citizen or not citizen.get("is_verified"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Citizen profile not found or unverified. Please sign in again.",
        )

    return {
        "id": citizen["id"],
        "full_name": citizen["full_name"],
        "email": citizen["email"],
        "phone": citizen["phone"],
        "role": "citizen",
        "is_verified": True,
        "created_at": citizen.get("created_at"),
    }
