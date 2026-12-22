import asyncio
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect
from starlette.concurrency import run_in_threadpool
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.auth import DatabaseSession, current_user, token_user_id
from app.database import get_engine
from app.models import Complaint, Notification, User
from app.schemas import NotificationDetail, NotificationPage

router = APIRouter(prefix="/notifications", tags=["notifications"])
SignedIn = Annotated[User, Depends(current_user)]


def notify(session: Session, recipient_id: UUID, complaint: Complaint, message: str) -> None:
    session.add(Notification(recipient_id=recipient_id, complaint_id=complaint.id, message=message))


@router.get("", response_model=NotificationPage)
def list_notifications(
    user: SignedIn, session: DatabaseSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    scope = Notification.recipient_id == user.id
    items = list(session.scalars(
        select(Notification).where(scope)
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .limit(limit).offset(offset)
    ))
    unread_count = session.scalar(
        select(func.count()).select_from(Notification).where(scope, Notification.read_at.is_(None))
    )
    return {"items": items, "unread_count": unread_count}


@router.patch("/read-all")
def mark_all_read(user: SignedIn, session: DatabaseSession) -> dict[str, int]:
    result = session.execute(
        update(Notification).where(Notification.recipient_id == user.id, Notification.read_at.is_(None))
        .values(read_at=func.clock_timestamp())
    )
    session.commit()
    return {"updated": result.rowcount}


@router.patch("/{notification_id}/read", response_model=NotificationDetail)
def mark_read(notification_id: UUID, user: SignedIn, session: DatabaseSession):
    item = session.scalar(
        select(Notification).where(Notification.id == notification_id, Notification.recipient_id == user.id)
        .with_for_update()
    )
    if item is None:
        raise HTTPException(404, "Notification not found")
    if item.read_at is None:
        item.read_at = session.scalar(select(func.clock_timestamp()))
        session.commit()
        session.refresh(item)
    return item


def notification_snapshot(token: str) -> dict:
    user_id = token_user_id(token)
    with Session(get_engine()) as session:
        if session.get(User, user_id) is None:
            raise HTTPException(401, "Account unavailable")
        scope = Notification.recipient_id == user_id
        count = session.scalar(select(func.count()).select_from(Notification).where(
            scope, Notification.read_at.is_(None)))
        latest = session.scalar(select(func.max(Notification.created_at)).where(scope))
        return {"unread_count": count, "latest": latest.isoformat() if latest else None}


@router.websocket("/live")
async def live_notifications(socket: WebSocket):
    await socket.accept()
    try:
        token = await asyncio.wait_for(socket.receive_text(), timeout=5)
        previous = None
        while True:
            snapshot = await run_in_threadpool(notification_snapshot, token)
            if snapshot != previous:
                await socket.send_json(snapshot)
                previous = snapshot
            try:
                await asyncio.wait_for(socket.receive_text(), timeout=5)
            except asyncio.TimeoutError:
                continue
    except HTTPException:
        await socket.close(code=1008)
    except asyncio.TimeoutError:
        await socket.close(code=1008)
    except WebSocketDisconnect:
        return
