from datetime import timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import DatabaseSession, current_user
from app.models import Complaint, ComplaintUpdate, Department, ResolutionPhoto, User
from app.photos import normalize_photo
from app.schemas import (
    AssignComplaint, ChangeStatus, DepartmentCreate, DepartmentDetail, DepartmentSla, StaffDepartment, StaffOption,
    WorkItem,
)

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
def admin_reports(
    user: Admin, session: DatabaseSession, limit: Limit = 20, offset: Offset = 0, overdue: bool = False,
):
    statement = ordered_reports()
    if overdue:
        statement = statement.where(
            Complaint.status != "resolved",
            Complaint.resolution_due_at <= func.now(),
        )
    return list(session.scalars(statement.limit(limit).offset(offset)))


@router.get("/admin/staff", response_model=list[StaffOption])
def staff_options(user: Admin, session: DatabaseSession):
    return list(session.scalars(select(User).where(User.role == "staff").order_by(User.full_name, User.id)))


@router.get("/admin/departments", response_model=list[DepartmentDetail])
def list_departments(user: Admin, session: DatabaseSession):
    return list(session.scalars(select(Department).order_by(func.lower(Department.name))))


@router.post("/admin/departments", response_model=DepartmentDetail, status_code=201)
def create_department(payload: DepartmentCreate, user: Admin, session: DatabaseSession):
    department = Department(name=payload.name)
    session.add(department)
    try:
        session.commit()
    except IntegrityError as error:
        if getattr(getattr(error.orig, "diag", None), "constraint_name", None) == "uq_departments_lower_name":
            session.rollback()
            raise HTTPException(409, "A department with that name already exists") from None
        raise
    session.refresh(department)
    return department


@router.patch("/admin/staff/{staff_id}/department", response_model=StaffOption)
def set_staff_department(staff_id: UUID, payload: StaffDepartment, user: Admin, session: DatabaseSession):
    staff = session.get(User, staff_id, with_for_update=True)
    if staff is None or staff.role != "staff":
        raise HTTPException(404, "Staff account not found")
    if payload.department_id is not None and session.get(Department, payload.department_id) is None:
        raise HTTPException(404, "Department not found")
    staff.department_id = payload.department_id
    session.commit()
    session.refresh(staff)
    return staff


@router.patch("/admin/departments/{department_id}/sla", response_model=DepartmentDetail)
def update_department_sla(department_id: UUID, payload: DepartmentSla, user: Admin, session: DatabaseSession):
    department = session.get(Department, department_id)
    if department is None:
        raise HTTPException(404, "Department not found")
    department.sla_hours = payload.sla_hours
    session.commit()
    session.refresh(department)
    return department


@router.patch("/admin/complaints/{complaint_id}/assign", response_model=WorkItem)
def assign_report(complaint_id: UUID, payload: AssignComplaint, user: Admin, session: DatabaseSession):
    complaint = session.get(Complaint, complaint_id, with_for_update=True)
    if complaint is None:
        raise HTTPException(404, "Complaint not found")
    if complaint.status not in {"submitted", "assigned"}:
        raise HTTPException(409, "Only submitted or assigned reports can be assigned")
    staff = session.get(User, payload.staff_id, with_for_update=True)
    if staff is None or staff.role != "staff":
        raise HTTPException(422, "Select a staff account")
    department_id = payload.department_id or complaint.department_id or staff.department_id
    if department_id != staff.department_id:
        raise HTTPException(422, "Select a staff member in the report's department")
    if complaint.assigned_staff_id != staff.id or complaint.department_id != department_id:
        complaint.assigned_staff_id = staff.id
        complaint.department_id = department_id
        if complaint.resolution_due_at is None and department_id is not None:
            sla_hours = session.scalar(select(Department.sla_hours).where(Department.id == department_id))
            if sla_hours is not None:
                complaint.resolution_due_at = session.scalar(select(func.clock_timestamp())) + timedelta(hours=sla_hours)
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
    return save_task_update(complaint_id, payload, user, session)


@router.patch("/staff/tasks/{complaint_id}/resolve-with-photo", response_model=WorkItem)
def resolve_with_photo(
    complaint_id: UUID, note: Annotated[str, Form(min_length=1, max_length=1000)],
    photo: Annotated[UploadFile, File()], user: Staff, session: DatabaseSession,
):
    if not note.strip():
        raise HTTPException(422, "Enter a public resolution note")
    payload = ChangeStatus(status="resolved", note=note)
    return save_task_update(complaint_id, payload, user, session, photo)


def save_task_update(
    complaint_id: UUID, payload: ChangeStatus, user: User, session: Session, photo: UploadFile | None = None,
) -> Complaint:
    complaint = session.scalar(
        select(Complaint)
        .where(Complaint.id == complaint_id, Complaint.assigned_staff_id == user.id)
        .with_for_update()
    )
    if complaint is None:
        raise HTTPException(404, "Task not found")
    if TRANSITIONS.get(complaint.status) != payload.status:
        raise HTTPException(409, "This status change is not allowed")
    if photo is not None:
        session.add(ResolutionPhoto(complaint_id=complaint.id, content=normalize_photo(photo)))
    record_status(complaint, user, payload.status, payload.note, session)
    session.commit()
    session.refresh(complaint)
    return complaint
