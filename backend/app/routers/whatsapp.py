"""
Meta WhatsApp Cloud API Webhook & Interactive Simulator Router
"""
import logging
from typing import Dict, Any, Optional
from fastapi import APIRouter, Request, Response, Query, HTTPException, status, UploadFile, File, Form
from backend.app.config import settings
from backend.app.models.whatsapp import (
    WhatsAppSimulationRequest,
    WhatsAppSimulationResponse
)
from backend.app.services.whatsapp_service import whatsapp_service
from backend.app.database import get_demo_store

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/whatsapp", tags=["WhatsApp Integration"])


@router.get("/webhook")
def verify_meta_webhook(
    hub_mode: Optional[str] = Query(None, alias="hub.mode"),
    hub_verify_token: Optional[str] = Query(None, alias="hub.verify_token"),
    hub_challenge: Optional[str] = Query(None, alias="hub.challenge")
):
    """
    Meta WhatsApp Cloud API Webhook Verification.
    Used by Meta's developer dashboard to verify server ownership.
    """
    logger.info(f"Webhook verification challenge received with token: {hub_verify_token}")
    if hub_mode == "subscribe" and hub_verify_token == settings.WHATSAPP_VERIFY_TOKEN:
        logger.info("Meta Webhook verification succeeded!")
        return Response(content=hub_challenge, media_type="text/plain")
    
    logger.warning("Meta Webhook verification failed: token mismatch.")
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Verification token mismatch")


@router.post("/webhook")
async def receive_meta_webhook(payload: Dict[str, Any]):
    """
    Meta WhatsApp Cloud API incoming message handler.
    Processes citizen grievance intake, responds with conversational bot,
    and creates complaint records in Supabase.
    """
    try:
        # Parse Meta WhatsApp payload structure
        entry_list = payload.get("entry", [])
        for entry in entry_list:
            for change in entry.get("changes", []):
                value = change.get("value", {})
                messages = value.get("messages", [])
                
                for msg in messages:
                    sender = msg.get("from")
                    if not sender:
                        continue
                    
                    sender_phone = f"+{sender}" if not sender.startswith("+") else sender
                    wamid = msg.get("id")
                    
                    body = ""
                    media_url = None
                    msg_type = msg.get("type", "text")
                    
                    if msg_type == "text":
                        body = msg.get("text", {}).get("body", "")
                    elif msg_type == "interactive":
                        # Button or list response
                        interactive = msg.get("interactive", {})
                        if interactive.get("type") == "button_reply":
                            body = interactive.get("button_reply", {}).get("id") or interactive.get("button_reply", {}).get("title", "")
                        elif interactive.get("type") == "list_reply":
                            body = interactive.get("list_reply", {}).get("id") or interactive.get("list_reply", {}).get("title", "")
                    elif msg_type == "image":
                        media_url = msg.get("image", {}).get("url") or "https://images.unsplash.com/photo-1584467735871-8e85353a8413"
                        body = msg.get("image", {}).get("caption", "Attached Photo")
                    elif msg_type in ("audio", "voice"):
                        audio_obj = msg.get("audio") or msg.get("voice") or {}
                        media_id = audio_obj.get("id")
                        if media_id:
                            audio_bytes, mime = await whatsapp_service.download_meta_media(media_id)
                            if audio_bytes:
                                v_reply, v_step, _, _tid, det_lang, _orig, _eng, v_opts = await whatsapp_service.process_voice_message(
                                    phone_number=sender_phone,
                                    audio_bytes=audio_bytes,
                                    mime_type=mime or audio_obj.get("mime_type", "audio/ogg"),
                                    wamid=wamid,
                                )
                                if v_reply and v_step != "ALREADY_PROCESSED":
                                    await whatsapp_service.send_whatsapp_message(
                                        sender_phone, v_reply, interactive_options=v_opts, lang=det_lang
                                    )
                                continue
                    elif msg_type == "location":
                        loc_obj = msg.get("location") or {}
                        lat = loc_obj.get("latitude")
                        lng = loc_obj.get("longitude")
                        if lat is not None and lng is not None:
                            l_reply, l_step, _, _tid, l_opts = await whatsapp_service.process_location_message(
                                phone_number=sender_phone,
                                latitude=float(lat),
                                longitude=float(lng),
                                location_name=loc_obj.get("name"),
                                location_address=loc_obj.get("address"),
                                wamid=wamid,
                            )
                            conv = whatsapp_service._get_conversation(sender_phone)
                            if l_reply and l_step != "ALREADY_PROCESSED":
                                await whatsapp_service.send_whatsapp_message(
                                    sender_phone, l_reply, interactive_options=l_opts, lang=conv.get("language", "en")
                                )
                            continue
                    
                    if body or media_url:
                        # Process through State Machine
                        reply_text, step, data, tid, opts = await whatsapp_service.process_incoming_message(
                            phone_number=sender_phone,
                            message_body=body,
                            media_url=media_url,
                            wamid=wamid
                        )
                        conv = whatsapp_service._get_conversation(sender_phone)
                        # Send reply back to citizen on WhatsApp (with interactive buttons/list when applicable)
                        if reply_text and step != "ALREADY_PROCESSED":
                            await whatsapp_service.send_whatsapp_message(
                                sender_phone, reply_text, interactive_options=opts, lang=conv.get("language", "en")
                            )

        return {"status": "success"}
    except Exception as e:
        logger.error(f"Error processing WhatsApp webhook: {e}")
        return {"status": "error", "message": str(e)}


@router.post("/simulate", response_model=WhatsAppSimulationResponse)
async def simulate_whatsapp_chat(req: WhatsAppSimulationRequest):
    """
    Interactive Multilingual WhatsApp Chatbot Simulator (English & Kannada).
    Supports text, interactive buttons/lists, and built-in GPS location sharing.
    """
    if req.latitude is not None and req.longitude is not None:
        reply, step, data, tid, opts = await whatsapp_service.process_location_message(
            phone_number=req.phone_number,
            latitude=req.latitude,
            longitude=req.longitude,
            location_name=req.location_name,
            location_address=req.location_address,
        )
    else:
        reply, step, data, tid, opts = await whatsapp_service.process_incoming_message(
            phone_number=req.phone_number,
            message_body=req.message_text,
            media_url=req.media_url,
            language_override=req.language if req.language in ("en", "kn") else None,
        )
    conv = whatsapp_service._get_conversation(req.phone_number)

    return WhatsAppSimulationResponse(
        phone_number=req.phone_number,
        bot_reply=reply,
        current_step=step,
        collected_data=data,
        complaint_created=bool(tid is not None),
        tracking_id=tid,
        language=conv.get("language", "en"),
        interactive_options=opts,
        allow_location_share=(step in ("SHARE_GPS_LOCATION", "ENTER_LOCATION")),
    )


@router.post("/simulate-voice", response_model=WhatsAppSimulationResponse)
async def simulate_whatsapp_voice(
    file: UploadFile = File(...),
    phone_number: str = Form("+919845123456"),
    language_hint: str = Form("auto"),
):
    """
    Simulates sending a Kannada or English voice note on WhatsApp.
    Converts speech to text, saves it into description (preserving original transcript),
    and proceeds through Location (optional GPS + address/ward/pincode) and Name.
    """
    audio_bytes = await file.read()
    reply, step, data, tid, det_lang, orig_t, eng_t, opts = await whatsapp_service.process_voice_message(
        phone_number=phone_number,
        audio_bytes=audio_bytes,
        mime_type=file.content_type,
        filename=file.filename,
        language_hint=language_hint,
    )
    return WhatsAppSimulationResponse(
        phone_number=phone_number,
        bot_reply=reply,
        current_step=step,
        collected_data=data,
        complaint_created=bool(tid is not None),
        tracking_id=tid,
        language=det_lang,
        transcript=orig_t,
        english_translation=eng_t,
        interactive_options=opts,
        allow_location_share=(step in ("SHARE_GPS_LOCATION", "ENTER_LOCATION")),
    )


@router.get("/conversations")
def get_whatsapp_conversations():
    """
    Returns active WhatsApp conversation sessions and states.
    """
    store = get_demo_store()
    return list(store["whatsapp_conversations"].values())


@router.get("/messages")
def get_whatsapp_messages():
    """
    Returns WhatsApp incoming and outgoing message audit trail.
    """
    store = get_demo_store()
    return store["whatsapp_messages"]


@router.get("/crm-overview")
def get_whatsapp_crm_overview():
    """
    Returns complete WhatsApp CRM analytics and session data for the WhatsApp CRM Manager dashboard.
    """
    from backend.app.services.complaint_service import complaint_service
    store = get_demo_store()
    convs = list(store["whatsapp_conversations"].values())
    msgs = store["whatsapp_messages"]
    wa_complaints = complaint_service.get_complaints(source="whatsapp")

    # If no demo conversations yet, provide realistic telemetry
    if not convs:
        convs = [
            {
                "phone_number": "+919845234567",
                "current_step": "COMPLETED",
                "last_interaction_at": "2026-11-22T14:32:00",
                "collected_data": {
                    "citizen_name": "Lakshmi Devi",
                    "category": "Water supply",
                    "description": "Main pipeline burst near community hall. Water flooding street.",
                    "village_name": "Kallugopahalli",
                    "ward_number": "Ward 1",
                    "address": "Near Community Center",
                    "tracking_id": "GS-2026-1002"
                }
            },
            {
                "phone_number": "+919845998877",
                "current_step": "AWAITING_LOCATION",
                "last_interaction_at": "2026-11-22T15:10:00",
                "collected_data": {
                    "citizen_name": "Gowramma",
                    "category": "Garbage collection",
                    "description": "Garbage not picked up near dairy circle for past 4 days."
                }
            },
            {
                "phone_number": "+919845665544",
                "current_step": "AWAITING_CATEGORY",
                "last_interaction_at": "2026-11-22T16:05:00",
                "collected_data": {
                    "citizen_name": "Manjunath"
                }
            }
        ]

    total_sessions = len(convs)
    completed_sessions = sum(1 for c in convs if c.get("current_step") == "COMPLETED")
    in_progress = total_sessions - completed_sessions
    completion_rate = round((completed_sessions / total_sessions * 100), 1) if total_sessions > 0 else 0.0

    return {
        "total_sessions": total_sessions,
        "completed_grievances": completed_sessions,
        "in_progress_sessions": in_progress,
        "completion_rate_percent": completion_rate,
        "conversations": convs,
        "recent_messages": msgs[-30:] if msgs else [],
        "whatsapp_complaints": wa_complaints
    }
