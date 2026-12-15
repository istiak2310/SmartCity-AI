from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from pydantic import ValidationError
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.auth import DatabaseSession, current_user
from app.models import Complaint, ComplaintPhoto, ComplaintUpdate, ResolutionPhoto, User
from app.photos import normalize_photo
from app.schemas import ComplaintCreate, ComplaintDetail, StatusUpdate

router = APIRouter(prefix="/complaints", tags=["complaints"])


def citizen_user(user: Annotated[User, Depends(current_user)]) -> User:
    if user.role != "citizen":
        raise HTTPException(403, "Citizen account required")
    return user


Citizen = Annotated[User, Depends(citizen_user)]


@router.post("", response_model=ComplaintDetail, status_code=201)
def create_complaint(payload: ComplaintCreate, user: Citizen, session: DatabaseSession) -> Complaint:
    return save_complaint(payload, user, session)


def save_complaint(
    payload: ComplaintCreate, user: User, session: Session, photo: bytes | None = None,
) -> Complaint:
    complaint = Complaint(user_id=user.id, **payload.model_dump())
    session.add(complaint)
    if photo is not None:
        session.flush()
        session.add(ComplaintPhoto(complaint_id=complaint.id, content=photo))
    session.commit()
    session.refresh(complaint)
    return complaint


@router.post("/with-photo", response_model=ComplaintDetail, status_code=201)
def create_complaint_with_photo(
    report: Annotated[str, Form()],
    photo: Annotated[UploadFile, File()],
    user: Citizen,
    session: DatabaseSession,
) -> Complaint:
    try:
        payload = ComplaintCreate.model_validate_json(report)
    except ValidationError:
        raise HTTPException(422, "Check the report details before submitting") from None
    return save_complaint(payload, user, session, normalize_photo(photo))


@router.get("/{complaint_id}/photo", response_class=Response, responses={
    200: {"content": {"image/jpeg": {}}},
})
def get_complaint_photo(
    complaint_id: UUID,
    user: Annotated[User, Depends(current_user)],
    session: DatabaseSession,
    kind: Literal["original", "resolution"] = "original",
) -> Response:
    photo = ResolutionPhoto if kind == "resolution" else ComplaintPhoto
    statement = (
        select(photo.content)
        .join(Complaint, Complaint.id == photo.complaint_id)
        .where(Complaint.id == complaint_id)
    )
    if user.role == "citizen":
        statement = statement.where(Complaint.user_id == user.id)
    elif user.role == "staff":
        statement = statement.where(Complaint.assigned_staff_id == user.id)
    elif user.role != "admin":
        raise HTTPException(404, "Photo not found")
    content = session.scalar(statement)
    if content is None:
        raise HTTPException(404, "Photo not found")
    return Response(content, media_type="image/jpeg", headers={
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
    })


@router.get("/my", response_model=list[ComplaintDetail])
def list_complaints(
    user: Citizen,
    session: DatabaseSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    q: Annotated[str, Query(max_length=100)] = "",
    status: Literal["submitted", "assigned", "in_progress", "resolved"] | None = None,
    category: Annotated[str | None, Query(max_length=60)] = None,
    sort: Literal["newest", "oldest"] = "newest",
) -> list[Complaint]:
    statement = select(Complaint).where(Complaint.user_id == user.id)
    if term := q.strip():
        statement = statement.where(or_(
            Complaint.title.icontains(term, autoescape=True),
            Complaint.description.icontains(term, autoescape=True),
        ))
    if status:
        statement = statement.where(Complaint.status == status)
    if category:
        statement = statement.where(Complaint.category == category)
    order = (Complaint.created_at, Complaint.id)
    if sort == "newest":
        order = (Complaint.created_at.desc(), Complaint.id.desc())
    statement = statement.order_by(*order).limit(limit).offset(offset)
    return list(session.scalars(statement))


@router.get("/{complaint_id}", response_model=ComplaintDetail)
def get_complaint(complaint_id: UUID, user: Citizen, session: DatabaseSession) -> Complaint:
    complaint = session.scalar(
        select(Complaint).where(Complaint.id == complaint_id, Complaint.user_id == user.id)
    )
    if complaint is None:
        raise HTTPException(404, "Complaint not found")
    return complaint


@router.get("/{complaint_id}/history", response_model=list[StatusUpdate])
def get_complaint_history(
    complaint_id: UUID, user: Citizen, session: DatabaseSession
) -> list[ComplaintUpdate]:
    get_complaint(complaint_id, user, session)
    return list(session.scalars(
        select(ComplaintUpdate)
        .where(ComplaintUpdate.complaint_id == complaint_id)
        .order_by(ComplaintUpdate.created_at, ComplaintUpdate.id)
    ))
