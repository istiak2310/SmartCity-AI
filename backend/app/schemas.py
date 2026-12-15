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


class ComplaintDetail(ComplaintCreate):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    status: str
    created_at: datetime
    has_photo: bool
    has_resolution_photo: bool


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
