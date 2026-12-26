"""
Citizen Gmail OTP Authentication Service for GramSeva.

Supports:
- Citizen Registration & Login via 6-digit Email OTP
- 60-second cooldown & rolling rate limiting per email
- 5-minute OTP expiry & max 5 verification attempts lockout
- SHA-256 hashed OTP storage & constant-time comparison
- +91 10-digit Indian phone normalization & Unicode letter-only name validation
- Supabase PostgreSQL persistence with seamless in-memory demo fallback
"""
import hmac
import re
import secrets
import unicodedata
import uuid
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from fastapi import HTTPException, status

from backend.app.config import settings
from backend.app.database import get_db, get_demo_store
from backend.app.services.security import hash_token, create_access_token
from backend.app.services.email_service import send_citizen_otp_email

logger = logging.getLogger(__name__)

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _utc_now_naive() -> datetime:
    return datetime.utcnow()


def _parse_iso_utc(raw_value: Any) -> Optional[datetime]:
    if not raw_value:
        return None
    if isinstance(raw_value, datetime):
        if raw_value.tzinfo is not None:
            return raw_value.astimezone(timezone.utc).replace(tzinfo=None)
        return raw_value
    s = str(raw_value).strip()
    if not s:
        return None
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is not None:
            return dt.astimezone(timezone.utc).replace(tzinfo=None)
        return dt
    except ValueError:
        return None


def validate_citizen_name(raw_name: str) -> str:
    name = re.sub(r"\s+", " ", (raw_name or "").strip())
    if not name:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Full Name is required.")
    for ch in name:
        cat = unicodedata.category(ch)
        if not (cat[0] in ("L", "M") or ch in (" ", ".", "'", "-")):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Full Name can only contain letters and spaces (numbers and special symbols are not allowed).",
            )
    letter_count = sum(1 for ch in name if unicodedata.category(ch).startswith("L"))
    if letter_count < 2:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Full Name must contain at least 2 letters.",
        )
    return name


def normalize_citizen_phone(raw_phone: str) -> str:
    clean = re.sub(r"[\s\-]", "", (raw_phone or "").strip())
    if re.match(r"^\+91\d{10}$", clean):
        return clean
    if re.match(r"^0\d{10}$", clean):
        return f"+91{clean[1:]}"
    if re.match(r"^\d{10}$", clean):
        return f"+91{clean}"
    raise HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail="Please provide a valid 10-digit Indian mobile number (+91).",
    )


def normalize_citizen_email(raw_email: str) -> str:
    email = (raw_email or "").strip().lower()
    if not email or not EMAIL_REGEX.match(email):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Please provide a valid Gmail / email address.",
        )
    return email


def _otp_digest(email: str, otp_code: str) -> str:
    return hash_token(f"citizen_otp:{email.strip().lower()}:{otp_code.strip()}")


class CitizenAuthService:
    """Service layer for Citizen OTP registration, login, and profile retrieval."""

    def _db(self):
        return get_db()

    def _demo(self):
        return get_demo_store()

    def get_citizen_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        clean_email = email.strip().lower()
        sb = self._db()
        if sb:
            try:
                res = sb.table("citizens").select("*").eq("email", clean_email).execute()
                if res.data:
                    return res.data[0]
            except Exception as exc:
                logger.warning(f"Supabase get_citizen_by_email fallback: {exc}")

        return next(
            (c for c in self._demo().get("citizens", []) if str(c.get("email", "")).lower() == clean_email),
            None,
        )

    def get_citizen_by_phone(self, phone: str) -> Optional[Dict[str, Any]]:
        sb = self._db()
        if sb:
            try:
                res = sb.table("citizens").select("*").eq("phone", phone).execute()
                if res.data:
                    return res.data[0]
            except Exception as exc:
                logger.warning(f"Supabase get_citizen_by_phone fallback: {exc}")

        return next(
            (c for c in self._demo().get("citizens", []) if c.get("phone") == phone),
            None,
        )

    def get_citizen_by_id(self, citizen_id: str) -> Optional[Dict[str, Any]]:
        sb = self._db()
        if sb:
            try:
                res = sb.table("citizens").select("*").eq("id", citizen_id).execute()
                if res.data:
                    return res.data[0]
            except Exception as exc:
                logger.warning(f"Supabase get_citizen_by_id fallback: {exc}")

        return next(
            (c for c in self._demo().get("citizens", []) if c.get("id") == citizen_id),
            None,
        )

    def _get_recent_challenges_for_email(self, email: str) -> List[Dict[str, Any]]:
        clean_email = email.strip().lower()
        sb = self._db()
        if sb:
            try:
                res = (
                    sb.table("citizen_otp_challenges")
                    .select("*")
                    .eq("email", clean_email)
                    .order("created_at", desc=True)
                    .limit(10)
                    .execute()
                )
                if res.data is not None:
                    return res.data
            except Exception as exc:
                logger.warning(f"Supabase _get_recent_challenges fallback: {exc}")

        matches = [
            ch for ch in self._demo().get("citizen_otp_challenges", [])
            if str(ch.get("email", "")).lower() == clean_email
        ]
        matches.sort(key=lambda c: str(c.get("created_at", "")), reverse=True)
        return matches[:10]

    def _save_challenge(self, challenge: Dict[str, Any]) -> None:
        sb = self._db()
        if sb:
            try:
                sb.table("citizen_otp_challenges").insert(challenge).execute()
                return
            except Exception as exc:
                logger.warning(f"Supabase save citizen OTP challenge fallback: {exc}")
        self._demo().setdefault("citizen_otp_challenges", []).insert(0, challenge)

    def _update_challenge(self, challenge_id: str, updates: Dict[str, Any]) -> None:
        sb = self._db()
        if sb:
            try:
                sb.table("citizen_otp_challenges").update(updates).eq("id", challenge_id).execute()
            except Exception as exc:
                logger.warning(f"Supabase update citizen OTP challenge notice: {exc}")

        for ch in self._demo().get("citizen_otp_challenges", []):
            if ch.get("id") == challenge_id:
                ch.update(updates)
                break

    def _upsert_verified_citizen(
        self,
        email: str,
        full_name: Optional[str],
        phone: Optional[str],
    ) -> Dict[str, Any]:
        clean_email = email.strip().lower()
        now_iso = _utc_now_naive().isoformat()
        existing = self.get_citizen_by_email(clean_email)

        if existing:
            updates = {
                "is_verified": True,
                "updated_at": now_iso,
            }
            if full_name:
                updates["full_name"] = full_name
            if phone:
                updates["phone"] = phone

            sb = self._db()
            if sb:
                try:
                    res = sb.table("citizens").update(updates).eq("id", existing["id"]).execute()
                    if res.data:
                        existing.update(res.data[0])
                        return existing
                except Exception as exc:
                    logger.warning(f"Supabase update citizen fallback: {exc}")

            existing.update(updates)
            return existing

        citizen_record = {
            "id": str(uuid.uuid4()),
            "full_name": full_name or "Verified Citizen",
            "email": clean_email,
            "phone": phone or "",
            "is_verified": True,
            "created_at": now_iso,
            "updated_at": now_iso,
        }

        sb = self._db()
        if sb:
            try:
                res = sb.table("citizens").insert(citizen_record).execute()
                if res.data:
                    return res.data[0]
            except Exception as exc:
                logger.warning(f"Supabase insert citizen fallback: {exc}")

        self._demo().setdefault("citizens", []).append(citizen_record)
        return citizen_record

    def request_otp(
        self,
        mode: str,
        email: str,
        full_name: Optional[str] = None,
        phone: Optional[str] = None,
        ip_address: Optional[str] = None,
    ) -> Dict[str, Any]:
        clean_mode = (mode or "login").strip().lower()
        if clean_mode not in ("register", "login"):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Mode must be 'register' or 'login'.",
            )

        clean_email = normalize_citizen_email(email)
        existing_email = self.get_citizen_by_email(clean_email)

        validated_name: Optional[str] = None
        normalized_phone: Optional[str] = None

        if clean_mode == "register":
            validated_name = validate_citizen_name(full_name or "")
            normalized_phone = normalize_citizen_phone(phone or "")

            if existing_email and existing_email.get("is_verified"):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="An account with this email is already registered. Please switch to Login.",
                )

            existing_phone = self.get_citizen_by_phone(normalized_phone)
            if existing_phone and existing_phone.get("is_verified") and existing_phone.get("email") != clean_email:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="This mobile number is already registered with another citizen account.",
                )
        else:
            if not existing_email or not existing_email.get("is_verified"):
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="No verified citizen account found for this email. Please register first.",
                )
            validated_name = existing_email.get("full_name")
            normalized_phone = existing_email.get("phone")

        # Cooldown (60s) & rolling burst rate limit (max 5 requests per 15 minutes)
        now = _utc_now_naive()
        recent_challenges = self._get_recent_challenges_for_email(clean_email)
        if recent_challenges:
            latest_created = _parse_iso_utc(recent_challenges[0].get("created_at"))
            if latest_created:
                elapsed = (now - latest_created).total_seconds()
                if elapsed < settings.CITIZEN_OTP_COOLDOWN_SECONDS:
                    wait_sec = max(1, int(settings.CITIZEN_OTP_COOLDOWN_SECONDS - elapsed))
                    raise HTTPException(
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                        detail=f"Please wait {wait_sec} seconds before requesting another OTP.",
                    )

            window_start = now - timedelta(minutes=15)
            window_count = sum(
                1
                for ch in recent_challenges
                if (_parse_iso_utc(ch.get("created_at")) or datetime.min) >= window_start
            )
            if window_count >= 5:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many OTP requests for this email. Please try again after 15 minutes.",
                )

        otp_code = f"{secrets.randbelow(900000) + 100000}"
        expires_at = now + timedelta(minutes=settings.CITIZEN_OTP_EXPIRE_MINUTES)

        challenge = {
            "id": str(uuid.uuid4()),
            "citizen_id": existing_email["id"] if existing_email else None,
            "email": clean_email,
            "code_hash": _otp_digest(clean_email, otp_code),
            "mode": clean_mode,
            "pending_full_name": validated_name,
            "pending_phone": normalized_phone,
            "expires_at": expires_at.isoformat(),
            "attempts": 0,
            "consumed_at": None,
            "ip_address": ip_address or "127.0.0.1",
            "created_at": now.isoformat(),
        }
        self._save_challenge(challenge)

        send_citizen_otp_email(
            to_email=clean_email,
            full_name=validated_name or "Citizen",
            otp_code=otp_code,
            mode=clean_mode,
            expiry_minutes=settings.CITIZEN_OTP_EXPIRE_MINUTES,
        )

        resp: Dict[str, Any] = {
            "status": "OTP_SENT",
            "message": f"A 6-digit verification OTP has been sent to {clean_email}. Valid for {settings.CITIZEN_OTP_EXPIRE_MINUTES} minutes.",
            "email": clean_email,
            "mode": clean_mode,
            "expires_in_seconds": settings.CITIZEN_OTP_EXPIRE_MINUTES * 60,
            "cooldown_seconds": settings.CITIZEN_OTP_COOLDOWN_SECONDS,
        }
        if settings.OTP_DEMO_PREVIEW:
            resp["demo_otp"] = otp_code
        return resp

    def verify_otp(self, email: str, otp: str) -> Dict[str, Any]:
        clean_email = normalize_citizen_email(email)
        clean_otp = re.sub(r"\s+", "", (otp or "").strip())
        if not re.match(r"^\d{6}$", clean_otp):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Please enter the 6-digit numeric OTP.",
            )

        challenges = self._get_recent_challenges_for_email(clean_email)
        unconsumed = next((ch for ch in challenges if not ch.get("consumed_at")), None)
        if not unconsumed:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No active OTP challenge found. Please request a new OTP.",
            )

        now = _utc_now_naive()
        expires_at = _parse_iso_utc(unconsumed.get("expires_at"))
        if not expires_at or now > expires_at:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Your OTP has expired. Please request a new verification code.",
            )

        attempts = int(unconsumed.get("attempts") or 0)
        if attempts >= settings.CITIZEN_OTP_MAX_ATTEMPTS:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Maximum verification attempts exceeded. Please request a new OTP.",
            )

        expected_hash = str(unconsumed.get("code_hash") or "")
        candidate_hash = _otp_digest(clean_email, clean_otp)
        if not hmac.compare_digest(candidate_hash, expected_hash):
            new_attempts = attempts + 1
            self._update_challenge(unconsumed["id"], {"attempts": new_attempts})
            remaining = max(0, settings.CITIZEN_OTP_MAX_ATTEMPTS - new_attempts)
            if remaining == 0:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Maximum verification attempts exceeded. Please request a new OTP.",
                )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid OTP code. {remaining} attempt(s) remaining.",
            )

        # Mark challenge consumed
        self._update_challenge(unconsumed["id"], {"consumed_at": now.isoformat()})

        citizen = self._upsert_verified_citizen(
            email=clean_email,
            full_name=unconsumed.get("pending_full_name"),
            phone=unconsumed.get("pending_phone"),
        )

        token_payload = {
            "sub": citizen["id"],
            "citizen_id": citizen["id"],
            "email": citizen["email"],
            "full_name": citizen["full_name"],
            "phone": citizen["phone"],
            "role": "citizen",
            "verified": True,
        }
        access_token = create_access_token(token_payload)

        return {
            "access_token": access_token,
            "token_type": "bearer",
            "citizen": {
                "id": citizen["id"],
                "full_name": citizen["full_name"],
                "email": citizen["email"],
                "phone": citizen["phone"],
                "role": "citizen",
                "is_verified": bool(citizen.get("is_verified", True)),
                "created_at": citizen.get("created_at"),
            },
        }


citizen_auth_service = CitizenAuthService()
