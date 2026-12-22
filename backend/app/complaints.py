from io import BytesIO
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
import av
from pydantic import ValidationError
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.auth import DatabaseSession, current_user
from app.models import Complaint, ComplaintPhoto, ComplaintUpdate, ComplaintVideo, ResolutionPhoto, User
from app.photos import normalize_photo
from app.notifications import notify
from app.jobs import queue_analysis
from app.schemas import ComplaintCreate, ComplaintDetail, ComplaintOverview, InternalNote, StatusUpdate
from app.insights import report_scope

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
    video: tuple[str, bytes] | None = None,
) -> Complaint:
    complaint = Complaint(user_id=user.id, **payload.model_dump())
    session.add(complaint)
    session.flush()
    queue_analysis(session, complaint.id)
    if photo is not None:
        session.add(ComplaintPhoto(complaint_id=complaint.id, content=photo))
    if video is not None:
        session.add(ComplaintVideo(complaint_id=complaint.id, media_type=video[0], content=video[1]))
    for admin_id in session.scalars(select(User.id).where(User.role == "admin")):
        notify(session, admin_id, complaint, f"New report submitted: {complaint.title}")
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


@router.post("/with-media", response_model=ComplaintDetail, status_code=201)
def create_complaint_with_media(
    report: Annotated[str, Form()], user: Citizen, session: DatabaseSession,
    photo: Annotated[UploadFile | None, File()] = None,
    video: Annotated[UploadFile | None, File()] = None,
):
    try:
        payload = ComplaintCreate.model_validate_json(report)
    except ValidationError:
        raise HTTPException(422, "Check the report details before submitting") from None
    attachment = None
    if video:
        content = video.file.read(5 * 1024 * 1024 + 1)
        if len(content) > 5 * 1024 * 1024:
            raise HTTPException(413, "Video must be 5 MB or smaller")
        if photo and photo.size is not None and photo.size + len(content) > 8 * 1024 * 1024:
            raise HTTPException(413, "Combined media must be 8 MB or smaller")
        if len(content) >= 12 and content[4:8] == b"ftyp":
            media_type = "video/mp4"
        elif content.startswith(b"\x1a\x45\xdf\xa3"):
            media_type = "video/webm"
        else:
            raise HTTPException(415, "Upload an MP4 or WebM video")
        try:
            with av.open(BytesIO(content)) as container:
                stream = next(iter(container.streams.video), None)
                if stream is None or stream.codec_context.width * stream.codec_context.height > 25_000_000:
                    raise HTTPException(415, "Video must contain a supported video stream")
                if next(container.decode(stream), None) is None:
                    raise HTTPException(415, "Video contains no playable frames")
        except av.FFmpegError:
            raise HTTPException(415, "Upload a valid MP4 or WebM video") from None
        attachment = (media_type, content)
    return save_complaint(payload, user, session, normalize_photo(photo) if photo else None, attachment)


@router.get("/{complaint_id}/video", response_class=Response)
def get_complaint_video(complaint_id: UUID, user: Annotated[User, Depends(current_user)], session: DatabaseSession):
    statement = select(ComplaintVideo).join(Complaint).where(Complaint.id == complaint_id)
    if user.role == "citizen":
        statement = statement.where(Complaint.user_id == user.id)
    elif user.role == "staff":
        statement = statement.where(Complaint.assigned_staff_id == user.id)
    elif user.role != "admin":
        raise HTTPException(404, "Video not found")
    video = session.scalar(statement)
    if video is None:
        raise HTTPException(404, "Video not found")
    return Response(video.content, media_type=video.media_type,
                    headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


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


@router.get("/overview", response_model=ComplaintOverview)
def complaint_overview(
    user: Annotated[User, Depends(current_user)], session: DatabaseSession,
):
    if user.role == "citizen":
        scope = (Complaint.user_id == user.id,)
    elif user.role == "staff":
        scope = (Complaint.assigned_staff_id == user.id,)
    elif user.role == "admin":
        scope = ()
    else:
        raise HTTPException(403, "Access denied")

    statuses = {}
    categories = {}
    for status, category, count in session.execute(
        select(Complaint.status, Complaint.category, func.count())
        .where(*scope).group_by(Complaint.status, Complaint.category)
    ):
        statuses[status] = statuses.get(status, 0) + count
        categories[category] = categories.get(category, 0) + count
    overdue = session.scalar(select(func.count()).select_from(Complaint).where(
        *scope, Complaint.status != "resolved", Complaint.resolution_due_at <= func.now(),
    ))
    urgent = session.scalar(select(func.count()).select_from(Complaint).where(
        *scope, Complaint.priority == "urgent", Complaint.status != "resolved"))
    recent = session.execute(
        select(Complaint.id, Complaint.title, Complaint.category, Complaint.status, Complaint.created_at)
        .where(*scope).order_by(Complaint.created_at.desc(), Complaint.id.desc()).limit(5)
    ).mappings().all()
    return {"statuses": statuses, "categories": categories, "overdue": overdue, "urgent": urgent, "recent": recent}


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
    complaint_id: UUID, user: Annotated[User, Depends(current_user)], session: DatabaseSession
) -> list[ComplaintUpdate]:
    if session.scalar(select(Complaint.id).where(Complaint.id == complaint_id, *report_scope(user))) is None:
        raise HTTPException(404, "Complaint not found")
    return list(session.scalars(
        select(ComplaintUpdate)
        .where(ComplaintUpdate.complaint_id == complaint_id, ComplaintUpdate.visibility == "public")
        .order_by(ComplaintUpdate.created_at, ComplaintUpdate.id)
    ))


@router.post("/{complaint_id}/follow-up", response_model=StatusUpdate, status_code=201)
def add_follow_up(complaint_id: UUID, payload: InternalNote, user: Citizen, session: DatabaseSession):
    complaint = session.scalar(select(Complaint).where(
        Complaint.id == complaint_id, Complaint.user_id == user.id).with_for_update())
    if complaint is None:
        raise HTTPException(404, "Complaint not found")
    if complaint.status == "resolved":
        raise HTTPException(409, "Resolved reports cannot receive follow-up notes")
    note = ComplaintUpdate(complaint_id=complaint.id, actor_id=user.id, old_status=complaint.status,
                           new_status=complaint.status, note=payload.note, visibility="public")
    session.add(note)
    recipients = set(session.scalars(select(User.id).where(User.role == "admin")))
    if complaint.assigned_staff_id:
        recipients.add(complaint.assigned_staff_id)
    for recipient in recipients:
        notify(session, recipient, complaint, f"Citizen follow-up: {complaint.title}")
    session.commit()
    session.refresh(note)
    return note
