from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select

from app.auth import DatabaseSession, current_user
from app.models import Complaint, ComplaintUpdate, User
from app.schemas import ComplaintCreate, ComplaintDetail, StatusUpdate

router = APIRouter(prefix="/complaints", tags=["complaints"])


def citizen_user(user: Annotated[User, Depends(current_user)]) -> User:
    if user.role != "citizen":
        raise HTTPException(403, "Citizen account required")
    return user


Citizen = Annotated[User, Depends(citizen_user)]


@router.post("", response_model=ComplaintDetail, status_code=201)
def create_complaint(payload: ComplaintCreate, user: Citizen, session: DatabaseSession) -> Complaint:
    complaint = Complaint(user_id=user.id, **payload.model_dump())
    session.add(complaint)
    session.commit()
    session.refresh(complaint)
    return complaint


@router.get("/my", response_model=list[ComplaintDetail])
def list_complaints(
    user: Citizen,
    session: DatabaseSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[Complaint]:
    statement = (
        select(Complaint)
        .where(Complaint.user_id == user.id)
        .order_by(Complaint.created_at.desc(), Complaint.id.desc())
        .limit(limit)
        .offset(offset)
    )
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
