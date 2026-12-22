from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from app.auth import DatabaseSession, current_user
from app.duplicates import find_duplicates
from app.embedding_model import ModelUnavailable
from app.models import AiAnalysis, AnalysisJob, Complaint, ComplaintPhoto, User
from app.photos import normalize_photo
from app.schemas import CategoryPrediction, ClassificationRequest, DuplicateRequest, DuplicateResults
from app.triage import classify_text
from app.vision import classify_image

router = APIRouter(prefix="/ai", tags=["AI-assisted triage"])
SignedIn = Annotated[User, Depends(current_user)]


@router.post("/classify-text", response_model=CategoryPrediction)
def classify_draft(payload: ClassificationRequest, user: SignedIn):
    return classify_text(payload.title, payload.description)


@router.get("/complaints/{complaint_id}/classification", response_model=CategoryPrediction)
def classify_complaint(complaint_id: UUID, user: SignedIn, session: DatabaseSession):
    if user.role != "admin":
        raise HTTPException(403, "Administrator account required")
    complaint = session.get(Complaint, complaint_id)
    if complaint is None:
        raise HTTPException(404, "Complaint not found")
    return classify_text(complaint.title, complaint.description)


@router.post("/classify-image", response_model=CategoryPrediction)
def classify_draft_image(photo: Annotated[UploadFile, File()], user: SignedIn):
    try:
        return classify_image(normalize_photo(photo))
    except ModelUnavailable as error:
        raise HTTPException(503, str(error)) from error


@router.get("/complaints/{complaint_id}/image-classification", response_model=CategoryPrediction)
def classify_saved_image(complaint_id: UUID, user: SignedIn, session: DatabaseSession):
    if user.role != "admin":
        raise HTTPException(403, "Administrator account required")
    photo = session.get(ComplaintPhoto, complaint_id)
    if photo is None:
        raise HTTPException(404, "Report photo not found")
    try:
        return classify_image(photo.content)
    except ModelUnavailable as error:
        raise HTTPException(503, str(error)) from error


@router.post("/check-duplicates", response_model=DuplicateResults)
def check_draft_duplicates(payload: DuplicateRequest, user: SignedIn, session: DatabaseSession):
    if user.role != "citizen":
        raise HTTPException(403, "Citizen account required")
    try:
        return find_duplicates(session, payload, owner_id=user.id)
    except ModelUnavailable as error:
        raise HTTPException(503, str(error)) from error


@router.get("/complaints/{complaint_id}/duplicates", response_model=DuplicateResults)
def check_complaint_duplicates(complaint_id: UUID, user: SignedIn, session: DatabaseSession):
    if user.role != "admin":
        raise HTTPException(403, "Administrator account required")
    complaint = session.get(Complaint, complaint_id)
    if complaint is None:
        raise HTTPException(404, "Complaint not found")
    payload = DuplicateRequest(
        title=complaint.title, description=complaint.description,
        latitude=complaint.latitude, longitude=complaint.longitude,
    )
    try:
        return find_duplicates(session, payload, exclude_id=complaint.id)
    except ModelUnavailable as error:
        raise HTTPException(503, str(error)) from error


@router.get("/complaints/{complaint_id}/analysis")
def analysis_result(complaint_id: UUID, user: SignedIn, session: DatabaseSession):
    if user.role != "admin":
        raise HTTPException(403, "Administrator account required")
    job = session.get(AnalysisJob, complaint_id)
    if job is None:
        raise HTTPException(404, "Analysis job not found")
    analysis = session.get(AiAnalysis, complaint_id)
    return {"state": job.state, "attempts": job.attempts, "error": job.last_error,
            "result": analysis.result if analysis else None}


@router.post("/complaints/{complaint_id}/analysis/retry")
def retry_analysis(complaint_id: UUID, user: SignedIn, session: DatabaseSession):
    if user.role != "admin":
        raise HTTPException(403, "Administrator account required")
    job = session.get(AnalysisJob, complaint_id, with_for_update=True)
    if job is None:
        raise HTTPException(404, "Analysis job not found")
    if job.state == "failed":
        from sqlalchemy import func, select
        job.state = "pending"
        job.attempts = 0
        job.last_error = None
        job.available_at = session.scalar(select(func.clock_timestamp()))
        session.commit()
    return {"state": job.state}
