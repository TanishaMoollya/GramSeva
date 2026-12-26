"""
Complaint and Grievance Management API Router
"""
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, HTTPException, Query, status, Depends

from backend.app.dependencies import get_optional_admin, get_current_citizen
from backend.app.models.complaint import (
    ComplaintCreate,
    ComplaintResponse,
    StatusUpdateRequest,
    AssignmentRequest,
    AIOverrideRequest,
    AttachmentItem,
    DuplicateCheckRequest,
    DuplicateCheckResponse,
)
from backend.app.services.complaint_service import complaint_service
from backend.app.services.duplicate_service import duplicate_service

router = APIRouter(prefix="/api/complaints", tags=["Complaints"])


@router.post("/check-duplicate", response_model=DuplicateCheckResponse)
def check_duplicate_complaint(req: DuplicateCheckRequest):
    """
    Checks for potential duplicate active grievances before creating a new complaint.
    Uses category matching, TF-IDF cosine text similarity, and Haversine distance.
    Never exposes citizen PII (name/phone) in matches.
    """
    return duplicate_service.check_duplicate(
        category=req.category,
        description=req.description,
        original_description=req.original_description,
        latitude=req.latitude,
        longitude=req.longitude,
        village_name=req.village_name,
        ward_number=req.ward_number,
        address=req.address,
        pincode=req.pincode,
        exclude_tracking_id=req.exclude_tracking_id,
    )


@router.post("", response_model=ComplaintResponse, status_code=status.HTTP_201_CREATED)
async def submit_complaint(
    complaint: ComplaintCreate,
    check_duplicate: bool = Query(False, description="Optionally enforce duplicate check during direct API submission"),
    current_citizen: Dict[str, Any] = Depends(get_current_citizen),
):
    """
    Submit a citizen grievance via Web portal (Requires verified Citizen auth).
    Binds citizen_id, aligns verified citizen_name & citizen_phone server-side,
    triggers Google Gemini AI classification, and saves to Supabase.
    If check_duplicate=true and confirm_not_duplicate=false, returns HTTP 409 with potential matches.
    """
    bound_complaint = complaint.model_copy(
        update={
            "citizen_name": current_citizen["full_name"],
            "citizen_phone": current_citizen["phone"],
        }
    )

    if check_duplicate and not bound_complaint.confirm_not_duplicate:
        dup_result = duplicate_service.check_duplicate(
            category=bound_complaint.category,
            description=bound_complaint.description,
            original_description=bound_complaint.original_description,
            latitude=bound_complaint.latitude,
            longitude=bound_complaint.longitude,
            village_name=bound_complaint.village_name,
            ward_number=bound_complaint.ward_number,
            address=bound_complaint.address,
            pincode=bound_complaint.pincode,
        )
        if dup_result.get("duplicate_found"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=dup_result,
            )

    try:
        created = await complaint_service.create_complaint(
            bound_complaint,
            citizen_id=current_citizen["id"],
        )
        return created
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to submit complaint: {str(e)}"
        )


@router.get("/mine", response_model=List[ComplaintResponse])
def list_my_complaints(current_citizen: Dict[str, Any] = Depends(get_current_citizen)):
    """
    Authenticated Citizen endpoint: Returns ONLY complaints belonging to the current citizen,
    ordered newest first.
    """
    return complaint_service.get_complaints_by_citizen(current_citizen["id"])


@router.get("", response_model=List[ComplaintResponse])
def list_complaints(
    search: Optional[str] = Query(None, description="Search by ID, name, or phone"),
    category: Optional[str] = Query(None, description="Filter by category"),
    department: Optional[str] = Query(None, description="Filter by assigned department"),
    status: Optional[str] = Query(None, description="Filter by status"),
    source: Optional[str] = Query(None, description="Filter by source (web/whatsapp)"),
    priority: Optional[str] = Query(None, description="Filter by priority"),
    sort_by: str = Query("newest", description="Sort by: newest, oldest, priority"),
    current_admin: Optional[Dict[str, Any]] = Depends(get_optional_admin)
):
    """
    List, search, filter and sort grievances for the Admin CRM.
    Enforces strict Department Officer isolation: officers see ONLY their department's grievances.
    """
    # Strict Department Officer Isolation
    if current_admin and current_admin.get("role") == "department_officer":
        officer_dept = current_admin.get("department_name")
        if officer_dept:
            department = officer_dept

    return complaint_service.get_complaints(
        search=search,
        category=category,
        department=department,
        status=status,
        source=source,
        priority=priority,
        sort_by=sort_by
    )


@router.get("/track/{tracking_id}", response_model=ComplaintResponse)
def track_complaint(
    tracking_id: str,
    phone: Optional[str] = Query(None, description="Citizen registered mobile number for verification")
):
    """
    Public citizen tracking endpoint.
    Retrieves real-time status timeline, assigned department, notes and resolution proof.
    """
    try:
        complaint = complaint_service.track_complaint(tracking_id, phone)
        if not complaint:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No grievance found with Tracking ID: {tracking_id}"
            )
        return complaint
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve))


@router.get("/{complaint_id}/duplicate-check", response_model=DuplicateCheckResponse)
def check_existing_complaint_duplicate(
    complaint_id: str,
    current_admin: Optional[Dict[str, Any]] = Depends(get_optional_admin),
):
    """
    Admin & Department Officer action: Check whether an existing submitted complaint
    is a potential duplicate of another active complaint or a new separate issue.
    Excludes the complaint itself from matches.
    """
    comp = complaint_service.get_complaint_by_id(complaint_id)
    if not comp:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Complaint not found with ID {complaint_id}"
        )

    if current_admin and current_admin.get("role") == "department_officer":
        officer_dept = current_admin.get("department_name")
        if officer_dept and comp.assigned_department_name and comp.assigned_department_name != officer_dept:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied: This grievance belongs to the {comp.assigned_department_name} department."
            )

    return duplicate_service.check_duplicate(
        category=comp.category,
        description=comp.description,
        original_description=comp.original_description,
        latitude=comp.latitude,
        longitude=comp.longitude,
        village_name=comp.village_name,
        ward_number=comp.ward_number,
        address=comp.address,
        pincode=comp.pincode,
        exclude_tracking_id=comp.tracking_id,
    )


@router.get("/{complaint_id}", response_model=ComplaintResponse)
def get_complaint(complaint_id: str):
    """
    Get full grievance details including AI analysis, status history and photo proof.
    """
    comp = complaint_service.get_complaint_by_id(complaint_id)
    if not comp:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Complaint not found with ID {complaint_id}"
        )
    return comp


@router.patch("/{complaint_id}/status", response_model=ComplaintResponse)
async def update_complaint_status(
    complaint_id: str,
    req: StatusUpdateRequest,
    current_admin: Optional[Dict[str, Any]] = Depends(get_optional_admin)
):
    """
    Admin CRM action: Update status (Submitted -> Under Review -> Assigned -> In Progress -> Resolved / Rejected).
    Triggers automated WhatsApp notification to citizen if enabled.
    Department Officers are strictly restricted to updating complaints assigned to their department.
    """
    try:
        # Strict Department Officer Check
        if current_admin and current_admin.get("role") == "department_officer":
            existing = complaint_service.get_complaint_by_id(complaint_id)
            if existing:
                officer_dept = current_admin.get("department_name")
                if existing.assigned_department_name and existing.assigned_department_name != officer_dept:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail=f"Access denied: This grievance belongs to the {existing.assigned_department_name} department."
                    )

        updated = await complaint_service.update_status(complaint_id, req)
        return updated
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.patch("/{complaint_id}/assign", response_model=ComplaintResponse)
async def assign_department(
    complaint_id: str,
    req: AssignmentRequest,
    current_admin: Optional[Dict[str, Any]] = Depends(get_optional_admin),
):
    """
    Admin CRM action: Assign grievance to responsible department and field officer.
    """
    try:
        updated = await complaint_service.assign_department(complaint_id, req)
        return updated
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.patch("/{complaint_id}/ai-override", response_model=ComplaintResponse)
def override_ai_recommendation(
    complaint_id: str,
    req: AIOverrideRequest,
    current_admin: Optional[Dict[str, Any]] = Depends(get_optional_admin),
):
    """
    Admin review & override of AI classification (category, priority, department, summary).
    """
    try:
        updated = complaint_service.override_ai_suggestion(complaint_id, req)
        return updated
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(ve))
