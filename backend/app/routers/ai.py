"""
AI Classification & Multilingual Speech Transcription API Router
"""
from typing import Optional
from pydantic import BaseModel, Field
from fastapi import APIRouter, UploadFile, File, Form, HTTPException
from backend.app.services.gemini_service import classify_complaint_ai
from backend.app.services.speech_service import transcribe_and_process_audio
from backend.app.models.complaint import AISuggestion

router = APIRouter(prefix="/api/ai", tags=["AI Classification"])


class AIClassificationRequest(BaseModel):
    description: str = Field(..., min_length=5, description="Complaint text to analyze")
    category: str = Field("Other public issues", description="Citizen selected category")


class AudioTranscriptionResponse(BaseModel):
    success: bool
    original_transcript: str = ""
    english_translation: str = ""
    detected_language: str = "en"
    provider: str = "gemini-audio"
    extracted_category: Optional[str] = None
    extracted_priority: Optional[str] = None
    extracted_department: Optional[str] = None
    extracted_summary: Optional[str] = None
    village_name: Optional[str] = None
    ward_number: Optional[str] = None
    address: Optional[str] = None
    citizen_name: Optional[str] = None
    fallback_required: Optional[bool] = False
    message: Optional[str] = None


@router.post("/classify", response_model=AISuggestion)
async def test_ai_classification(req: AIClassificationRequest):
    """
    Test Google Gemini classification on any grievance text (Kannada or English).
    Returns category, priority, responsible department and summary.
    """
    res = await classify_complaint_ai(req.description, req.category)
    return AISuggestion(**res)


@router.post("/transcribe", response_model=AudioTranscriptionResponse)
async def transcribe_voice_complaint(
    file: UploadFile = File(...),
    language_hint: str = Form("auto"),
    extract_complaint: bool = Form(False),
):
    """
    Transcribes Kannada or English voice recordings into text, translates Kannada
    to English while preserving the original transcript, and optionally extracts
    structured complaint fields.
    """
    if not file:
        raise HTTPException(status_code=400, detail="No audio file provided.")
    audio_bytes = await file.read()
    if len(audio_bytes) > 15 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Audio file exceeds 15MB limit.")

    result = await transcribe_and_process_audio(
        audio_bytes=audio_bytes,
        mime_type=file.content_type,
        filename=file.filename,
        language_hint=language_hint,
        extract_complaint=extract_complaint,
    )
    return AudioTranscriptionResponse(**result)
