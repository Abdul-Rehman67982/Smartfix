"""Worker registration, update, and response schemas."""

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import AliasPath, BaseModel, ConfigDict, EmailStr, Field, StringConstraints

WorkerName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
WorkerPhone = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)]
Skill = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
ServiceArea = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class WorkerRegister(BaseModel):
    """Validate the fields needed to create a worker account."""

    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: WorkerName
    phone_number: WorkerPhone
    bio: str | None = None
    skills: list[Skill] = Field(default_factory=list, max_length=50)
    experience_years: int = Field(default=0, ge=0)
    service_areas: list[ServiceArea] = Field(default_factory=list, max_length=100)
    is_available: bool = True


class WorkerUpdate(BaseModel):
    """Validate all editable worker fields for a full update."""

    email: EmailStr
    full_name: WorkerName
    phone_number: WorkerPhone
    bio: str | None
    skills: list[Skill] = Field(max_length=50)
    experience_years: int = Field(ge=0)
    service_areas: list[ServiceArea] = Field(max_length=100)
    is_available: bool


class WorkerRead(BaseModel):
    """Shape the worker profile returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    email: EmailStr = Field(validation_alias=AliasPath("user", "email"))
    full_name: str
    phone_number: str
    bio: str | None
    skills: list[str]
    experience_years: int
    service_areas: list[str]
    is_available: bool
    created_at: datetime
    updated_at: datetime
