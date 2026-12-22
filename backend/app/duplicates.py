"""Find geographically close, semantically similar open reports."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.embedding_model import MODEL_VERSION, embed_texts
from app.models import Complaint
from app.schemas import DuplicateRequest

RADIUS_METERS = 250
MIN_SIMILARITY = 0.70
MAX_CANDIDATES = 50
MAX_RESULTS = 5


def find_duplicates(
    session: Session, payload: DuplicateRequest, owner_id: UUID | None = None, exclude_id: UUID | None = None,
) -> dict:
    # The Haversine formula handles different latitudes and the antimeridian.
    latitude_delta = func.radians(Complaint.latitude - payload.latitude)
    longitude_delta = func.radians(Complaint.longitude - payload.longitude)
    central_angle = (
        func.power(func.sin(latitude_delta / 2), 2)
        + func.cos(func.radians(payload.latitude)) * func.cos(func.radians(Complaint.latitude))
        * func.power(func.sin(longitude_delta / 2), 2)
    )
    distance = 12_742_000 * func.asin(func.sqrt(func.least(1.0, func.greatest(0.0, central_angle))))
    statement = select(Complaint.id, Complaint.title, Complaint.description, Complaint.category, Complaint.status,
                       distance.label("distance_m")).where(
        Complaint.status.in_(("submitted", "assigned", "in_progress")),
        distance <= RADIUS_METERS,
    )
    if owner_id is not None:
        statement = statement.where(Complaint.user_id == owner_id)
    if exclude_id is not None:
        statement = statement.where(Complaint.id != exclude_id)
    candidates = session.execute(statement.order_by(distance, Complaint.id).limit(MAX_CANDIDATES)).all()
    matches = []
    if candidates:
        texts = [f"{payload.title}. {payload.description}"] + [
            f"{candidate.title}. {candidate.description}" for candidate in candidates
        ]
        vectors = embed_texts(texts)
        similarities = vectors[1:] @ vectors[0]
        for candidate, similarity in zip(candidates, similarities, strict=True):
            if similarity >= MIN_SIMILARITY:
                matches.append({
                    "id": candidate.id, "title": candidate.title, "category": candidate.category,
                    "status": candidate.status, "distance_m": round(candidate.distance_m),
                    "similarity": round(min(float(similarity), 1.0), 3),
                })
        matches.sort(key=lambda match: (-match["similarity"], match["distance_m"]))
    return {"matches": matches[:MAX_RESULTS], "model_version": MODEL_VERSION, "radius_m": RADIUS_METERS}
