"""Customer registration, update, and response schemas."""

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import (
    AliasPath,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    model_validator,
)

CustomerName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
CustomerPhone = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)]
CustomerAddress = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
CustomerCity = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class CustomerRegister(BaseModel):
    """Validate the fields needed to create a customer account."""

    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: CustomerName
    phone_number: CustomerPhone
    address: CustomerAddress
    city: CustomerCity


class CustomerUpdate(BaseModel):
    """Validate all editable customer fields for a full update."""

    email: EmailStr
    full_name: CustomerName
    phone_number: CustomerPhone
    address: CustomerAddress
    city: CustomerCity


class CustomerPatch(BaseModel):
    """Validate one or more customer fields for a partial update."""

    email: EmailStr | None = None
    full_name: CustomerName | None = None
    phone_number: CustomerPhone | None = None
    address: CustomerAddress | None = None
    city: CustomerCity | None = None

    @model_validator(mode="after")
    def validate_patch_fields(self) -> CustomerPatch:
        """Require at least one supplied field and reject null values."""
        if not self.model_fields_set:
            raise ValueError("At least one customer field must be provided.")
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("Customer fields cannot be null.")
        return self


class CustomerSelfPatch(BaseModel):
    """Validate editable customer-owned fields without allowing email changes."""

    full_name: CustomerName | None = None
    phone_number: CustomerPhone | None = None
    address: CustomerAddress | None = None
    city: CustomerCity | None = None

    @model_validator(mode="after")
    def validate_patch_fields(self) -> CustomerSelfPatch:
        if not self.model_fields_set:
            raise ValueError("At least one customer field must be provided.")
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("Customer fields cannot be null.")
        return self


class CustomerRead(BaseModel):
    """Shape the customer profile returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    email: EmailStr = Field(validation_alias=AliasPath("user", "email"))
    full_name: str
    phone_number: str
    address: str
    city: str
    created_at: datetime
    updated_at: datetime
