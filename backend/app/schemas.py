from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints


class Login(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class Register(Login):
    full_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    password: str = Field(min_length=8, max_length=128)


class Profile(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    full_name: str
    email: EmailStr
    role: str


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class ComplaintCreate(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]
    category: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class ClassificationRequest(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]


class CategoryPrediction(BaseModel):
    category: str | None
    score: float | None
    model_version: str


class DuplicateRequest(ClassificationRequest):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class DuplicateMatch(BaseModel):
    id: UUID
    title: str
    category: str
    status: str
    distance_m: int
    similarity: float


class DuplicateResults(BaseModel):
    matches: list[DuplicateMatch]
    model_version: str
    radius_m: int


class ComplaintDetail(ComplaintCreate):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    status: str
    created_at: datetime
    has_photo: bool
    has_resolution_photo: bool
    priority: str | None
    has_video: bool


class OverviewReport(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    category: str
    status: str
    created_at: datetime


class ComplaintOverview(BaseModel):
    statuses: dict[str, int]
    categories: dict[str, int]
    overdue: int
    urgent: int
    recent: list[OverviewReport]


class WorkItem(ComplaintDetail):
    assigned_staff_id: UUID | None
    department_id: UUID | None
    resolution_due_at: datetime | None


class StaffOption(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    full_name: str
    department_id: UUID | None


class DepartmentCreate(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class DepartmentDetail(DepartmentCreate):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    sla_hours: int | None
    min_latitude: float | None
    max_latitude: float | None
    min_longitude: float | None
    max_longitude: float | None


class DepartmentArea(BaseModel):
    min_latitude: float = Field(ge=-90, le=90)
    max_latitude: float = Field(ge=-90, le=90)
    min_longitude: float = Field(ge=-180, le=180)
    max_longitude: float = Field(ge=-180, le=180)


class DepartmentSla(BaseModel):
    sla_hours: Annotated[int, Field(strict=True, ge=1, le=720)] | None


class StaffDepartment(BaseModel):
    department_id: UUID | None


class AssignComplaint(BaseModel):
    staff_id: UUID
    department_id: UUID | None = None


class ChangeStatus(BaseModel):
    status: Literal["in_progress", "resolved"]
    note: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class StatusUpdate(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    old_status: str
    new_status: str
    note: str
    created_at: datetime
    visibility: str = "public"


class TriageDecision(BaseModel):
    category: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    priority: Literal["low", "medium", "high", "urgent"]


class InternalNote(BaseModel):
    note: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class CategoryCreate(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]


class NotificationDetail(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    complaint_id: UUID
    message: str
    created_at: datetime
    read_at: datetime | None


class NotificationPage(BaseModel):
    items: list[NotificationDetail]
    unread_count: int
