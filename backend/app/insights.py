"""Authorized geographic report views and descriptive/predictive statistics."""

from collections import Counter
from datetime import datetime, timedelta, timezone
from statistics import mean, median
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import Numeric, func, select

from app.auth import DatabaseSession, current_user
from app.models import Complaint, ComplaintUpdate, Department, User

router = APIRouter(tags=["urban intelligence"])
SignedIn = Annotated[User, Depends(current_user)]


def report_scope(user: User):
    if user.role == "admin":
        return ()
    if user.role == "staff":
        return (Complaint.assigned_staff_id == user.id,)
    if user.role == "citizen":
        return (Complaint.user_id == user.id,)
    raise HTTPException(403, "Access denied")


@router.get("/reports/map")
def report_map(user: SignedIn, session: DatabaseSession):
    rows = session.execute(select(
        Complaint.id, Complaint.title, Complaint.category, Complaint.latitude, Complaint.longitude,
        Complaint.status, Complaint.priority,
    ).where(*report_scope(user)).order_by(Complaint.created_at.desc(), Complaint.id).limit(1001)).mappings().all()
    points = list(rows[:1000])
    cells = Counter((round(point["latitude"], 3), round(point["longitude"], 3)) for point in points
                    if point["status"] != "resolved")
    return {"points": points, "truncated": len(rows) > 1000,
            "hotspots": [{"latitude": lat, "longitude": lng, "count": count}
                         for (lat, lng), count in cells.most_common(30)]}


def forecast_volume(counts: list[int], horizon: int = 7) -> dict | None:
    # Hold out the last seven days. Compare a moving-mean forecast with a naive baseline.
    if len(counts) < 28 or sum(counts) < 20:
        return None
    actual = counts[-7:]
    train = counts[:-7]
    moving = mean(train[-7:])
    naive = train[-1]
    moving_mae = mean(abs(value - moving) for value in actual)
    naive_mae = mean(abs(value - naive) for value in actual)
    use_mean = moving_mae <= naive_mae
    estimate = mean(counts[-7:]) if use_mean else counts[-1]
    return {
        "method": "seven-day moving average" if use_mean else "last-day baseline",
        "daily_estimate": round(estimate, 1), "next_week": round(estimate * horizon, 1),
        "holdout_mae": round(min(moving_mae, naive_mae), 2), "naive_mae": round(naive_mae, 2),
        "observations": len(counts),
    }


@router.get("/admin/analytics")
def admin_analytics(user: SignedIn, session: DatabaseSession):
    if user.role != "admin":
        raise HTTPException(403, "Administrator account required")
    now = datetime.now(timezone.utc)
    today = now.date()
    start = today - timedelta(days=59)
    day_column = func.date(func.timezone("UTC", Complaint.created_at)).label("day")
    rows = session.execute(select(day_column, func.count())
        .where(Complaint.created_at >= datetime.combine(start, datetime.min.time(), tzinfo=timezone.utc))
        .group_by("day")).all()
    daily = dict(rows)
    dates = [start + timedelta(days=index) for index in range(60)]
    counts = [daily.get(day, 0) for day in dates]
    first = session.scalar(select(func.min(Complaint.created_at)))
    history_days = (today - first.astimezone(timezone.utc).date()).days if first else 0
    forecast = forecast_volume(counts[-min(history_days, 59)-1:-1]) if history_days else None
    departments = session.execute(select(
        Department.name, func.count(Complaint.id),
        func.count(Complaint.id).filter(Complaint.status != "resolved"),
        func.count(Complaint.id).filter(Complaint.status != "resolved", Complaint.resolution_due_at <= func.now()),
    ).outerjoin(Complaint, Complaint.department_id == Department.id).group_by(Department.id, Department.name)
        .order_by(Department.name)).all()
    resolution_times = session.execute(select(
        func.extract("epoch", ComplaintUpdate.created_at - Complaint.created_at) / 3600,
    ).join(Complaint, Complaint.id == ComplaintUpdate.complaint_id)
        .where(ComplaintUpdate.new_status == "resolved", ComplaintUpdate.old_status != "resolved")
        .order_by(ComplaintUpdate.created_at)).scalars().all()
    duration_forecast = None
    if len(resolution_times) >= 10:
        holdout_count = max(2, len(resolution_times) // 5)
        training = resolution_times[:-holdout_count]
        holdout = resolution_times[-holdout_count:]
        baseline = median(training)
        duration_forecast = {
            "estimate_hours": round(float(median(resolution_times)), 1),
            "holdout_mae_hours": round(float(mean(abs(value - baseline) for value in holdout)), 2),
            "samples": len(resolution_times),
        }
    grid_latitude = func.round(Complaint.latitude.cast(Numeric), 3).label("grid_latitude")
    grid_longitude = func.round(Complaint.longitude.cast(Numeric), 3).label("grid_longitude")
    recurring = session.execute(select(
        grid_latitude, grid_longitude, Complaint.category, func.count().label("report_count"),
    ).group_by("grid_latitude", "grid_longitude", Complaint.category)
        .having(func.count() >= 2).order_by(func.count().desc()).limit(10)).all()
    hotspot_forecast = []
    hotspot_holdout_mae = None
    if forecast is not None:
        end = datetime.combine(today, datetime.min.time(), tzinfo=timezone.utc)
        week_start = end - timedelta(days=7)
        grid_history = session.execute(select(
            grid_latitude, grid_longitude,
            func.count().filter(Complaint.created_at < week_start).label("previous_count"),
            func.count().filter(Complaint.created_at >= week_start).label("recent_count"),
        ).where(Complaint.created_at >= end - timedelta(days=14), Complaint.created_at < end)
            .group_by("grid_latitude", "grid_longitude").order_by(func.count().filter(
                Complaint.created_at >= week_start).desc())).all()
        if grid_history:
            hotspot_holdout_mae = round(mean(abs(previous - recent) for _, _, previous, recent in grid_history), 2)
            hotspot_forecast = [
                {"latitude": float(lat), "longitude": float(lng), "next_week_estimate": recent}
                for lat, lng, _, recent in grid_history[:5] if recent
            ]
    categories = session.execute(select(Complaint.category, func.count()).group_by(Complaint.category)
                                 .order_by(func.count().desc())).all()
    return {
        "daily": [{"date": day, "count": count} for day, count in zip(dates, counts)],
        "departments": [{"name": name, "total": total, "open": active, "overdue": overdue}
                        for name, total, active, overdue in departments],
        "categories": [{"name": name, "count": count} for name, count in categories],
        "forecast": forecast,
        "median_resolution_hours": round(float(median(resolution_times)), 1) if resolution_times else None,
        "resolution_samples": len(resolution_times),
        "resolution_forecast": duration_forecast,
        "recurring": [{"latitude": float(lat), "longitude": float(lng), "category": category, "count": count}
                      for lat, lng, category, count in recurring],
        "hotspot_forecast": hotspot_forecast,
        "hotspot_holdout_mae": hotspot_holdout_mae,
    }
