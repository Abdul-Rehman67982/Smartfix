"""Request and response schemas for customer marketplace APIs."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    AnyHttpUrl,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

MarketplaceName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
AddressLabel = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
AddressText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
CityName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
CurrencyCode = Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]
CategorySlug = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=100)]


class CustomerAddressCreate(BaseModel):
    label: AddressLabel
    address: AddressText
    city: CityName
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    is_default: bool = False

    @model_validator(mode="after")
    def validate_coordinates(self) -> "CustomerAddressCreate":
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Latitude and longitude must be provided together.")
        return self


class CustomerAddressPatch(BaseModel):
    label: AddressLabel | None = None
    address: AddressText | None = None
    city: CityName | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    is_default: bool | None = None

    @model_validator(mode="after")
    def validate_patch(self) -> "CustomerAddressPatch":
        if not self.model_fields_set:
            raise ValueError("At least one address field must be provided.")
        if any(
            field in self.model_fields_set
            and getattr(self, field) is None
            for field in {"label", "address", "city", "is_default"}
        ):
            raise ValueError("Address fields cannot be null.")
        if (self.latitude is None) != (self.longitude is None):
            if "latitude" in self.model_fields_set or "longitude" in self.model_fields_set:
                raise ValueError("Latitude and longitude must be provided together.")
        return self


class CustomerAddressRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    customer_id: uuid.UUID
    label: str
    address: str
    city: str
    latitude: float | None
    longitude: float | None
    is_default: bool
    created_at: datetime
    updated_at: datetime


class ServiceCategoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    parent_id: uuid.UUID | None
    slug: str
    name: str
    description: str | None
    sort_order: int


class WorkerMarketplaceProfilePatch(BaseModel):
    provider_type: Literal["individual", "shop"] | None = None
    business_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)] | None = None
    profile_image_url: AnyHttpUrl | None = None
    location_city: CityName | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    is_marketplace_listed: bool | None = None
    is_available: bool | None = None
    bio: Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000)] | None = None
    experience_years: int | None = Field(default=None, ge=0, le=100)
    service_areas: list[CityName] | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def validate_profile_patch(self) -> "WorkerMarketplaceProfilePatch":
        if not self.model_fields_set:
            raise ValueError("At least one professional profile field must be provided.")
        if any(
            field in self.model_fields_set
            and getattr(self, field) is None
            for field in {
                "provider_type",
                "is_marketplace_listed",
                "is_available",
                "experience_years",
                "service_areas",
            }
        ):
            raise ValueError("Professional profile fields cannot be null.")
        if ("latitude" in self.model_fields_set) != ("longitude" in self.model_fields_set):
            raise ValueError("Latitude and longitude must be updated together.")
        if "provider_type" in self.model_fields_set and self.provider_type == "shop":
            if not self.business_name:
                raise ValueError("A shop profile must include a business name.")
        return self


class WorkerMarketplaceProfileRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    provider_type: Literal["individual", "shop"]
    business_name: str | None
    profile_image_url: str | None
    location_city: str | None
    latitude: float | None
    longitude: float | None
    is_marketplace_listed: bool
    is_available: bool
    bio: str | None
    experience_years: int
    service_areas: list[str]


class WorkerServiceCreate(BaseModel):
    category_id: uuid.UUID
    title: MarketplaceName
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] | None = None
    price_minor: int = Field(ge=0, le=100_000_000)
    currency: CurrencyCode = "PKR"
    duration_minutes: int | None = Field(default=None, gt=0, le=100_000)


class WorkerServicePatch(BaseModel):
    category_id: uuid.UUID | None = None
    title: MarketplaceName | None = None
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] | None = None
    price_minor: int | None = Field(default=None, ge=0, le=100_000_000)
    currency: CurrencyCode | None = None
    duration_minutes: int | None = Field(default=None, gt=0, le=100_000)
    is_active: bool | None = None

    @model_validator(mode="after")
    def require_update(self) -> "WorkerServicePatch":
        if not self.model_fields_set:
            raise ValueError("At least one service field must be provided.")
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("Service fields cannot be null.")
        return self


class WorkerServiceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    worker_id: uuid.UUID
    category_id: uuid.UUID
    title: str
    description: str | None
    price_minor: int
    currency: str
    duration_minutes: int | None
    is_active: bool


class PortfolioItemCreate(BaseModel):
    image_url: AnyHttpUrl
    caption: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] | None = None


class PortfolioItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    worker_id: uuid.UUID
    image_url: str
    caption: str | None
    created_at: datetime


class ProfessionalReviewCreate(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)] | None = None


class ProfessionalReviewRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    rating: int
    comment: str | None
    created_at: datetime


class ProfessionalListing(BaseModel):
    id: uuid.UUID
    display_name: str
    provider_type: Literal["individual", "shop"]
    business_name: str | None
    profile_image_url: str | None
    is_professionally_verified: bool
    bio: str | None
    experience_years: int
    skills: list[str]
    service_areas: list[str]
    location_city: str | None
    approximate_latitude: float | None
    approximate_longitude: float | None
    is_available: bool
    distance_km: float | None
    rating: float | None
    review_count: int
    min_price_minor: int
    currency: str


class ProfessionalPage(BaseModel):
    items: list[ProfessionalListing]
    total: int
    page: int
    page_size: int


class ProfessionalServiceDetail(BaseModel):
    id: uuid.UUID
    category_id: uuid.UUID
    category_name: str
    category_slug: str
    title: str
    description: str | None
    price_minor: int
    currency: str
    duration_minutes: int | None


class ProfessionalDetail(ProfessionalListing):
    service_areas: list[str]
    services: list[ProfessionalServiceDetail]
    portfolio: list[PortfolioItemRead]
    reviews: list[ProfessionalReviewRead]
