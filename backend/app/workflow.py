from datetime import date, datetime, timedelta, timezone
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import DatabaseSession, current_user
from app.models import Complaint, ComplaintUpdate, Department, ReportCategory, ResolutionPhoto, User
from app.photos import normalize_photo
from app.notifications import notify
from app.schemas import (
    AssignComplaint, ChangeStatus, DepartmentCreate, DepartmentDetail, DepartmentSla, StaffDepartment, StaffOption,
    WorkItem, TriageDecision, InternalNote, StatusUpdate, DepartmentArea, CategoryCreate,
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


@router.get("/categories", response_model=list[str])
def list_categories(user: SignedIn, session: DatabaseSession):
    return list(session.scalars(select(ReportCategory.name).order_by(ReportCategory.name)))


@router.post("/admin/categories", response_model=CategoryCreate, status_code=201)
def add_category(payload: CategoryCreate, user: Admin, session: DatabaseSession):
    category = ReportCategory(name=payload.name)
    session.add(category)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, "Category already exists") from None
    return payload


def ordered_reports():
    return select(Complaint).order_by(Complaint.created_at.desc(), Complaint.id.desc())


def record_status(complaint: Complaint, actor: User, status: str, note: str, session: Session) -> None:
    session.add(ComplaintUpdate(
        complaint_id=complaint.id, actor_id=actor.id,
        old_status=complaint.status, new_status=status, note=note,
        created_at=func.clock_timestamp(),
    ))
    complaint.status = status
    notify(session, complaint.user_id, complaint, f"{complaint.title}: {note}" if status == "assigned"
           else f"{complaint.title} is now {status.replace('_', ' ')}.")
    if actor.role == "admin" and status != "assigned" and complaint.assigned_staff_id:
        notify(session, complaint.assigned_staff_id, complaint, f"{complaint.title} is now {status.replace('_', ' ')}.")


@router.get("/admin/complaints", response_model=list[WorkItem])
def admin_reports(
    user: Admin, session: DatabaseSession, limit: Limit = 20, offset: Offset = 0, overdue: bool = False,
    q: Annotated[str, Query(max_length=100)] = "",
    status: Literal["submitted", "assigned", "in_progress", "resolved"] | None = None,
    category: Annotated[str, Query(max_length=60)] | None = None,
    priority: Literal["low", "medium", "high", "urgent"] | None = None,
    department_id: UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    latitude: Annotated[float, Query(ge=-90, le=90)] | None = None,
    longitude: Annotated[float, Query(ge=-180, le=180)] | None = None,
):
    statement = ordered_reports()
    if q.strip():
        statement = statement.where(or_(Complaint.title.icontains(q.strip(), autoescape=True),
                                        Complaint.description.icontains(q.strip(), autoescape=True)))
    for column, value in ((Complaint.status, status), (Complaint.category, category),
                          (Complaint.priority, priority), (Complaint.department_id, department_id)):
        if value is not None:
            statement = statement.where(column == value)
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, "Start date must precede end date")
    if date_from:
        statement = statement.where(Complaint.created_at >= datetime.combine(date_from, datetime.min.time(), timezone.utc))
    if date_to:
        statement = statement.where(Complaint.created_at <= datetime.combine(date_to, datetime.max.time(), timezone.utc))
    if latitude is not None and longitude is not None:
        statement = statement.where(Complaint.latitude.between(latitude - .01, latitude + .01),
                                    Complaint.longitude.between(longitude - .01, longitude + .01))
    elif latitude is not None or longitude is not None:
        raise HTTPException(422, "Enter both location coordinates")
    if overdue:
        statement = statement.where(
            Complaint.status != "resolved",
            Complaint.resolution_due_at <= func.now(),
        )
    return list(session.scalars(statement.limit(limit).offset(offset)))


@router.patch("/admin/complaints/{complaint_id}/status", response_model=WorkItem)
def admin_change_status(complaint_id: UUID, payload: ChangeStatus, user: Admin, session: DatabaseSession):
    return save_task_update(complaint_id, payload, user, session)


@router.patch("/admin/complaints/{complaint_id}/triage", response_model=WorkItem)
def approve_triage(complaint_id: UUID, payload: TriageDecision, user: Admin, session: DatabaseSession):
    complaint = session.get(Complaint, complaint_id, with_for_update=True)
    if complaint is None:
        raise HTTPException(404, "Complaint not found")
    if payload.category != complaint.category and session.get(ReportCategory, payload.category) is None:
        raise HTTPException(422, "Choose a category from the catalog")
    if complaint.category != payload.category or complaint.priority != payload.priority:
        note = f"Category {complaint.category} → {payload.category}; priority {complaint.priority or 'unset'} → {payload.priority}."
        complaint.category = payload.category
        complaint.priority = payload.priority
        session.add(ComplaintUpdate(complaint_id=complaint.id, actor_id=user.id,
                                    old_status=complaint.status, new_status=complaint.status, note=note,
                                    visibility="public", created_at=func.clock_timestamp()))
        notify(session, complaint.user_id, complaint, f"Triage updated: {complaint.title}")
        session.commit()
        session.refresh(complaint)
    return complaint


@router.post("/admin/complaints/{complaint_id}/notes", response_model=StatusUpdate, status_code=201)
def add_internal_note(complaint_id: UUID, payload: InternalNote, user: Admin, session: DatabaseSession):
    complaint = session.get(Complaint, complaint_id, with_for_update=True)
    if complaint is None:
        raise HTTPException(404, "Complaint not found")
    note = ComplaintUpdate(complaint_id=complaint.id, actor_id=user.id, old_status=complaint.status,
                           new_status=complaint.status, note=payload.note, visibility="internal")
    session.add(note)
    session.commit()
    session.refresh(note)
    return note


@router.get("/admin/complaints/{complaint_id}/audit", response_model=list[StatusUpdate])
def audit_history(complaint_id: UUID, user: Admin, session: DatabaseSession):
    if session.get(Complaint, complaint_id) is None:
        raise HTTPException(404, "Complaint not found")
    return list(session.scalars(select(ComplaintUpdate).where(ComplaintUpdate.complaint_id == complaint_id)
                                .order_by(ComplaintUpdate.created_at, ComplaintUpdate.id)))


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


@router.patch("/admin/departments/{department_id}/area", response_model=DepartmentDetail)
def update_department_area(department_id: UUID, payload: DepartmentArea, user: Admin, session: DatabaseSession):
    department = session.get(Department, department_id)
    if department is None:
        raise HTTPException(404, "Department not found")
    if payload.min_latitude > payload.max_latitude or payload.min_longitude > payload.max_longitude:
        raise HTTPException(422, "Minimum coordinates must be below maximum coordinates")
    for field, value in payload.model_dump().items():
        setattr(department, field, value)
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
        previous_staff_id = complaint.assigned_staff_id
        complaint.assigned_staff_id = staff.id
        complaint.department_id = department_id
        if complaint.resolution_due_at is None and department_id is not None:
            sla_hours = session.scalar(select(Department.sla_hours).where(Department.id == department_id))
            if sla_hours is not None:
                complaint.resolution_due_at = session.scalar(select(func.clock_timestamp())) + timedelta(hours=sla_hours)
        note = "Report assigned to staff." if complaint.status == "submitted" else "Report reassigned to staff."
        record_status(complaint, user, "assigned", note, session)
        notify(session, staff.id, complaint, f"Task assigned to you: {complaint.title}")
        if previous_staff_id is not None and previous_staff_id != staff.id:
            notify(session, previous_staff_id, complaint, "One of your assigned tasks was reassigned.")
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
    statement = select(Complaint).where(Complaint.id == complaint_id)
    if user.role == "staff":
        statement = statement.where(Complaint.assigned_staff_id == user.id)
    complaint = session.scalar(statement.with_for_update())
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
