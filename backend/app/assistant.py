"""Read-only city assistant with scoped SQL and semantic document retrieval."""

from typing import Annotated
from uuid import UUID

import numpy as np
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, StringConstraints
from sqlalchemy import Numeric, func, select

from app.auth import DatabaseSession, current_user
from app.embedding_model import ModelUnavailable, embed_texts
from app.insights import report_scope
from app.models import Complaint, Department, DepartmentDocument, DocumentChunk, User

router = APIRouter(tags=["city assistant"])
SignedIn = Annotated[User, Depends(current_user)]


class Question(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


@router.post("/admin/department-documents", status_code=201)
def upload_document(
    department_id: Annotated[UUID, Form()], title: Annotated[str, Form(min_length=1, max_length=200)],
    file: Annotated[UploadFile, File()], user: SignedIn, session: DatabaseSession,
):
    if user.role != "admin":
        raise HTTPException(403, "Administrator account required")
    if session.get(Department, department_id) is None:
        raise HTTPException(404, "Department not found")
    raw = file.file.read(1_000_001)
    if len(raw) > 1_000_000:
        raise HTTPException(413, "Document must be 1 MB or smaller")
    try:
        if raw.startswith(b"%PDF-"):
            from io import BytesIO
            from pypdf import PdfReader
            reader = PdfReader(BytesIO(raw))
            if len(reader.pages) > 20:
                raise HTTPException(422, "PDF must have at most 20 pages")
            content = "\n".join(page.extract_text() or "" for page in reader.pages)
        else:
            content = raw.decode("utf-8-sig")
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(415, "Upload a valid UTF-8 text file or text-based PDF") from None
    words = content.split()
    if not words or len(words) > 10_000:
        raise HTTPException(422, "Document must contain between 1 and 10,000 words of readable text")
    passages = [" ".join(words[offset:offset + 160]) for offset in range(0, len(words), 140)]
    try:
        vectors = embed_texts(passages)
    except ModelUnavailable as error:
        raise HTTPException(503, str(error)) from error
    document = DepartmentDocument(department_id=department_id, title=title.strip(), content=content)
    session.add(document)
    session.flush()
    session.add_all(DocumentChunk(document_id=document.id, text=passage, embedding=vector.astype("<f4").tobytes())
                    for passage, vector in zip(passages, vectors, strict=True))
    session.commit()
    return {"id": document.id, "title": document.title, "passages": len(passages)}


@router.get("/admin/department-documents")
def list_documents(user: SignedIn, session: DatabaseSession):
    if user.role != "admin":
        raise HTTPException(403, "Administrator account required")
    return session.execute(select(DepartmentDocument.id, DepartmentDocument.title, Department.name.label("department"))
                           .join(Department).order_by(DepartmentDocument.created_at.desc())).mappings().all()


@router.post("/assistant/ask")
def ask_city_assistant(payload: Question, user: SignedIn, session: DatabaseSession):
    question = payload.question.casefold()
    scope = report_scope(user)
    if any(term in question for term in ("overdue", "exceeded", "past deadline")):
        count = session.scalar(select(func.count()).select_from(Complaint).where(
            *scope, Complaint.status != "resolved", Complaint.resolution_due_at <= func.now()))
        return {"answer": f"There are {count} overdue open reports within your access scope.",
                "sources": [{"title": "Report database", "excerpt": "Open reports with a passed resolution deadline"}]}
    if ("department" in question and any(term in question for term in ("workload", "pending", "most", "highest"))):
        if user.role != "admin":
            raise HTTPException(403, "Citywide department analytics require administrator access")
        row = session.execute(select(Department.name, func.count(Complaint.id).label("count"))
                              .join(Complaint, Complaint.department_id == Department.id)
                              .where(Complaint.status != "resolved").group_by(Department.id, Department.name)
                              .order_by(func.count(Complaint.id).desc(), Department.name).limit(1)).first()
        return {"answer": f"{row.name} has the highest open workload: {row.count} reports." if row else "No open departmental reports.",
                "sources": [{"title": "Report database", "excerpt": "Open reports grouped by assigned department"}]}
    if any(term in question for term in ("area", "hotspot", "location")) and any(term in question for term in ("most", "unresolved", "hotspot")):
        lat = func.round(Complaint.latitude.cast(Numeric), 3)
        lng = func.round(Complaint.longitude.cast(Numeric), 3)
        row = session.execute(select(lat.label("lat"), lng.label("lng"), func.count().label("count"))
                              .where(*scope, Complaint.status != "resolved").group_by("lat", "lng")
                              .order_by(func.count().desc()).limit(1)).first()
        return {"answer": f"The highest open-report grid cell is near {row.lat}, {row.lng}, with {row.count} reports." if row else "No open locations in your access scope.",
                "sources": [{"title": "Report database", "excerpt": "Open reports grouped in 0.001-degree grid cells"}]}
    if any(term in question for term in ("common", "frequent", "category", "categories", "problems")):
        rows = session.execute(select(Complaint.category, func.count()).where(*scope).group_by(Complaint.category)
                               .order_by(func.count().desc(), Complaint.category).limit(5)).all()
        return {"answer": ", ".join(f"{category}: {count}" for category, count in rows) or "No reports in your access scope.",
                "sources": [{"title": "Report database", "excerpt": "Report counts grouped by category"}]}
    if any(term in question for term in ("how many reports", "open reports", "unresolved complaints", "complaint situation")):
        rows = session.execute(select(Complaint.status, func.count()).where(*scope).group_by(Complaint.status)).all()
        return {"answer": ", ".join(f"{status.replace('_', ' ')}: {count}" for status, count in rows) or "No reports in your access scope.",
                "sources": [{"title": "Report database", "excerpt": "Report counts grouped by status"}]}
    if user.role == "citizen" or (user.role == "staff" and user.department_id is None):
        return {"answer": "No authorized department documents are available for this question.", "sources": []}
    statement = select(DocumentChunk.text, DocumentChunk.embedding, DepartmentDocument.title).join(DepartmentDocument)
    if user.role == "staff":
        statement = statement.where(DepartmentDocument.department_id == user.department_id)
    chunks = session.execute(statement).all()
    if not chunks:
        return {"answer": "No authorized department documents are available for this question.", "sources": []}
    try:
        query = embed_texts([payload.question])[0]
    except ModelUnavailable as error:
        raise HTTPException(503, str(error)) from error
    candidates = sorted(
        ((float(np.frombuffer(chunk.embedding, dtype="<f4") @ query), chunk) for chunk in chunks),
        key=lambda match: match[0], reverse=True,
    )[:3]
    sources = [{"title": chunk.title, "excerpt": chunk.text} for similarity, chunk in candidates if similarity >= .30]
    if not sources:
        return {"answer": "No sufficiently relevant authorized document passages were found.", "sources": []}
    from app.local_llm import extract_answer
    answer = extract_answer(payload.question, [source["excerpt"] for source in sources])
    return {"answer": answer, "sources": sources}
