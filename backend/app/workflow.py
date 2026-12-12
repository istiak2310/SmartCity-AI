from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import DatabaseSession, current_user
from app.models import Complaint, ComplaintUpdate, User
from app.schemas import AssignComplaint, ChangeStatus, StaffOption, WorkItem

router = APIRouter(tags=["report workflow"])
SignedIn = Annotated[User, Depends(current_user)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]
TRANSITIONS = {"assigned": "in_progress", "in_progress": "resolved"}


def admin_user(user: SignedIn) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Administrator account required")
    return user


def staff_user(user: SignedIn) -> User:
    if user.role != "staff":
        raise HTTPException(403, "Staff account required")
    return user


Admin = Annotated[User, Depends(admin_user)]
Staff = Annotated[User, Depends(staff_user)]


def ordered_reports():
    return select(Complaint).order_by(Complaint.created_at.desc(), Complaint.id.desc())


def record_status(complaint: Complaint, actor: User, status: str, note: str, session: Session) -> None:
    session.add(ComplaintUpdate(
        complaint_id=complaint.id, actor_id=actor.id,
        old_status=complaint.status, new_status=status, note=note,
        created_at=func.clock_timestamp(),
    ))
    complaint.status = status


@router.get("/admin/complaints", response_model=list[WorkItem])
def admin_reports(user: Admin, session: DatabaseSession, limit: Limit = 20, offset: Offset = 0):
    return list(session.scalars(ordered_reports().limit(limit).offset(offset)))


@router.get("/admin/staff", response_model=list[StaffOption])
def staff_options(user: Admin, session: DatabaseSession):
    return list(session.scalars(select(User).where(User.role == "staff").order_by(User.full_name, User.id)))


@router.patch("/admin/complaints/{complaint_id}/assign", response_model=WorkItem)
def assign_report(complaint_id: UUID, payload: AssignComplaint, user: Admin, session: DatabaseSession):
    complaint = session.get(Complaint, complaint_id, with_for_update=True)
    if complaint is None:
        raise HTTPException(404, "Complaint not found")
    if complaint.status not in {"submitted", "assigned"}:
        raise HTTPException(409, "Only submitted or assigned reports can be assigned")
    staff = session.get(User, payload.staff_id)
    if staff is None or staff.role != "staff":
        raise HTTPException(422, "Select a staff account")
    if complaint.assigned_staff_id != staff.id:
        complaint.assigned_staff_id = staff.id
        note = "Report assigned to staff." if complaint.status == "submitted" else "Report reassigned to staff."
        record_status(complaint, user, "assigned", note, session)
        session.commit()
        session.refresh(complaint)
    return complaint


@router.get("/staff/tasks", response_model=list[WorkItem])
def staff_tasks(user: Staff, session: DatabaseSession, limit: Limit = 20, offset: Offset = 0):
    statement = ordered_reports().where(Complaint.assigned_staff_id == user.id)
    return list(session.scalars(statement.limit(limit).offset(offset)))


@router.patch("/staff/tasks/{complaint_id}/status", response_model=WorkItem)
def update_task(complaint_id: UUID, payload: ChangeStatus, user: Staff, session: DatabaseSession):
    complaint = session.scalar(
        select(Complaint)
        .where(Complaint.id == complaint_id, Complaint.assigned_staff_id == user.id)
        .with_for_update()
    )
    if complaint is None:
        raise HTTPException(404, "Task not found")
    if TRANSITIONS.get(complaint.status) != payload.status:
        raise HTTPException(409, "This status change is not allowed")
    record_status(complaint, user, payload.status, payload.note, session)
    session.commit()
    session.refresh(complaint)
    return complaint
