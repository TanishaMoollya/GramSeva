"""
Meta WhatsApp Cloud API & Rural/Elderly-Friendly Multilingual State Machine for GramSeva.
Features:
- Interactive Reply Buttons & Tap-to-Select Category List (Meta Cloud API + Simulator)
- Full English & Kannada support (text + voice notes)
- Voice notes transcribe into Complaint Description while preserving original speech
  and continuing step-by-step for Location (WhatsApp Built-in GPS Share + Village/Ward/Address/Pincode),
  Name, Optional Photo, and Confirmation.
"""
import re
import uuid
import logging
import httpx
from typing import Dict, Any, Optional, Tuple, List
from datetime import datetime

from backend.app.config import settings
from backend.app.database import get_db, get_demo_store, get_next_tracking_id
from backend.app.services.gemini_service import classify_complaint_ai, translate_and_classify_text
from backend.app.services.speech_service import transcribe_and_process_audio
from backend.app.services.duplicate_service import duplicate_service

logger = logging.getLogger(__name__)

CATEGORY_MAP = {
    "1": "Streetlight issues",
    "2": "Garbage collection",
    "3": "Potholes and road damage",
    "4": "Water supply",
    "5": "Drainage and sanitation",
    "6": "Other public issues",
    "CAT_1": "Streetlight issues",
    "CAT_2": "Garbage collection",
    "CAT_3": "Potholes and road damage",
    "CAT_4": "Water supply",
    "CAT_5": "Drainage and sanitation",
    "CAT_6": "Other public issues",
}

CATEGORY_LABELS_KN = {
    "Streetlight issues": "ಬೀದಿ ದೀಪದ ಸಮಸ್ಯೆಗಳು",
    "Garbage collection": "ಕಸ ಸಂಗ್ರಹಣೆ",
    "Potholes and road damage": "ರಸ್ತೆ ಗುಂಡಿ ಮತ್ತು ಹಾನಿ",
    "Water supply": "ಕುಡಿಯುವ ನೀರು ಸರಬರಾಜು",
    "Drainage and sanitation": "ಚರಂಡಿ ಮತ್ತು ನೈರ್ಮಲ್ಯ",
    "Other public issues": "ಇತರೆ ಸಾರ್ವಜನಿಕ ಸಮಸ್ಯೆಗಳು",
}

CATEGORY_SHORT_KN = {
    "1": "ಬೀದಿ ದೀಪ ಸಮಸ್ಯೆ",
    "2": "ಕಸ ಸಂಗ್ರಹಣೆ",
    "3": "ರಸ್ತೆ ಗುಂಡಿ ಹಾನಿ",
    "4": "ನೀರು ಸರಬರಾಜು",
    "5": "ಚರಂಡಿ ನೈರ್ಮಲ್ಯ",
    "6": "ಇತರೆ ಸಮಸ್ಯೆಗಳು",
}

CATEGORY_KEYWORDS_KN = {
    "ಬೀದಿ ದೀಪ": "Streetlight issues",
    "ದೀಪ": "Streetlight issues",
    "ವಿದ್ಯುತ್": "Streetlight issues",
    "ಕಸ": "Garbage collection",
    "ತ್ಯಾಜ್ಯ": "Garbage collection",
    "ರಸ್ತೆ": "Potholes and road damage",
    "ಗುಂಡಿ": "Potholes and road damage",
    "ನೀರು": "Water supply",
    "ಚರಂಡಿ": "Drainage and sanitation",
    "ನೈರ್ಮಲ್ಯ": "Drainage and sanitation",
    "ಇತರೆ": "Other public issues",
}

CATEGORY_MENU_EN = (
    "Please tap *Select Category* below (or reply 1-6):\n"
    "1️⃣ Streetlight issues\n"
    "2️⃣ Garbage collection\n"
    "3️⃣ Potholes and road damage\n"
    "4️⃣ Water supply\n"
    "5️⃣ Drainage and sanitation\n"
    "6️⃣ Other public issues\n\n"
    "🎙️ _Tip: You can also send a Voice Note directly describing your problem!_"
)

CATEGORY_MENU_KN = (
    "ದಯವಿಟ್ಟು ಕೆಳಗಿನ *ವಿಭಾಗ ಆಯ್ಕೆಮಾಡಿ* ಬಟನ್ ಒತ್ತಿ (ಅಥವಾ 1-6 ಸಂಖ್ಯೆ ಕಳುಹಿಸಿ):\n"
    "1️⃣ ಬೀದಿ ದೀಪದ ಸಮಸ್ಯೆಗಳು\n"
    "2️⃣ ಕಸ ಸಂಗ್ರಹಣೆ\n"
    "3️⃣ ರಸ್ತೆ ಗುಂಡಿ ಮತ್ತು ಹಾನಿ\n"
    "4️⃣ ಕುಡಿಯುವ ನೀರು ಸರಬರಾಜು\n"
    "5️⃣ ಚರಂಡಿ ಮತ್ತು ನೈರ್ಮಲ್ಯ\n"
    "6️⃣ ಇತರೆ ಸಾರ್ವಜನಿಕ ಸಮಸ್ಯೆಗಳು\n\n"
    "🎙️ _ಸೂಚನೆ: ನೀವು ನೇರವಾಗಿ ಕನ್ನಡದಲ್ಲಿ ಧ್ವನಿ ಸಂದೇಶ (Voice Note) ಕೂಡ ಕಳುಹಿಸಬಹುದು!_"
)

STATUS_LABELS_KN = {
    "Submitted": "ಸಲ್ಲಿಸಲಾಗಿದೆ",
    "Under Review": "ಪರಿಶೀಲನೆಯಲ್ಲಿದೆ",
    "Assigned": "ನಿಯೋಜಿಸಲಾಗಿದೆ",
    "In Progress": "ಪ್ರಗತಿಯಲ್ಲಿದೆ",
    "Resolved": "ಪರಿಹರಿಸಲಾಗಿದೆ",
    "Rejected": "ತಿರಸ್ಕರಿಸಲಾಗಿದೆ",
}


def _contains_kannada(text: str) -> bool:
    return any("\u0C80" <= ch <= "\u0CFF" for ch in (text or ""))


def _parse_location_text(raw_text: str) -> Dict[str, str]:
    """
    Flexibly extracts Village/Gram Panchayat, Ward Number, Pincode, and Address
    from natural citizen messages in English or Kannada.
    """
    text = raw_text.strip()
    pincode = ""
    pin_match = re.search(r"\b(\d{6})\b", text)
    if pin_match:
        pincode = pin_match.group(1)
        text_no_pin = (text[:pin_match.start()] + text[pin_match.end():]).strip(" ,.-")
    else:
        text_no_pin = text

    ward = ""
    ward_match = re.search(r"(?:ward|ವಾರ್ಡ್)\s*(?:no\.?|number|ಸಂಖ್ಯೆ)?\s*[:#-]?\s*(\d+)", text_no_pin, re.IGNORECASE)
    if ward_match:
        ward = f"Ward {ward_match.group(1)}"

    parts = [p.strip() for p in re.split(r"[,;\n]+", text_no_pin) if p.strip()]
    village = parts[0] if parts else text_no_pin[:60]

    if not ward and len(parts) > 1:
        # Check if 2nd part is just a number or ward phrase
        if re.match(r"^\d{1,2}$", parts[1]):
            ward = f"Ward {parts[1]}"
        elif "ward" in parts[1].lower() or "ವಾರ್ಡ್" in parts[1]:
            ward = parts[1]

    if not ward:
        ward = "Ward 1"

    # Build clean remaining address
    remaining = [p for i, p in enumerate(parts) if i > 0 and p != ward and not re.match(r"^(?:ward|ವಾರ್ಡ್)\s*\d+$", p, re.I)]
    address = ", ".join(remaining) if remaining else text_no_pin

    return {
        "village_name": village or "Gram Panchayat",
        "ward_number": ward,
        "address": address or text,
        "pincode": pincode,
    }


async def _reverse_geocode_coords(lat: float, lng: float) -> Dict[str, str]:
    """
    Best-effort OpenStreetMap Nominatim reverse lookup for WhatsApp shared location pins.
    """
    try:
        async with httpx.AsyncClient(timeout=4.0) as client:
            resp = await client.get(
                "https://nominatim.openstreetmap.org/reverse",
                params={"lat": lat, "lon": lng, "format": "json", "addressdetails": 1},
                headers={"User-Agent": "GramSeva-Panchayat-Portal/1.0"},
            )
            if resp.status_code == 200:
                data = resp.json()
                addr = data.get("address", {})
                return {
                    "village": addr.get("village") or addr.get("suburb") or addr.get("town") or addr.get("hamlet") or "",
                    "taluk": addr.get("county") or addr.get("municipality") or "",
                    "district": addr.get("state_district") or addr.get("city") or "",
                    "pincode": addr.get("postcode") or "",
                    "display": data.get("display_name") or "",
                }
    except Exception:
        pass
    return {}


class WhatsAppService:
    def __init__(self):
        self.processed_wamids = set()

    def _build_welcome_options(self, lang: str) -> List[Dict[str, str]]:
        if lang == "kn":
            return [
                {"id": "CMD_REGISTER", "title": "ದೂರು ದಾಖಲಿಸಿ", "kind": "list"},
                {"id": "CMD_TRACK", "title": "ಸ್ಥಿತಿ ಪರಿಶೀಲಿಸಿ", "kind": "list"},
                {"id": "CMD_LANG_EN", "title": "English", "kind": "list"},
                {"id": "CMD_HELP", "title": "ಸಹಾಯ (Help)", "kind": "list"},
                {"id": "CMD_RESET", "title": "ರೀಸೆಟ್ (Reset)", "kind": "list"},
            ]
        return [
            {"id": "CMD_REGISTER", "title": "Register a complaint", "kind": "list"},
            {"id": "CMD_TRACK", "title": "Track a complaint", "kind": "list"},
            {"id": "CMD_LANG_KN", "title": "ಕನ್ನಡ (Kannada)", "kind": "list"},
            {"id": "CMD_HELP", "title": "Help & Guide", "kind": "list"},
            {"id": "CMD_RESET", "title": "Reset Chat", "kind": "list"},
        ]

    def _build_utility_options(self, lang: str) -> List[Dict[str, str]]:
        if lang == "kn":
            return [
                {"id": "CMD_HELP", "title": "❓ ಸಹಾಯ (Help)"},
                {"id": "CMD_RESET", "title": "🔄 ರೀಸೆಟ್ (Reset)"},
            ]
        return [
            {"id": "CMD_HELP", "title": "❓ Help"},
            {"id": "CMD_RESET", "title": "🔄 Reset"},
        ]

    def _build_category_options(self, lang: str) -> List[Dict[str, str]]:
        options = []
        for num in ["1", "2", "3", "4", "5", "6"]:
            title = CATEGORY_SHORT_KN[num] if lang == "kn" else CATEGORY_MAP[num]
            options.append({"id": f"CAT_{num}", "title": title[:24], "kind": "list"})
        return options

    def _build_skip_option(self, lang: str, label_en: str = "Skip", label_kn: str = "ಸ್ಕಿಪ್ ಮಾಡಿ") -> List[Dict[str, str]]:
        return [
            {"id": "CMD_SKIP", "title": label_kn if lang == "kn" else label_en},
            *self._build_utility_options(lang),
        ]

    def _build_confirm_options(self, lang: str) -> List[Dict[str, str]]:
        if lang == "kn":
            return [
                {"id": "CMD_YES", "title": "✅ ದೃಢೀಕರಿಸಿ (Yes)"},
                {"id": "CMD_NO", "title": "❌ ರದ್ದುಮಾಡಿ (No)"},
                {"id": "CMD_RESET", "title": "🔄 ರೀಸೆಟ್"},
            ]
        return [
            {"id": "CMD_YES", "title": "✅ Confirm & Submit"},
            {"id": "CMD_NO", "title": "❌ Cancel"},
            {"id": "CMD_RESET", "title": "🔄 Reset"},
        ]

    def _build_duplicate_options(self, lang: str) -> List[Dict[str, str]]:
        if lang == "kn":
            return [
                {"id": "CMD_SAME_ISSUE", "title": "✅ ಇದೇ ಸಮಸ್ಯೆ"},
                {"id": "CMD_DIFF_ISSUE", "title": "🆕 ಬೇರೆ ಸಮಸ್ಯೆ"},
                {"id": "CMD_RESET", "title": "🔄 ರೀಸೆಟ್"},
            ]
        return [
            {"id": "CMD_SAME_ISSUE", "title": "✅ Same Issue"},
            {"id": "CMD_DIFF_ISSUE", "title": "🆕 Different Issue"},
            {"id": "CMD_RESET", "title": "🔄 Reset"},
        ]

    def _build_confirmation_summary(self, phone_number: str, d: Dict[str, Any], lang: str) -> str:
        gps_status = (
            f"{d.get('latitude'):.4f}, {d.get('longitude'):.4f}"
            if d.get("latitude") and d.get("longitude")
            else ("ಹಂಚಿಲ್ಲ" if lang == "kn" else "Not shared")
        )
        if lang == "kn":
            cat_kn = CATEGORY_LABELS_KN.get(d.get("category", ""), d.get("category"))
            orig_line = d.get("original_description") or d.get("description")
            return (
                "📋 *ದಯವಿಟ್ಟು ನಿಮ್ಮ ದೂರಿನ ವಿವರಗಳನ್ನು ಪರಿಶೀಲಿಸಿ:*\n"
                "──────────────────────────\n"
                f"• *ನಾಗರಿಕರು:* {d.get('citizen_name')}\n"
                f"• *ಫೋನ್:* {phone_number}\n"
                f"• *ವಿಭಾಗ:* {cat_kn}\n"
                f"• *ವಿವರಣೆ:* {orig_line}\n"
                f"• *ಗ್ರಾಮ / ಪಂಚಾಯತ್:* {d.get('village_name')}\n"
                f"• *ವಾರ್ಡ್:* {d.get('ward_number')}\n"
                f"• *ವಿಳಾಸ:* {d.get('address')}\n"
                f"• *ಪಿನ್‌ಕೋಡ್:* {d.get('pincode') or 'ನೀಡಿಲ್ಲ'}\n"
                f"• *ನಕ್ಷೆ ಸ್ಥಳ (GPS):* {gps_status}\n"
                f"• *ಫೋಟೋ:* {'ಲಗತ್ತಿಸಲಾಗಿದೆ' if d.get('photo_url') else 'ಇಲ್ಲ'}\n"
                "──────────────────────────\n\n"
                "ದೂರು ಸಲ್ಲಿಸಲು ಕೆಳಗಿನ *✅ ದೃಢೀಕರಿಸಿ* ಬಟನ್ ಒತ್ತಿ:"
            )
        return (
            "📋 *Please Review Your Complaint Summary:*\n"
            "──────────────────────────\n"
            f"• *Citizen:* {d.get('citizen_name')}\n"
            f"• *Phone:* {phone_number}\n"
            f"• *Category:* {d.get('category')}\n"
            f"• *Description:* {d.get('original_description') or d.get('description')}\n"
            f"• *Village:* {d.get('village_name')}\n"
            f"• *Ward:* {d.get('ward_number')}\n"
            f"• *Address:* {d.get('address')}\n"
            f"• *Pincode:* {d.get('pincode') or 'Not provided'}\n"
            f"• *GPS Map Pin:* {gps_status}\n"
            f"• *Photo:* {'Attached' if d.get('photo_url') else 'None'}\n"
            "──────────────────────────\n\n"
            "Tap *✅ Confirm & Submit* below to register this grievance:"
        )

    def _format_duplicate_warning_msg(self, dup_result: Dict[str, Any], lang: str) -> str:
        matches = dup_result.get("matching_complaints") or []
        top = matches[0]
        sim_pct = int(round(float(top.get("similarity_score", 0.0)) * 100))
        dist = top.get("distance_in_metres")
        dist_txt_en = f"{int(round(dist))}m away" if dist is not None else "Same area"
        dist_txt_kn = f"{int(round(dist))} ಮೀ ದೂರ" if dist is not None else "ಅದೇ ಪ್ರದೇಶ"
        extra_count = max(0, len(matches) - 1)

        if lang == "kn":
            cat_kn = CATEGORY_LABELS_KN.get(top.get("category", ""), top.get("category"))
            extra_line = f"\n_(ಇಂತಹ ಇನ್ನೂ {extra_count} ದೂರುಗಳು ಕಂಡುಬಂದಿವೆ)_" if extra_count else ""
            return (
                "⚠️ *ಈಗಾಗಲೇ ಇಂತಹ ದೂರು ದಾಖಲಾಗಿರಬಹುದು!*\n\n"
                f"• *ದೂರು ಸಂಖ್ಯೆ:* `{top.get('tracking_id')}`\n"
                f"• *ವಿಭಾಗ:* {cat_kn}\n"
                f"• *ಸ್ಥಿತಿ:* {top.get('status')}\n"
                f"• *ಸ್ಥಳ:* {top.get('reported_location')}\n"
                f"• *ಹೋಲಿಕೆ:* {sim_pct}% ({dist_txt_kn}){extra_line}\n\n"
                "ಇದು ಈಗಾಗಲೇ ದಾಖಲಾದ ಅದೇ ಸಮಸ್ಯೆಯೇ? ಅಥವಾ ಬೇರೆ ಘಟನೆಯೇ?"
            )

        extra_line = f"\n_(+{extra_count} more similar active complaint(s) found)_" if extra_count else ""
        return (
            "⚠️ *Possible Duplicate Complaint Found!*\n\n"
            f"• *Existing Complaint ID:* `{top.get('tracking_id')}`\n"
            f"• *Category:* {top.get('category')}\n"
            f"• *Current Status:* {top.get('status')}\n"
            f"• *Reported Location:* {top.get('reported_location')}\n"
            f"• *Match:* {sim_pct}% ({dist_txt_en}){extra_line}\n\n"
            "Is this the same issue already reported, or a different incident?"
        )

    async def send_whatsapp_message(
        self,
        recipient_phone: str,
        text: str,
        interactive_options: Optional[List[Dict[str, str]]] = None,
        lang: str = "en",
    ) -> bool:
        """
        Sends an outbound WhatsApp message (Text, Reply Buttons, or Interactive List)
        via Meta Cloud API if configured, or logs to demo store.
        """
        clean_phone = re.sub(r"\D", "", recipient_phone)

        store = get_demo_store()
        store["whatsapp_messages"].append({
            "phone_number": recipient_phone,
            "direction": "outbound",
            "message_body": text,
            "created_at": datetime.utcnow().isoformat(),
        })

        if not settings.is_whatsapp_configured:
            logger.info(f"[WHATSAPP DEMO OUTBOUND to {recipient_phone}]: {text}")
            return True

        url = f"https://graph.facebook.com/{settings.WHATSAPP_API_VERSION}/{settings.WHATSAPP_PHONE_NUMBER_ID}/messages"
        headers = {
            "Authorization": f"Bearer {settings.WHATSAPP_ACCESS_TOKEN}",
            "Content-Type": "application/json",
        }

        payload: Dict[str, Any]
        if interactive_options:
            is_list = any(opt.get("kind") == "list" for opt in interactive_options) or len(interactive_options) > 3
            if is_list:
                is_category_list = any(opt["id"].startswith("CAT_") for opt in interactive_options)
                btn_label = (
                    ("ವಿಭಾಗ ಆಯ್ಕೆಮಾಡಿ" if lang == "kn" else "Select Category")
                    if is_category_list
                    else ("ಆಯ್ಕೆಮಾಡಿ" if lang == "kn" else "Choose Option")
                )
                sec_title = (
                    ("ದೂರಿನ ವಿಭಾಗಗಳು" if lang == "kn" else "Complaint Categories")
                    if is_category_list
                    else ("ಗ್ರಾಮಸೇವಾ ಮೆನು" if lang == "kn" else "GramSeva Menu")
                )
                rows = [
                    {
                        "id": opt["id"],
                        "title": opt["title"][:24],
                    }
                    for opt in interactive_options[:10]
                ]
                payload = {
                    "messaging_product": "whatsapp",
                    "to": clean_phone,
                    "type": "interactive",
                    "interactive": {
                        "type": "list",
                        "body": {"text": text[:1024]},
                        "action": {
                            "button": btn_label[:20],
                            "sections": [
                                {
                                    "title": sec_title[:24],
                                    "rows": rows,
                                }
                            ],
                        },
                    },
                }
            else:
                buttons = [
                    {
                        "type": "reply",
                        "reply": {
                            "id": opt["id"],
                            "title": opt["title"][:20],
                        },
                    }
                    for opt in interactive_options[:3]
                ]
                payload = {
                    "messaging_product": "whatsapp",
                    "to": clean_phone,
                    "type": "interactive",
                    "interactive": {
                        "type": "button",
                        "body": {"text": text[:1024]},
                        "action": {"buttons": buttons},
                    },
                }
        else:
            payload = {
                "messaging_product": "whatsapp",
                "to": clean_phone,
                "type": "text",
                "text": {"body": text},
            }

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(url, json=payload, headers=headers)
                if resp.status_code in [200, 201]:
                    logger.info(f"Meta WhatsApp message sent successfully to {recipient_phone}")
                    return True
                else:
                    logger.error(f"Meta WhatsApp API error: {resp.status_code} {resp.text}")
                    # Fallback to plain text if interactive payload rejected
                    if interactive_options:
                        fallback_payload = {
                            "messaging_product": "whatsapp",
                            "to": clean_phone,
                            "type": "text",
                            "text": {"body": text},
                        }
                        resp2 = await client.post(url, json=fallback_payload, headers=headers)
                        return resp2.status_code in [200, 201]
                    return False
        except Exception as e:
            logger.error(f"Failed to send Meta WhatsApp message: {e}")
            return False

    async def download_meta_media(self, media_id: str) -> Tuple[Optional[bytes], Optional[str]]:
        if not settings.is_whatsapp_configured or not media_id:
            return None, None

        meta_url = f"https://graph.facebook.com/{settings.WHATSAPP_API_VERSION}/{media_id}"
        headers = {"Authorization": f"Bearer {settings.WHATSAPP_ACCESS_TOKEN}"}
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                info_resp = await client.get(meta_url, headers=headers)
                if info_resp.status_code != 200:
                    logger.error(f"Failed to fetch Meta media info: {info_resp.status_code} {info_resp.text}")
                    return None, None
                info = info_resp.json()
                download_url = info.get("url")
                mime_type = info.get("mime_type", "audio/ogg")
                if not download_url:
                    return None, None

                file_resp = await client.get(download_url, headers=headers)
                if file_resp.status_code == 200:
                    return file_resp.content, mime_type
        except Exception as e:
            logger.error(f"Error downloading Meta WhatsApp media {media_id}: {e}")
        return None, None

    async def send_status_notification(
        self,
        recipient_phone: str,
        tracking_id: str,
        new_status: str,
        department_name: Optional[str] = None,
        remarks: Optional[str] = None,
        language: Optional[str] = None,
    ) -> bool:
        lang = language
        if not lang:
            conv = get_demo_store().get("whatsapp_conversations", {}).get(recipient_phone)
            lang = conv.get("language", "en") if conv else "en"

        if lang == "kn":
            status_kn = STATUS_LABELS_KN.get(new_status, new_status)
            dept_str = f" ({department_name} ವಿಭಾಗ)" if department_name else ""
            remarks_str = f"\n📝 ಟಿಪ್ಪಣಿ: {remarks}" if remarks else ""
            notification_text = (
                f"🏛️ *ಗ್ರಾಮಸೇವಾ ದೂರು ನವೀಕರಣ (GramSeva Update)*\n\n"
                f"ಪ್ರಿಯ ನಾಗರಿಕರೇ, ನಿಮ್ಮ ದೂರು *{tracking_id}* ಸ್ಥಿತಿ ನವೀಕರಿಸಲಾಗಿದೆ{dept_str}.\n\n"
                f"📌 *ಪ್ರಸ್ತುತ ಸ್ಥಿತಿ:* {status_kn} ({new_status})"
                f"{remarks_str}\n\n"
                f"ಹೆಚ್ಚಿನ ವಿವರಗಳಿಗೆ ಗ್ರಾಮಸೇವಾ ಪೋರ್ಟಲ್‌ನಲ್ಲಿ ಪರಿಶೀಲಿಸಿ ಅಥವಾ `TRACK {tracking_id}` ಎಂದು ಕಳುಹಿಸಿ."
            )
        else:
            dept_str = f" to the {department_name} Department" if department_name else ""
            remarks_str = f"\n📝 Remarks: {remarks}" if remarks else ""
            notification_text = (
                f"🏛️ *GramSeva Grievance Update*\n\n"
                f"Dear Citizen, your complaint *{tracking_id}* has been updated{dept_str}.\n\n"
                f"📌 *Current Status:* {new_status}"
                f"{remarks_str}\n\n"
                f"Track real-time progress on GramSeva Citizen Portal or reply with `TRACK {tracking_id}`."
            )

        store = get_demo_store()
        store["notifications"].append({
            "recipient_phone": recipient_phone,
            "channel": "whatsapp",
            "message_body": notification_text,
            "status": "sent",
            "sent_at": datetime.utcnow().isoformat(),
        })

        return await self.send_whatsapp_message(recipient_phone, notification_text)

    def _get_conversation(self, phone_number: str) -> Dict[str, Any]:
        store = get_demo_store()
        if phone_number not in store["whatsapp_conversations"]:
            store["whatsapp_conversations"][phone_number] = {
                "phone_number": phone_number,
                "current_step": "WELCOME",
                "language": "en",
                "collected_data": {},
                "last_interaction_at": datetime.utcnow().isoformat(),
            }
        return store["whatsapp_conversations"][phone_number]

    def _update_conversation(
        self,
        phone_number: str,
        step: str,
        data: Optional[Dict[str, Any]] = None,
        language: Optional[str] = None,
    ):
        conv = self._get_conversation(phone_number)
        conv["current_step"] = step
        if language in ("en", "kn"):
            conv["language"] = language
        if data:
            conv["collected_data"].update(data)
        conv["last_interaction_at"] = datetime.utcnow().isoformat()

    def _reset_conversation(self, phone_number: str, preserve_language: bool = True):
        store = get_demo_store()
        prev_lang = "en"
        if preserve_language and phone_number in store["whatsapp_conversations"]:
            prev_lang = store["whatsapp_conversations"][phone_number].get("language", "en")
        store["whatsapp_conversations"][phone_number] = {
            "phone_number": phone_number,
            "current_step": "WELCOME",
            "language": prev_lang,
            "collected_data": {},
            "last_interaction_at": datetime.utcnow().isoformat(),
        }

    def _gps_prompt(self, lang: str) -> Tuple[str, List[Dict[str, str]]]:
        if lang == "kn":
            text = (
                "📍 *ಸ್ಥಳದ ನಕ್ಷೆ ಹಂಚಿಕೆ (ಐಚ್ಛಿಕ / Optional)*\n\n"
                "ನೀವು ಸಮಸ್ಯೆಯ ಸ್ಥಳದ ಹತ್ತಿರದಲ್ಲಿದ್ದರೆ, ವಾಟ್ಸಾಪ್‌ನಲ್ಲಿ *📎 (Attach) → Location → Send your current location* ಒತ್ತಿ ಸ್ಥಳವನ್ನು ಕಳುಹಿಸಿ.\n\n"
                "ಅಥವಾ ನಿಮ್ಮ ಗ್ರಾಮ, ವಾರ್ಡ್ ಮತ್ತು ವಿಳಾಸವನ್ನು ನಮೂದಿಸಲು ಕೆಳಗಿನ *ಸ್ಕಿಪ್ (Skip)* ಬಟನ್ ಒತ್ತಿ:"
            )
        else:
            text = (
                "📍 *Share Problem Location Pin (Optional)*\n\n"
                "If you are at the spot, tap *📎 (Attach) → Location → Send your current location* on WhatsApp.\n\n"
                "Or simply tap *Skip* below to type your Village, Ward, Address & Pincode:"
            )
        return text, self._build_skip_option(lang, "Skip GPS", "ಸ್ಕಿಪ್ ಮಾಡಿ")

    def _address_prompt(self, lang: str, hint_text: str = "") -> str:
        hint_block = f"\n{hint_text}\n" if hint_text else "\n"
        if lang == "kn":
            return (
                "🏡 *ಗ್ರಾಮ, ವಾರ್ಡ್, ವಿಳಾಸ ಮತ್ತು ಪಿನ್‌ಕೋಡ್*\n"
                f"{hint_block}"
                "ದಯವಿಟ್ಟು ನಿಮ್ಮ *ಗ್ರಾಮ / ಗ್ರಾಮ ಪಂಚಾಯತ್, ವಾರ್ಡ್ ಸಂಖ್ಯೆ, ವಿಳಾಸ ಮತ್ತು 6-ಅಂಕಿಯ ಪಿನ್‌ಕೋಡ್* ನಮೂದಿಸಿ (ಅಥವಾ ಧ್ವನಿ ಸಂದೇಶ ಕಳುಹಿಸಿ):\n\n"
                "ಉದಾಹರಣೆ: `ಕಾಪು, ವಾರ್ಡ್ 2, ಸರ್ಕಾರಿ ಶಾಲೆಯ ಹತ್ತಿರ, 574106`"
            )
        return (
            "🏡 *Village, Ward Number, Address & Pincode*\n"
            f"{hint_block}"
            "Please enter (or speak via Voice Note) your *Village/Panchayat, Ward Number, Street/Landmark, and 6-digit Pincode*:\n\n"
            "Example: `Kaup, Ward 2, Near Primary School, 574106`"
        )

    async def process_location_message(
        self,
        phone_number: str,
        latitude: float,
        longitude: float,
        location_name: Optional[str] = None,
        location_address: Optional[str] = None,
        wamid: Optional[str] = None,
    ) -> Tuple[str, str, Dict[str, Any], Optional[str], List[Dict[str, str]]]:
        """
        Handles WhatsApp's built-in 'Share Location' attachment.
        Stores latitude/longitude, performs optional reverse geocoding, and prompts
        the user to confirm/enter Ward Number, Address & Pincode.
        """
        if wamid and wamid in self.processed_wamids:
            return "Duplicate location ignored", "ALREADY_PROCESSED", {}, None, []
        if wamid:
            self.processed_wamids.add(wamid)

        conv = self._get_conversation(phone_number)
        lang = conv.get("language", "en")

        store = get_demo_store()
        store["whatsapp_messages"].append({
            "wamid": wamid,
            "phone_number": phone_number,
            "direction": "inbound",
            "message_body": f"[📍 Shared WhatsApp Location]: {latitude:.5f}, {longitude:.5f}",
            "created_at": datetime.utcnow().isoformat(),
        })

        geo = await _reverse_geocode_coords(latitude, longitude)
        detected_parts = [p for p in [location_name, location_address, geo.get("village"), geo.get("taluk"), geo.get("district"), geo.get("pincode")] if p]
        detected_summary = ", ".join(dict.fromkeys(detected_parts))  # unique preserving order

        self._update_conversation(
            phone_number,
            "ENTER_LOCATION",
            {
                "latitude": latitude,
                "longitude": longitude,
                "district": geo.get("district") or None,
                "taluk": geo.get("taluk") or None,
                "detected_location_hint": detected_summary,
                "pincode": geo.get("pincode") or "",
            },
            language=lang,
        )

        hint_line = ""
        if detected_summary:
            hint_line = (
                f"✅ ನಕ್ಷೆ ಸ್ಥಳ ಸ್ವೀಕರಿಸಲಾಗಿದೆ (`{latitude:.4f}, {longitude:.4f}` — {detected_summary})\n"
                if lang == "kn"
                else f"✅ GPS Map Pin received (`{latitude:.4f}, {longitude:.4f}` — {detected_summary})\n"
            )
        else:
            hint_line = (
                f"✅ ನಕ್ಷೆ ಸ್ಥಳ ಸ್ವೀಕರಿಸಲಾಗಿದೆ (`{latitude:.4f}, {longitude:.4f}`)\n"
                if lang == "kn"
                else f"✅ GPS Map Pin received (`{latitude:.4f}, {longitude:.4f}`)\n"
            )

        return self._address_prompt(lang, hint_line), "ENTER_LOCATION", conv["collected_data"], None, self._build_utility_options(lang)

    async def process_voice_message(
        self,
        phone_number: str,
        audio_bytes: bytes,
        mime_type: Optional[str] = "audio/ogg",
        filename: Optional[str] = None,
        language_hint: str = "auto",
        wamid: Optional[str] = None,
    ) -> Tuple[str, str, Dict[str, Any], Optional[str], str, Optional[str], Optional[str], List[Dict[str, str]]]:
        """
        Processes an incoming WhatsApp voice note (Kannada or English).
        - When sent at WELCOME, SELECT_CATEGORY, or ENTER_DESCRIPTION:
          Transcribes speech into the complaint description (preserving original message),
          identifies category (if not selected yet), and ALWAYS proceeds to ask for
          Location (optional WhatsApp GPS share + Village/Ward/Address/Pincode) and Name.
        - When sent at ENTER_LOCATION, ENTER_NAME, or AWAITING_TRACKING_ID:
          Transcribes and fills that exact step.
        """
        if wamid and wamid in self.processed_wamids:
            return "Duplicate voice message ignored", "ALREADY_PROCESSED", {}, None, "en", None, None, []
        if wamid:
            self.processed_wamids.add(wamid)

        conv = self._get_conversation(phone_number)
        effective_hint = language_hint if language_hint in ("kn", "en") else conv.get("language", "auto")

        stt = await transcribe_and_process_audio(
            audio_bytes=audio_bytes,
            mime_type=mime_type,
            filename=filename,
            language_hint=effective_hint,
            extract_complaint=True,
        )

        if not stt.get("success") or not stt.get("original_transcript"):
            lang = conv.get("language", "en")
            err_reply = (
                "⚠️ ಕ್ಷಮಿಸಿ, ಧ್ವನಿ ಸಂದೇಶವನ್ನು ಸ್ಪಷ್ಟವಾಗಿ ಗುರುತಿಸಲು ಸಾಧ್ಯವಾಗಲಿಲ್ಲ. ದಯವಿಟ್ಟು ಮತ್ತೆ ಸ್ಪಷ್ಟವಾಗಿ ಮಾತನಾಡಿ ಅಥವಾ ಪಠ್ಯ ರೂಪದಲ್ಲಿ ಕಳುಹಿಸಿ."
                if lang == "kn"
                else "⚠️ Sorry, could not recognize speech clearly from that voice note. Please try speaking clearly or send a text message."
            )
            return err_reply, conv["current_step"], conv["collected_data"], None, lang, "", "", []

        orig_transcript = stt["original_transcript"].strip()
        eng_translation = (stt.get("english_translation") or orig_transcript).strip()
        det_lang = stt.get("detected_language") or ("kn" if _contains_kannada(orig_transcript) else "en")
        conv["language"] = det_lang

        store = get_demo_store()
        store["whatsapp_messages"].append({
            "wamid": wamid,
            "phone_number": phone_number,
            "direction": "inbound",
            "message_body": f"[🎙️ Voice Note ({det_lang.upper()})]: {orig_transcript}",
            "created_at": datetime.utcnow().isoformat(),
        })

        step = conv["current_step"]

        # Mid-flow steps: fill Location, Name, or Tracking ID cleanly from voice
        if step in ("ENTER_LOCATION", "SHARE_GPS_LOCATION", "ENTER_NAME", "AWAITING_TRACKING_ID"):
            if step == "SHARE_GPS_LOCATION":
                # Treat voice spoken during optional GPS prompt as location details directly
                conv["current_step"] = "ENTER_LOCATION"
            reply, next_step, cdata, tid, opts = await self.process_incoming_message(
                phone_number=phone_number,
                message_body=orig_transcript,
                language_override=det_lang,
            )
            return reply, next_step, cdata, tid, det_lang, orig_transcript, eng_translation, opts

        # WELCOME, SELECT_CATEGORY, or ENTER_DESCRIPTION:
        # Keep the voice message strictly as the complaint description (preserving original!)
        # and proceed to Location (Share Location optional + Village/Ward/Address/Pincode) -> Name -> Photo -> Confirm
        chosen_cat = conv["collected_data"].get("category") or stt.get("extracted_category") or "Other public issues"
        self._update_conversation(
            phone_number,
            "SHARE_GPS_LOCATION",
            {
                "category": chosen_cat,
                "description": eng_translation,
                "original_description": orig_transcript,
                "original_language": det_lang,
            },
            language=det_lang,
        )

        gps_text, skip_opts = self._gps_prompt(det_lang)
        if det_lang == "kn":
            cat_kn = CATEGORY_LABELS_KN.get(chosen_cat, chosen_cat)
            header = (
                "🎙️ *ನಿಮ್ಮ ಧ್ವನಿ ದೂರನ್ನು ವಿವರಣೆಯಾಗಿ ದಾಖಲಿಸಲಾಗಿದೆ:*\n"
                f"• *ಧ್ವನಿ ಪಠ್ಯ:* {orig_transcript}\n"
                f"• *ಗುರುತಿಸಿದ ವಿಭಾಗ:* {cat_kn}\n\n"
            )
        else:
            header = (
                "🎙️ *Voice Message Saved as Complaint Description:*\n"
                f"• *Transcript:* {orig_transcript}\n"
                f"• *Category:* {chosen_cat}\n\n"
            )

        return f"{header}{gps_text}", "SHARE_GPS_LOCATION", conv["collected_data"], None, det_lang, orig_transcript, eng_translation, skip_opts

    async def process_incoming_message(
        self,
        phone_number: str,
        message_body: str,
        media_url: Optional[str] = None,
        wamid: Optional[str] = None,
        language_override: Optional[str] = None,
    ) -> Tuple[str, str, Dict[str, Any], Optional[str], List[Dict[str, str]]]:
        """
        Multilingual (English & Kannada) state machine returning:
        (bot_reply, current_step, collected_data, generated_tracking_id, interactive_options)
        """
        if wamid:
            if wamid in self.processed_wamids:
                logger.info(f"Duplicate WhatsApp webhook event skipped: {wamid}")
                return "Duplicate message ignored", "ALREADY_PROCESSED", {}, None, []
            self.processed_wamids.add(wamid)

        store = get_demo_store()
        store["whatsapp_messages"].append({
            "wamid": wamid,
            "phone_number": phone_number,
            "direction": "inbound",
            "message_body": message_body,
            "media_url": media_url,
            "created_at": datetime.utcnow().isoformat(),
        })

        conv = self._get_conversation(phone_number)
        raw_text = (message_body or "").strip()
        text_upper = raw_text.upper()
        text_lower = raw_text.lower()

        # Language detection & explicit language buttons
        if language_override in ("en", "kn"):
            conv["language"] = language_override
        elif text_upper == "CMD_LANG_KN" or text_lower in ["kannada", "kn", "ಕನ್ನಡ", "ಕನ್ನಡ ಭಾಷೆ", "ಕನ್ನಡ (kannada)"]:
            conv["language"] = "kn"
            self._update_conversation(phone_number, "WELCOME", language="kn")
            return (
                "🌐 ಭಾಷೆಯನ್ನು *ಕನ್ನಡ*ಕ್ಕೆ ಬದಲಾಯಿಸಲಾಗಿದೆ.\n\n"
                "ನಮಸ್ಕಾರ! *ಗ್ರಾಮಸೇವಾ* ಗ್ರಾಮ ಪಂಚಾಯತ್ ಸಾರ್ವಜನಿಕ ಸೇವೆಗೆ ಸ್ವಾಗತ.\n"
                "ಕೆಳಗಿನ ಬಟನ್‌ಗಳಲ್ಲಿ ಒಂದನ್ನು ಒತ್ತಿ ಅಥವಾ ಕನ್ನಡದಲ್ಲಿ ಧ್ವನಿ ಸಂದೇಶ ಕಳುಹಿಸಿ:",
                "WELCOME",
                conv["collected_data"],
                None,
                self._build_welcome_options("kn"),
            )
        elif text_upper == "CMD_LANG_EN" or text_lower in ["english", "en", "ಇಂಗ್ಲಿಷ್"]:
            conv["language"] = "en"
            self._update_conversation(phone_number, "WELCOME", language="en")
            return (
                "🌐 Language switched to *English*.\n\n"
                "Namaskara! Welcome to *GramSeva* — your digital public grievance assistant.\n"
                "Tap an option below or send a Voice Note:",
                "WELCOME",
                conv["collected_data"],
                None,
                self._build_welcome_options("en"),
            )
        elif _contains_kannada(raw_text):
            conv["language"] = "kn"

        lang = conv.get("language", "en")

        # Universal Reset Command
        if text_upper in ["RESET", "RESTART", "MENU", "CANCEL", "CMD_RESET", "RESET CHAT", "🔄 RESET"] or raw_text in [
            "ರೀಸೆಟ್",
            "ಮೆನು",
            "ರದ್ದು",
            "ಮರುಪ್ರಾರಂಭಿಸಿ",
            "🔄 ರೀಸೆಟ್",
            "🔄 ರೀಸೆಟ್ (Reset)",
            "ರೀಸೆಟ್ (Reset)",
        ]:
            self._reset_conversation(phone_number, preserve_language=True)
            if lang == "kn":
                reply = (
                    "🔄 *ಗ್ರಾಮಸೇವಾ ಸೆಷನ್ ಮರುಪ್ರಾರಂಭಿಸಲಾಗಿದೆ*\n\n"
                    "ನಮಸ್ಕಾರ! *ಗ್ರಾಮಸೇವಾ*ಗೆ ಸ್ವಾಗತ. ದಯವಿಟ್ಟು ಕೆಳಗಿನ ಆಯ್ಕೆಯನ್ನು ಒತ್ತಿ:"
                )
            else:
                reply = (
                    "🔄 *GramSeva Session Reset*\n\n"
                    "Namaskara! Welcome to *GramSeva*.\nPlease select an option below:"
                )
            return reply, "WELCOME", {}, None, self._build_welcome_options(lang)

        # Direct Track Command or Button
        if text_upper == "CMD_TRACK" or text_lower in ["track a complaint", "view complaint", "ಸ್ಥಿತಿ ಪರಿಶೀಲಿಸಿ", "ದೂರು ಪರಿಶೀಲಿಸಿ"]:
            self._update_conversation(phone_number, "AWAITING_TRACKING_ID", language=lang)
            msg = (
                "🔍 ದೂರಿನ ಸ್ಥಿತಿ ಪರಿಶೀಲಿಸಲು ದಯವಿಟ್ಟು ನಿಮ್ಮ *ದೂರು ಟ್ರ್ಯಾಕಿಂಗ್ ಸಂಖ್ಯೆ (Tracking ID)* ಕಳುಹಿಸಿ.\nಉದಾಹರಣೆ: `GS-2026-1001`"
                if lang == "kn"
                else "🔍 Please enter your *Complaint Tracking ID* to view live status & resolution proof.\nExample: `GS-2026-1001`"
            )
            return msg, "AWAITING_TRACKING_ID", conv["collected_data"], None, self._build_utility_options(lang)

        if text_upper.startswith("TRACK") or raw_text.startswith("ಪರಿಶೀಲಿಸಿ"):
            parts = raw_text.split()
            if len(parts) > 1:
                target_id = parts[1].strip().upper()
                return await self._handle_tracking_lookup(target_id, phone_number, lang=lang)
            self._update_conversation(phone_number, "AWAITING_TRACKING_ID", language=lang)
            msg = (
                "🔍 ದೂರಿನ ಸ್ಥಿತಿ ತಿಳಿಯಲು ದಯವಿಟ್ಟು ನಿಮ್ಮ ದೂರು ಸಂಖ್ಯೆಯನ್ನು ಕಳುಹಿಸಿ (ಉದಾ: `GS-2026-1001`)."
                if lang == "kn"
                else "🔍 Please enter your *Complaint Tracking ID* (Example: `GS-2026-1001`)."
            )
            return msg, "AWAITING_TRACKING_ID", conv["collected_data"], None, self._build_utility_options(lang)

        if text_upper in ["HELP", "CMD_HELP"] or raw_text in ["ಸಹಾಯ", "ಹೆಲ್ಪ್", "ಸಹಾಯ (Help)", "Help & Guide", "❓ Help", "❓ ಸಹಾಯ (Help)"]:
            if lang == "kn":
                reply = (
                    "ℹ️ *ಗ್ರಾಮಸೇವಾ ವಾಟ್ಸಾಪ್ ಸಹಾಯ ಕೇಂದ್ರ*\n\n"
                    "• ದೂರು ದಾಖಲಿಸಲು *ದೂರು ದಾಖಲಿಸಿ* ಒತ್ತಿ ಅಥವಾ ಧ್ವನಿ ಸಂದೇಶ ಕಳುಹಿಸಿ\n"
                    "• ಸ್ಥಿತಿ ನೋಡಲು *ಸ್ಥಿತಿ ಪರಿಶೀಲಿಸಿ* ಅಥವಾ `TRACK GS-2026-1001` ಕಳುಹಿಸಿ\n"
                    "• ಭಾಷೆ ಬದಲಾಯಿಸಲು *English* / *ಕನ್ನಡ* ಕಳುಹಿಸಿ\n"
                    "• ಹೊಸದಾಗಿ ಪ್ರಾರಂಭಿಸಲು *RESET* ಕಳುಹಿಸಿ"
                )
            else:
                reply = (
                    "ℹ️ *GramSeva WhatsApp Help Desk*\n\n"
                    "• Tap *Register a complaint* or send a 🎙️ Voice Note (EN/KN)\n"
                    "• Tap *Track a complaint* or send `TRACK GS-2026-1001`\n"
                    "• Send *KANNADA* or *ENGLISH* to switch language\n"
                    "• Send *RESET* anytime to start over"
                )
            return reply, "WELCOME", conv["collected_data"], None, self._build_welcome_options(lang)

        # Global Register Button trigger
        if text_upper == "CMD_REGISTER" or text_lower in ["register a complaint", "ದೂರು ದಾಖಲಿಸಿ"]:
            self._update_conversation(phone_number, "SELECT_CATEGORY", {}, language=lang)
            if lang == "kn":
                reply = "🏛️ *ಹೊಸ ದೂರು ದಾಖಲಾತಿ*\n\n" + CATEGORY_MENU_KN
            else:
                reply = "🏛️ *Register a Civic Grievance*\n\n" + CATEGORY_MENU_EN
            return reply, "SELECT_CATEGORY", conv["collected_data"], None, self._build_category_options(lang)

        step = conv["current_step"]
        data = conv["collected_data"]

        # AWAITING_TRACKING_ID
        if step == "AWAITING_TRACKING_ID":
            cleaned_tid = raw_text.replace(" ", "").upper()
            return await self._handle_tracking_lookup(cleaned_tid, phone_number, lang=lang)

        # STEP 1: WELCOME
        if step == "WELCOME":
            greetings = ["1", "register", "complaint", "hi", "hlo", "hello", "hey", "namaskara", "namaste", "start", "ನಮಸ್ಕಾರ", "ದೂರು", "ಹಾಯ್", "ಪ್ರಾರಂಭಿಸಿ"]
            if text_lower in greetings or raw_text in greetings:
                if text_lower in ["1", "register", "complaint", "ದೂರು"]:
                    self._update_conversation(phone_number, "SELECT_CATEGORY", language=lang)
                    reply = CATEGORY_MENU_KN if lang == "kn" else CATEGORY_MENU_EN
                    return reply, "SELECT_CATEGORY", data, None, self._build_category_options(lang)
                # Warm Welcome with Interactive Tap Buttons (just like mobile WhatsApp!)
                if lang == "kn":
                    reply = (
                        "🙏 *ಗ್ರಾಮಸೇವಾ (GramSeva)* ಗೆ ಸ್ವಾಗತ!\n"
                        "ನಿಮ್ಮ ಗ್ರಾಮದ ಸಮಸ್ಯೆಗಳನ್ನು ತಿಳಿಸಲು ಮತ್ತು ದೂರಿನ ಸ್ಥಿತಿ ಪರಿಶೀಲಿಸಲು ನಾವು ಇಲ್ಲಿದ್ದೇವೆ.\n\n"
                        "ದಯವಿಟ್ಟು ಕೆಳಗಿನ ಆಯ್ಕೆಯನ್ನು ಒತ್ತಿ (ಅಥವಾ 🎙️ ಧ್ವನಿ ಸಂದೇಶ ಕಳುಹಿಸಿ).\n"
                        "_(ಸಹಾಯಕ್ಕಾಗಿ *HELP* ಅಥವಾ ಮರುಪ್ರಾರಂಭಿಸಲು *RESET* ಕಳುಹಿಸಿ)_"
                    )
                else:
                    reply = (
                        "🙏 Welcome to *GramSeva*!\n"
                        "Your digital Gram Panchayat grievance assistance service.\n\n"
                        "Please select an option below (or send a 🎙️ Voice Note directly).\n"
                        "_(Reply *HELP* for guide or *RESET* to start over anytime)_"
                    )
                return reply, "WELCOME", data, None, self._build_welcome_options(lang)
            else:
                # If citizen directly typed a full civic problem sentence on WELCOME!
                if len(raw_text) >= 15:
                    processed = await translate_and_classify_text(raw_text)
                    det_lang = processed.get("detected_language") or ("kn" if _contains_kannada(raw_text) else lang)
                    eng_trans = processed.get("english_translation") or raw_text
                    chosen_cat = processed.get("category") or "Other public issues"
                    self._update_conversation(
                        phone_number,
                        "SHARE_GPS_LOCATION",
                        {
                            "category": chosen_cat,
                            "description": eng_trans,
                            "original_description": raw_text,
                            "original_language": det_lang,
                        },
                        language=det_lang,
                    )
                    gps_text, skip_opts = self._gps_prompt(det_lang)
                    prefix = (
                        f"✅ ನಿಮ್ಮ ದೂರನ್ನು ದಾಖಲಿಸಲಾಗಿದೆ (ವಿಭಾಗ: *{CATEGORY_LABELS_KN.get(chosen_cat, chosen_cat)}*).\n\n"
                        if det_lang == "kn"
                        else f"✅ Complaint description recorded (Detected Category: *{chosen_cat}*).\n\n"
                    )
                    return f"{prefix}{gps_text}", "SHARE_GPS_LOCATION", conv["collected_data"], None, skip_opts

                reply = (
                    "ನಮಸ್ಕಾರ! *ಗ್ರಾಮಸೇವಾ*ಗೆ ಸ್ವಾಗತ. ದಯವಿಟ್ಟು ಕೆಳಗಿನ ಬಟನ್‌ಗಳಲ್ಲಿ ಒಂದನ್ನು ಒತ್ತಿ:"
                    if lang == "kn"
                    else "Namaskara! Welcome to *GramSeva*. Please select an option below:"
                )
                return reply, "WELCOME", data, None, self._build_welcome_options(lang)

        # STEP 2: SELECT CATEGORY
        if step == "SELECT_CATEGORY":
            selected_cat = CATEGORY_MAP.get(raw_text) or CATEGORY_MAP.get(text_upper)
            if not selected_cat:
                for k, v in CATEGORY_MAP.items():
                    if v.lower() in text_lower:
                        selected_cat = v
                        break
            if not selected_cat:
                for kw, v in CATEGORY_KEYWORDS_KN.items():
                    if kw in raw_text:
                        selected_cat = v
                        break

            if not selected_cat:
                menu = CATEGORY_MENU_KN if lang == "kn" else CATEGORY_MENU_EN
                warn = (
                    "⚠️ ದಯವಿಟ್ಟು ಕೆಳಗಿನ ಪಟ್ಟಿಯಿಂದ ವಿಭಾಗವನ್ನು ಆಯ್ಕೆಮಾಡಿ (ಅಥವಾ 1-6 ಕಳುಹಿಸಿ):"
                    if lang == "kn"
                    else "⚠️ Please tap a category from the menu below (or reply 1-6):"
                )
                return f"{warn}\n\n{menu}", "SELECT_CATEGORY", data, None, self._build_category_options(lang)

            self._update_conversation(phone_number, "ENTER_DESCRIPTION", {"category": selected_cat}, language=lang)
            if lang == "kn":
                cat_kn = CATEGORY_LABELS_KN.get(selected_cat, selected_cat)
                reply = (
                    f"✅ ಆಯ್ಕೆ ಮಾಡಿದ ವಿಭಾಗ: *{cat_kn}*\n\n"
                    "ದಯವಿಟ್ಟು ಸಮಸ್ಯೆಯನ್ನು ವಿವರವಾಗಿ ಬರೆಯಿರಿ ಅಥವಾ 🎙️ *ಧ್ವನಿ ಸಂದೇಶ (Voice Note)* ಕಳುಹಿಸಿ:"
                )
            else:
                reply = (
                    f"✅ Category selected: *{selected_cat}*\n\n"
                    "Please describe the problem in English or Kannada — you can *type* or send a 🎙️ *Voice Note*:"
                )
            return reply, "ENTER_DESCRIPTION", conv["collected_data"], None, self._build_utility_options(lang)

        # STEP 3: ENTER DESCRIPTION
        if step == "ENTER_DESCRIPTION":
            if len(raw_text) < 8:
                msg = (
                    "⚠️ ದಯವಿಟ್ಟು ಸಮಸ್ಯೆಯ ಕುರಿತು ಸ್ವಲ್ಪ ಹೆಚ್ಚು ವಿವರವನ್ನು ನೀಡಿ (ಅಥವಾ ಧ್ವನಿ ಸಂದೇಶ ಕಳುಹಿಸಿ)."
                    if lang == "kn"
                    else "⚠️ Please describe the issue in a bit more detail (at least 8 characters), or send a Voice Note."
                )
                return msg, "ENTER_DESCRIPTION", data, None, self._build_utility_options(lang)

            processed = await translate_and_classify_text(raw_text)
            det_lang = processed.get("detected_language") or ("kn" if _contains_kannada(raw_text) else lang)
            eng_trans = processed.get("english_translation") or raw_text

            self._update_conversation(
                phone_number,
                "SHARE_GPS_LOCATION",
                {
                    "description": eng_trans,
                    "original_description": raw_text,
                    "original_language": det_lang,
                },
                language=det_lang if det_lang in ("en", "kn") else lang,
            )
            eff_lang = det_lang if det_lang in ("en", "kn") else lang
            gps_text, skip_opts = self._gps_prompt(eff_lang)
            return gps_text, "SHARE_GPS_LOCATION", conv["collected_data"], None, skip_opts

        # STEP 4A: SHARE_GPS_LOCATION (Optional WhatsApp built-in GPS Location)
        if step == "SHARE_GPS_LOCATION":
            if text_upper in ["CMD_SKIP", "SKIP", "NO", "NONE"] or raw_text in ["ಸ್ಕಿಪ್", "ಸ್ಕಿಪ್ ಮಾಡಿ", "ಬೇಡ", "ಮುಂದುವರಿಸಿ"]:
                self._update_conversation(phone_number, "ENTER_LOCATION", language=lang)
                return self._address_prompt(lang), "ENTER_LOCATION", conv["collected_data"], None, self._build_utility_options(lang)
            # If elderly user directly typed their village/address/pincode here instead of pressing Skip, accept it seamlessly!
            if len(raw_text) >= 4:
                step = "ENTER_LOCATION"
            else:
                gps_text, skip_opts = self._gps_prompt(lang)
                return gps_text, "SHARE_GPS_LOCATION", data, None, skip_opts

        # STEP 4B: ENTER LOCATION (Village, Ward No, Address & Pincode)
        if step == "ENTER_LOCATION":
            if len(raw_text) < 3:
                msg = (
                    "⚠️ ದಯವಿಟ್ಟು ನಿಮ್ಮ ಗ್ರಾಮದ ಹೆಸರು, ವಾರ್ಡ್ ಸಂಖ್ಯೆ, ವಿಳಾಸ ಮತ್ತು ಪಿನ್‌ಕೋಡ್ ನಮೂದಿಸಿ."
                    if lang == "kn"
                    else "⚠️ Please enter your Village/Panchayat, Ward Number, Address, and Pincode."
                )
                return msg, "ENTER_LOCATION", data, None, self._build_utility_options(lang)

            parsed_loc = _parse_location_text(raw_text)
            final_pincode = parsed_loc["pincode"] or conv["collected_data"].get("pincode", "")
            self._update_conversation(
                phone_number,
                "ENTER_NAME",
                {
                    "village_name": parsed_loc["village_name"],
                    "ward_number": parsed_loc["ward_number"],
                    "address": parsed_loc["address"],
                    "pincode": final_pincode,
                },
                language=lang,
            )
            reply = (
                "👤 ದೂರಿನ ದಾಖಲೆಗಾಗಿ ದಯವಿಟ್ಟು ನಿಮ್ಮ *ಪೂರ್ಣ ಹೆಸರನ್ನು* ನಮೂದಿಸಿ (ಅಥವಾ ಧ್ವನಿಯಲ್ಲಿ ಹೇಳಿ):"
                if lang == "kn"
                else "👤 Please enter your *Full Name* for the complaint record (letters only):"
            )
            return reply, "ENTER_NAME", conv["collected_data"], None, self._build_utility_options(lang)

        # STEP 5: ENTER CITIZEN NAME
        if step == "ENTER_NAME":
            citizen_name = raw_text.strip()
            if len(citizen_name) < 2 or any(ch.isdigit() for ch in citizen_name):
                msg = (
                    "⚠️ ದಯವಿಟ್ಟು ಅಕ್ಷರಗಳನ್ನು ಮಾತ್ರ ಬಳಸಿ ಸರಿಯಾದ ಹೆಸರನ್ನು ನಮೂದಿಸಿ (ಸಂಖ್ಯೆಗಳಿಗೆ ಅವಕಾಶವಿಲ್ಲ)."
                    if lang == "kn"
                    else "⚠️ Please enter a valid Full Name using letters only (numbers are not allowed)."
                )
                return msg, "ENTER_NAME", data, None, self._build_utility_options(lang)

            self._update_conversation(phone_number, "ATTACH_PHOTO", {"citizen_name": citizen_name}, language=lang)
            if lang == "kn":
                reply = (
                    "📷 *ಸಮಸ್ಯೆಯ ಫೋಟೋ (ಐಚ್ಛಿಕ / Optional)*\n\n"
                    "ಸಮಸ್ಯೆಯ ಫೋಟೋ ಇದ್ದರೆ ಈಗ ಕಳುಹಿಸಿ.\n"
                    "ಫೋಟೋ ಇಲ್ಲದಿದ್ದರೆ ಕೆಳಗಿನ *ಸ್ಕಿಪ್ (Skip)* ಬಟನ್ ಒತ್ತಿ:"
                )
            else:
                reply = (
                    "📷 *Attach Photo Evidence (Optional)*\n\n"
                    "If you have a photo of the problem, send it now.\n"
                    "Or simply tap *Skip Photo* below to continue:"
                )
            return reply, "ATTACH_PHOTO", conv["collected_data"], None, self._build_skip_option(lang, "Skip Photo", "ಸ್ಕಿಪ್ ಮಾಡಿ")

        # STEP 6: ATTACH PHOTO
        if step == "ATTACH_PHOTO":
            photo_url = None
            if media_url:
                photo_url = media_url
            elif text_upper not in ["CMD_SKIP", "SKIP", "NO", "NONE"] and raw_text not in ["ಸ್ಕಿಪ್", "ಸ್ಕಿಪ್ ಮಾಡಿ", "ಬೇಡ", "ಮುಂದುವರಿಸಿ", "ಇಲ್ಲ"]:
                if raw_text.startswith("http://") or raw_text.startswith("https://"):
                    photo_url = raw_text

            self._update_conversation(phone_number, "CONFIRM_SUBMISSION", {"photo_url": photo_url}, language=lang)
            d = conv["collected_data"]

            # Run backend Duplicate Detection BEFORE proceeding to final submission
            dup_result = duplicate_service.check_duplicate(
                category=d.get("category") or "Other public issues",
                description=d.get("description") or "",
                original_description=d.get("original_description"),
                latitude=d.get("latitude"),
                longitude=d.get("longitude"),
                village_name=d.get("village_name"),
                ward_number=d.get("ward_number"),
                address=d.get("address"),
                pincode=d.get("pincode"),
            )
            if dup_result.get("duplicate_found") and dup_result.get("matching_complaints"):
                self._update_conversation(
                    phone_number,
                    "DUPLICATE_WARNING",
                    {"duplicate_matches": dup_result["matching_complaints"]},
                    language=lang,
                )
                warn_msg = self._format_duplicate_warning_msg(dup_result, lang)
                return warn_msg, "DUPLICATE_WARNING", conv["collected_data"], None, self._build_duplicate_options(lang)

            summary_box = self._build_confirmation_summary(phone_number, d, lang)
            return summary_box, "CONFIRM_SUBMISSION", conv["collected_data"], None, self._build_confirm_options(lang)

        # STEP 6B: DUPLICATE WARNING DECISION
        if step == "DUPLICATE_WARNING":
            if text_upper in ["CMD_SAME_ISSUE", "SAME", "SAME ISSUE"] or raw_text in ["ಇದೇ ಸಮಸ್ಯೆ", "✅ ಇದೇ ಸಮಸ್ಯೆ", "✅ Same Issue"]:
                matches = data.get("duplicate_matches") or []
                existing_tid = matches[0].get("tracking_id") if matches else None
                self._reset_conversation(phone_number, preserve_language=True)
                if existing_tid:
                    track_msg, _, _, _, opts = await self._handle_tracking_lookup(existing_tid, phone_number, lang=lang)
                    prefix = (
                        "✅ *ಹೊಸ ನಕಲಿ ದೂರು ದಾಖಲಿಸಲಾಗಿಲ್ಲ.*\nನೀವು ಇದೇ ಸಮಸ್ಯೆಯ ಪ್ರಸ್ತುತ ಸ್ಥಿತಿಯನ್ನು ಕೆಳಗೆ ನೋಡಬಹುದು:\n\n"
                        if lang == "kn"
                        else "✅ *No duplicate complaint was created.*\nHere are the live details of the existing complaint:\n\n"
                    )
                    return f"{prefix}{track_msg}", "WELCOME", {}, None, opts
                msg = (
                    "✅ ಹೊಸ ದೂರು ದಾಖಲಿಸಲಾಗಿಲ್ಲ. ಮುಖ್ಯ ಮೆನುಗೆ ಹಿಂತಿರುಗಲಾಗಿದೆ."
                    if lang == "kn"
                    else "✅ No duplicate complaint was created. Returning to the main menu."
                )
                return msg, "WELCOME", {}, None, self._build_welcome_options(lang)

            if text_upper in ["CMD_DIFF_ISSUE", "DIFFERENT", "DIFFERENT ISSUE", "NEW"] or raw_text in ["ಬೇರೆ ಸಮಸ್ಯೆ", "🆕 ಬೇರೆ ಸಮಸ್ಯೆ", "🆕 Different Issue"]:
                self._update_conversation(
                    phone_number,
                    "CONFIRM_SUBMISSION",
                    {"confirm_not_duplicate": True},
                    language=lang,
                )
                summary_box = self._build_confirmation_summary(phone_number, conv["collected_data"], lang)
                return summary_box, "CONFIRM_SUBMISSION", conv["collected_data"], None, self._build_confirm_options(lang)

            matches = data.get("duplicate_matches") or []
            if matches:
                warn_msg = self._format_duplicate_warning_msg({"matching_complaints": matches}, lang)
                return warn_msg, "DUPLICATE_WARNING", data, None, self._build_duplicate_options(lang)
            self._update_conversation(phone_number, "CONFIRM_SUBMISSION", language=lang)
            return self._build_confirmation_summary(phone_number, conv["collected_data"], lang), "CONFIRM_SUBMISSION", conv["collected_data"], None, self._build_confirm_options(lang)

        # STEP 7: CONFIRM SUBMISSION
        if step == "CONFIRM_SUBMISSION":
            if text_upper in ["CMD_YES", "YES", "Y", "CONFIRM", "SUBMIT"] or raw_text in ["ಹೌದು", "ಸರಿ", "ದೃಢೀಕರಿಸಿ", "✅ ದೃಢೀಕರಿಸಿ (Yes)", "✅ Confirm & Submit"]:
                d = conv["collected_data"]
                tracking_id, _comp_record = await self._create_complaint_from_whatsapp(phone_number, d)
                self._reset_conversation(phone_number, preserve_language=True)

                if lang == "kn":
                    success_msg = (
                        "🎉 *ದೂರು ಯಶಸ್ವಿಯಾಗಿ ದಾಖಲಾಗಿದೆ!*\n\n"
                        f"ನಿಮ್ಮ ದೂರು ಸಂಖ್ಯೆ (Tracking ID): *{tracking_id}*\n"
                        f"ಸ್ಥಿತಿ: *ಸಲ್ಲಿಸಲಾಗಿದೆ (Submitted)*\n"
                        f"ಗ್ರಾಮ / ವಾರ್ಡ್: *{d.get('village_name')} ({d.get('ward_number')})*\n\n"
                        "ನಮ್ಮ AI ವ್ಯವಸ್ಥೆ ನಿಮ್ಮ ದೂರನ್ನು ವಿಶ್ಲೇಷಿಸಿ ಸಂಬಂಧಪಟ್ಟ ಇಲಾಖೆಗೆ ಮಾಹಿತಿ ನೀಡಿದೆ.\n\n"
                        f"ಸ್ಥಿತಿ ಪರಿಶೀಲಿಸಲು ಕಳುಹಿಸಿ: `TRACK {tracking_id}`"
                    )
                else:
                    success_msg = (
                        "🎉 *Grievance Successfully Registered!*\n\n"
                        f"Your Unique Complaint ID: *{tracking_id}*\n"
                        f"Status: *Submitted*\n"
                        f"Location: *{d.get('village_name')} ({d.get('ward_number')})*\n\n"
                        "Our AI grievance engine has classified your complaint and notified the respective department.\n\n"
                        f"To track updates anytime, send:\n`TRACK {tracking_id}`"
                    )
                return success_msg, "COMPLETED", d, tracking_id, self._build_welcome_options(lang)

            elif text_upper in ["CMD_NO", "NO", "N", "CANCEL"] or raw_text in ["ಇಲ್ಲ", "ರದ್ದು", "ರದ್ದುಮಾಡಿ", "❌ ರದ್ದುಮಾಡಿ (No)", "❌ Cancel"]:
                self._reset_conversation(phone_number, preserve_language=True)
                msg = (
                    "❌ ದೂರು ನೋಂದಣಿಯನ್ನು ರದ್ದುಗೊಳಿಸಲಾಗಿದೆ. ಮತ್ತೆ ಪ್ರಾರಂಭಿಸಲು ಕೆಳಗಿನ ಬಟನ್ ಒತ್ತಿ:"
                    if lang == "kn"
                    else "❌ Complaint registration cancelled. Tap an option below whenever you wish to start again:"
                )
                return msg, "WELCOME", {}, None, self._build_welcome_options(lang)
            else:
                msg = (
                    "⚠️ ದಯವಿಟ್ಟು ಸಲ್ಲಿಸಲು *✅ ದೃಢೀಕರಿಸಿ* ಅಥವಾ ರದ್ದುಗೊಳಿಸಲು *❌ ರದ್ದುಮಾಡಿ* ಬಟನ್ ಒತ್ತಿ."
                    if lang == "kn"
                    else "⚠️ Please tap *✅ Confirm & Submit* or *❌ Cancel* below."
                )
                return msg, "CONFIRM_SUBMISSION", data, None, self._build_confirm_options(lang)

        # Fallback
        self._reset_conversation(phone_number, preserve_language=True)
        msg = (
            "ಗ್ರಾಮಸೇವಾಗೆ ಸ್ವಾಗತ! ದಯವಿಟ್ಟು ಕೆಳಗಿನ ಆಯ್ಕೆಯನ್ನು ಒತ್ತಿ:"
            if lang == "kn"
            else "Welcome to GramSeva! Please select an option below:"
        )
        return msg, "WELCOME", {}, None, self._build_welcome_options(lang)

    async def _create_complaint_from_whatsapp(self, phone: str, data: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
        tracking_id = get_next_tracking_id()
        complaint_id = str(uuid.uuid4())

        raw_desc = (data.get("description") or "").strip()
        orig_desc = (data.get("original_description") or raw_desc).strip()
        orig_lang = data.get("original_language") or ("kn" if _contains_kannada(orig_desc) else "en")

        ai_res = await classify_complaint_ai(orig_desc or raw_desc, data.get("category", "Other public issues"))
        eng_desc = (ai_res.get("english_translation") or raw_desc or orig_desc).strip()

        final_desc = eng_desc
        if orig_lang == "kn" and orig_desc and orig_desc != eng_desc:
            final_desc = f"{eng_desc}\n\n[Original (KN)]: {orig_desc}"

        valid_priorities = {"Low", "Medium", "High", "Critical"}
        raw_prio = ai_res.get("priority")
        validated_prio = raw_prio if raw_prio in valid_priorities else "Medium"

        district = data.get("district") or ""
        taluk = data.get("taluk") or ""
        pincode = data.get("pincode") or ""
        raw_address = data.get("address", "Rural Location")
        full_address = raw_address
        if district or taluk or pincode:
            full_address = f"[{district}|{taluk}|{pincode}|] {raw_address}"

        record = {
            "id": complaint_id,
            "tracking_id": tracking_id,
            "citizen_name": data.get("citizen_name", "WhatsApp Citizen"),
            "citizen_phone": phone,
            "category": data.get("category") or ai_res.get("category", "Other public issues"),
            "description": final_desc,
            "original_language": orig_lang,
            "original_description": orig_desc,
            "village_name": data.get("village_name", "Rural Gram Panchayat"),
            "ward_number": data.get("ward_number", "Ward 1"),
            "address": full_address,
            "district": district or None,
            "taluk": taluk or None,
            "pincode": pincode or None,
            "latitude": data.get("latitude"),
            "longitude": data.get("longitude"),
            "source": "whatsapp",
            "status": "Submitted",
            "priority": validated_prio,
            "ai_category": ai_res.get("category"),
            "ai_priority": validated_prio,
            "ai_department": ai_res.get("department"),
            "ai_summary": ai_res.get("summary"),
            "ai_confidence": ai_res.get("confidence", 0.90),
            "ai_reviewed": False,
            "ai_overridden": False,
            "assigned_department_id": None,
            "assigned_department_name": None,
            "assigned_officer_name": None,
            "resolution_remarks": None,
            "rejection_reason": None,
            "resolved_at": None,
            "created_at": datetime.utcnow().isoformat(),
            "updated_at": datetime.utcnow().isoformat(),
        }

        core_keys = {
            "id", "tracking_id", "citizen_name", "citizen_phone", "category", "description",
            "village_name", "ward_number", "address", "latitude", "longitude", "source",
            "status", "priority", "ai_category", "ai_priority", "ai_department", "ai_summary",
            "ai_confidence", "ai_reviewed", "ai_overridden", "assigned_department_id",
            "assigned_department_name", "assigned_officer_name",
            "resolution_remarks", "rejection_reason", "resolved_at", "created_at", "updated_at",
        }

        sb = get_db()
        if sb:
            for attempt in range(5):
                try:
                    sb_record = {k: v for k, v in record.items() if k in core_keys}
                    sb.table("complaints").insert(sb_record).execute()
                    break
                except Exception as e:
                    err_str = str(e).lower()
                    if ("23505" in err_str or "duplicate key" in err_str or "complaints_tracking_id_key" in err_str) and attempt < 4:
                        new_tid = get_next_tracking_id()
                        logger.warning(f"WhatsApp tracking ID collision, auto-incrementing to {new_tid}")
                        tracking_id = new_tid
                        record["tracking_id"] = new_tid
                        continue
                    logger.error(f"Failed to insert WhatsApp complaint into Supabase: {e}")
                    break

        store = get_demo_store()
        store["complaints"].insert(0, record)

        history_entry = {
            "id": str(uuid.uuid4()),
            "complaint_id": complaint_id,
            "previous_status": None,
            "new_status": "Submitted",
            "remarks": "Complaint submitted via GramSeva WhatsApp Bot.",
            "proof_url": None,
            "updated_by_name": f"{data.get('citizen_name', 'WhatsApp Citizen')} (WhatsApp)",
            "created_at": datetime.utcnow().isoformat(),
        }
        if sb:
            try:
                sb.table("complaint_status_history").insert(history_entry).execute()
            except Exception:
                pass
        store["status_history"].append(history_entry)

        if data.get("photo_url"):
            att = {
                "id": str(uuid.uuid4()),
                "complaint_id": complaint_id,
                "file_name": "whatsapp_upload.jpg",
                "file_url": data.get("photo_url"),
                "file_type": "image/jpeg",
                "attachment_type": "complaint",
                "uploaded_at": datetime.utcnow().isoformat(),
            }
            if sb:
                try:
                    sb.table("complaint_attachments").insert(att).execute()
                except Exception:
                    pass
            store["attachments"].append(att)

        return tracking_id, record

    async def _handle_tracking_lookup(self, target_id: str, phone: str, lang: str = "en") -> Tuple[str, str, Dict[str, Any], Optional[str], List[Dict[str, str]]]:
        store = get_demo_store()
        complaint = next((c for c in store["complaints"] if c["tracking_id"].upper() == target_id.upper()), None)

        sb = get_db()
        if not complaint and sb:
            try:
                res = sb.table("complaints").select("*").eq("tracking_id", target_id).execute()
                if res.data:
                    complaint = res.data[0]
            except Exception:
                pass

        if not complaint:
            msg = (
                f"❌ *{target_id}* ಸಂಖ್ಯೆಯ ಯಾವುದೇ ದೂರು ಕಂಡುಬಂದಿಲ್ಲ. ದಯವಿಟ್ಟು ಸರಿಯಾದ ಸಂಖ್ಯೆಯನ್ನು ನಮೂದಿಸಿ."
                if lang == "kn"
                else f"❌ No complaint found with ID *{target_id}*. Please verify the number and try again."
            )
            return msg, "WELCOME", {}, None, self._build_welcome_options(lang)

        status = complaint.get("status", "Submitted")
        dept = complaint.get("assigned_department_name") or ("ಪರಿಶೀಲನೆಯಲ್ಲಿದೆ" if lang == "kn" else "Under Review / Unassigned")
        remarks = complaint.get("resolution_remarks") or complaint.get("rejection_reason") or (
            "ಪ್ರಗತಿಯಲ್ಲಿದೆ." if lang == "kn" else "Under executive process."
        )

        status_icons = {
            "Submitted": "📩",
            "Under Review": "🔍",
            "Assigned": "👷",
            "In Progress": "⚙️",
            "Resolved": "✅",
            "Rejected": "❌",
        }
        icon = status_icons.get(status, "📌")

        if lang == "kn":
            status_kn = STATUS_LABELS_KN.get(status, status)
            cat_kn = CATEGORY_LABELS_KN.get(complaint.get("category", ""), complaint.get("category"))
            reply = (
                f"🔍 *ದೂರಿನ ಸ್ಥಿತಿ: {target_id}*\n"
                "──────────────────────────\n"
                f"• *ಸ್ಥಿತಿ:* {icon} *{status_kn}* ({status})\n"
                f"• *ವಿಭಾಗ:* {cat_kn}\n"
                f"• *ಗ್ರಾಮ/ವಾರ್ಡ್:* {complaint.get('village_name')} ({complaint.get('ward_number')})\n"
                f"• *ಇಲಾಖೆ:* {dept}\n"
                f"• *ಇತ್ತೀಚಿನ ಟಿಪ್ಪಣಿ:* {remarks}\n"
                f"• *ದಾಖಲಾದ ದಿನಾಂಕ:* {complaint.get('created_at', '')[:10]}\n"
                "──────────────────────────\n\n"
                "ಸಂಪೂರ್ಣ ವಿವರ ಮತ್ತು ಪರಿಹಾರ ಫೋಟೋವನ್ನು ಗ್ರಾಮಸೇವಾ ಪೋರ್ಟಲ್‌ನಲ್ಲಿ ನೋಡಬಹುದು."
            )
        else:
            reply = (
                f"🔍 *Grievance Status: {target_id}*\n"
                "──────────────────────────\n"
                f"• *Status:* {icon} *{status}*\n"
                f"• *Category:* {complaint.get('category')}\n"
                f"• *Village/Ward:* {complaint.get('village_name')} ({complaint.get('ward_number')})\n"
                f"• *Department:* {dept}\n"
                f"• *Latest Remarks:* {remarks}\n"
                f"• *Submitted On:* {complaint.get('created_at', '')[:10]}\n"
                "──────────────────────────\n\n"
                "View full timeline & photo proof on the GramSeva Citizen Portal."
            )
        return reply, "WELCOME", {}, None, self._build_welcome_options(lang)


whatsapp_service = WhatsAppService()
