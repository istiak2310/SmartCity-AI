import json
from datetime import datetime, timedelta, timezone
from io import BytesIO
from secrets import token_urlsafe
from uuid import UUID, uuid4

import pytest
from PIL import Image
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.auth import password_hasher
from app.models import Complaint, User

PREFIX = "/api/v1"
REPORT = {
    "title": "Pothole near school",
    "description": "A deep hole in the road",
    "category": "Road damage",
    "latitude": 23.81,
    "longitude": 90.41,
}


@pytest.fixture
def accounts(client, db_connection):
    password = token_urlsafe(16)
    emails = {name: f"{name}-{uuid4().hex}@example.com"
              for name in ("owner", "neighbor", "admin", "staff", "other_staff")}
    for name in ("owner", "neighbor"):
        registration = client.post(f"{PREFIX}/auth/register", json={
            "email": emails[name], "full_name": name, "password": password, "role": "admin",
        })
        assert registration.status_code == 201
        assert registration.json()["role"] == "citizen"
    with Session(db_connection, join_transaction_mode="create_savepoint") as session:
        workers = {name: User(email=emails[name], full_name=name, password_hash=password_hasher.hash(password),
                              role="admin" if name == "admin" else "staff")
                   for name in ("admin", "staff", "other_staff")}
        session.add_all(workers.values())
        session.flush()
        staff_id = str(workers["staff"].id)
        session.commit()
    headers = {}
    for name, email in emails.items():
        response = client.post(f"{PREFIX}/auth/login", json={"email": email, "password": password})
        assert response.status_code == 200
        headers[name] = {"Authorization": f"Bearer {response.json()['access_token']}"}
    return headers, staff_id


def test_json_report_lifecycle_and_permissions(client, accounts):
    headers, staff_id = accounts
    reports = f"{PREFIX}/complaints"
    created = client.post(reports, headers=headers["owner"], json=REPORT)
    assert created.status_code == 201
    report = created.json()
    assert report["status"] == "submitted"
    assert report["has_photo"] is False
    report_id = report["id"]
    detail = f"{reports}/{report_id}"
    assignment = f"{PREFIX}/admin/complaints/{report_id}/assign"
    task = f"{PREFIX}/staff/tasks/{report_id}/status"
    assert client.get(detail, headers=headers["neighbor"]).status_code == 404
    assert client.get(f"{detail}/history", headers=headers["neighbor"]).status_code == 404
    assert client.patch(assignment, headers=headers["owner"], json={"staff_id": staff_id}).status_code == 403
    assert client.patch(assignment, headers=headers["admin"], json={"staff_id": staff_id}).status_code == 200

    blocked = client.patch(task, headers=headers["other_staff"], json={"status": "in_progress", "note": "Start"})
    assert blocked.status_code == 404
    skipped = client.patch(task, headers=headers["staff"], json={"status": "resolved", "note": "Done"})
    assert skipped.status_code == 409
    for status in ("in_progress", "resolved"):
        update = client.patch(task, headers=headers["staff"], json={"status": status, "note": "Road work update"})
        assert update.status_code == 200
        assert update.json()["status"] == status

    results = client.get(f"{reports}/my", headers=headers["owner"], params={"q": "POTHOLE", "status": "resolved"})
    assert [item["id"] for item in results.json()] == [report_id]
    assert client.get(f"{reports}/my", headers=headers["neighbor"]).json() == []
    history = client.get(f"{detail}/history", headers=headers["owner"])
    assert [item["new_status"] for item in history.json()] == ["assigned", "in_progress", "resolved"]


def test_multipart_photo_access_and_validation(client, accounts):
    headers, staff_id = accounts
    reports = f"{PREFIX}/complaints"
    data = {"report": json.dumps(REPORT)}
    invalid = client.post(f"{reports}/with-photo", headers=headers["owner"], data=data,
                          files={"photo": ("report.png", b"invalid", "image/png")})
    assert invalid.status_code == 415
    assert client.get(f"{reports}/my", headers=headers["owner"]).json() == []

    image = BytesIO()
    Image.new("RGB", (1800, 100), "red").save(image, format="PNG")
    created = client.post(f"{reports}/with-photo", headers=headers["owner"], data=data,
                          files={"photo": ("report.png", image.getvalue(), "image/png")})
    assert created.status_code == 201
    assert created.json()["has_photo"] is True
    report_id = created.json()["id"]
    path = f"{reports}/{report_id}/photo"
    assert client.get(path).status_code == 401
    for role in ("neighbor", "staff", "other_staff"):
        assert client.get(path, headers=headers[role]).status_code == 404
    assert client.get(path, headers=headers["admin"]).status_code == 200
    owner_photo = client.get(path, headers=headers["owner"])
    assert owner_photo.headers["content-type"] == "image/jpeg"
    assert owner_photo.headers["cache-control"] == "private, no-store"
    with Image.open(BytesIO(owner_photo.content)) as saved:
        assert saved.width == 1600
    assignment = f"{PREFIX}/admin/complaints/{report_id}/assign"
    assert client.patch(assignment, headers=headers["admin"], json={"staff_id": staff_id}).status_code == 200
    assert client.get(path, headers=headers["staff"]).status_code == 200
    assert created.json()["has_resolution_photo"] is False
    task = f"{PREFIX}/staff/tasks/{report_id}"
    evidence_path = f"{path}?kind=resolution"
    after = BytesIO()
    Image.new("RGB", (32, 32), "green").save(after, format="PNG")

    def resolve(role, content):
        return client.patch(
            f"{task}/resolve-with-photo", headers=headers[role], data={"note": "Road patched"},
            files={"photo": ("after.png", content, "image/png")},
        )

    assert resolve("staff", after.getvalue()).status_code == 409
    started = client.patch(f"{task}/status", headers=headers["staff"], json={"status": "in_progress", "note": "Started"})
    assert started.status_code == 200
    assert resolve("other_staff", after.getvalue()).status_code == 404
    assert resolve("staff", b"invalid").status_code == 415
    assert client.get(evidence_path, headers=headers["owner"]).status_code == 404
    resolved = resolve("staff", after.getvalue())
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "resolved"
    assert resolved.json()["has_resolution_photo"] is True
    assert resolve("staff", after.getvalue()).status_code == 409
    for role in ("owner", "admin", "staff"):
        evidence = client.get(evidence_path, headers=headers[role])
        assert evidence.status_code == 200
        assert evidence.content != owner_photo.content
    assert client.get(path, headers=headers["owner"]).content == owner_photo.content
    for role in ("neighbor", "other_staff"):
        assert client.get(evidence_path, headers=headers[role]).status_code == 404
    history = client.get(f"{reports}/{report_id}/history", headers=headers["owner"]).json()
    assert [row["new_status"] for row in history] == ["assigned", "in_progress", "resolved"]
    assert history[-1]["note"] == "Road patched"


def test_department_membership_and_assignment(client, accounts):
    headers, staff_id = accounts
    departments = f"{PREFIX}/admin/departments"
    membership = f"{PREFIX}/admin/staff/{staff_id}/department"
    assert client.get(departments, headers=headers["staff"]).status_code == 403
    roads = client.post(departments, headers=headers["admin"], json={"name": "Roads"})
    water = client.post(departments, headers=headers["admin"], json={"name": "Water"})
    assert roads.status_code == water.status_code == 201
    assert client.post(departments, headers=headers["admin"], json={"name": "roads"}).status_code == 409
    roads_id, water_id = roads.json()["id"], water.json()["id"]
    assert client.patch(membership, headers=headers["owner"], json={"department_id": roads_id}).status_code == 403
    assert client.patch(membership, headers=headers["admin"], json={"department_id": roads_id}).json()["department_id"] == roads_id

    report = client.post(f"{PREFIX}/complaints", headers=headers["owner"], json=REPORT).json()
    assignment = f"{PREFIX}/admin/complaints/{report['id']}/assign"
    mismatch = client.patch(assignment, headers=headers["admin"], json={"staff_id": staff_id, "department_id": water_id})
    assert mismatch.status_code == 422
    assigned = client.patch(assignment, headers=headers["admin"], json={"staff_id": staff_id, "department_id": roads_id})
    assert assigned.status_code == 200
    assert assigned.json()["department_id"] == roads_id

    assert client.patch(membership, headers=headers["admin"], json={"department_id": water_id}).status_code == 200
    assert client.patch(assignment, headers=headers["admin"], json={"staff_id": staff_id}).status_code == 422
    task = f"{PREFIX}/staff/tasks/{report['id']}/status"
    started = client.patch(task, headers=headers["staff"], json={"status": "in_progress", "note": "Road crew dispatched"})
    assert started.status_code == 200
    assert started.json()["department_id"] == roads_id


def test_resolution_deadline_and_overdue_filter(client, accounts, db_connection):
    headers, staff_id = accounts
    admin = headers["admin"]
    departments = f"{PREFIX}/admin/departments"
    department_id = client.post(departments, headers=admin, json={"name": "Roads"}).json()["id"]
    policy = f"{departments}/{department_id}/sla"
    assert client.patch(policy, headers=headers["staff"], json={"sla_hours": 24}).status_code == 403
    assert client.patch(policy, headers=admin, json={"sla_hours": 0}).status_code == 422
    assert client.patch(policy, headers=admin, json={"sla_hours": 24}).status_code == 200
    membership = f"{PREFIX}/admin/staff/{staff_id}/department"
    assert client.patch(membership, headers=admin, json={"department_id": department_id}).status_code == 200

    response = client.post(f"{PREFIX}/complaints", headers=headers["owner"], json=REPORT)
    report_id = response.json()["id"]
    assignment = f"{PREFIX}/admin/complaints/{report_id}/assign"
    report = client.patch(assignment, headers=admin, json={"staff_id": staff_id})
    assert report.status_code == 200
    deadline = datetime.fromisoformat(report.json()["resolution_due_at"])
    assert abs((deadline - datetime.now(timezone.utc)) - timedelta(hours=24)) < timedelta(seconds=30)
    assert client.patch(policy, headers=admin, json={"sla_hours": 48}).status_code == 200
    assert client.patch(assignment, headers=admin, json={"staff_id": staff_id}).json()["resolution_due_at"] == report.json()["resolution_due_at"]

    overdue = f"{PREFIX}/admin/complaints?overdue=true"
    assert client.get(overdue, headers=admin).json() == []
    db_connection.execute(
        update(Complaint).where(Complaint.id == UUID(report_id))
        .values(resolution_due_at=datetime.now(timezone.utc) - timedelta(hours=1))
    )
    assert [item["id"] for item in client.get(overdue, headers=admin).json()] == [report_id]
    task = f"{PREFIX}/staff/tasks/{report_id}/status"
    for status in ("in_progress", "resolved"):
        assert client.patch(task, headers=headers["staff"], json={"status": status, "note": "Road work"}).status_code == 200
    assert client.get(overdue, headers=admin).json() == []
