"""Durable analysis jobs and one-time SLA escalation notifications."""

from datetime import timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AiAnalysis, AnalysisJob, Complaint, ComplaintPhoto, User
from app.notifications import notify
from app.triage import classify_text, summarize_and_prioritize
from app.vision import classify_image


def queue_analysis(session: Session, complaint_id: UUID) -> None:
    session.add(AnalysisJob(complaint_id=complaint_id))


def process_analysis(session: Session) -> bool:
    job = session.scalar(
        select(AnalysisJob).where(AnalysisJob.state == "pending", AnalysisJob.available_at <= func.now())
        .order_by(AnalysisJob.available_at, AnalysisJob.complaint_id).limit(1).with_for_update(skip_locked=True)
    )
    if job is None:
        return False
    complaint = session.get(Complaint, job.complaint_id)
    job.attempts += 1
    try:
        result = summarize_and_prioritize(complaint.title, complaint.description, complaint.category)
        result["text"] = classify_text(complaint.title, complaint.description)
        photo = session.get(ComplaintPhoto, complaint.id)
        result["image"] = classify_image(photo.content) if photo else None
        analysis = session.get(AiAnalysis, complaint.id)
        if analysis is None:
            session.add(AiAnalysis(complaint_id=complaint.id, result=result))
        else:
            analysis.result = result
            analysis.analyzed_at = session.scalar(select(func.clock_timestamp()))
        job.state = "completed"
        job.last_error = None
    except Exception:
        # Preserve the work item for retry and avoid recording report data in logs.
        job.last_error = "Analysis failed. Check local model availability."
        job.state = "failed" if job.attempts >= 5 else "pending"
        job.available_at = session.scalar(select(func.clock_timestamp())) + timedelta(seconds=30 * 2 ** (job.attempts - 1))
    return True


def escalate_overdue(session: Session) -> int:
    complaints = list(session.scalars(
        select(Complaint).where(
            Complaint.status != "resolved", Complaint.resolution_due_at <= func.now(),
            Complaint.escalated_at.is_(None),
        ).limit(100).with_for_update(skip_locked=True)
    ))
    admins = list(session.scalars(select(User.id).where(User.role == "admin"))) if complaints else []
    for complaint in complaints:
        recipients = set(admins)
        if complaint.assigned_staff_id:
            recipients.add(complaint.assigned_staff_id)
        for recipient in recipients:
            notify(session, recipient, complaint, f"Resolution deadline exceeded: {complaint.title}")
        complaint.escalated_at = session.scalar(select(func.clock_timestamp()))
    return len(complaints)
