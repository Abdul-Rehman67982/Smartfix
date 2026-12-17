"""Customer-only service category and professional discovery endpoints."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.dependencies.roles import require_customer
from app.db.session import get_db
from app.models import User
from app.schemas.marketplace import (
    ProfessionalDetail,
    ProfessionalPage,
    ServiceCategoryRead,
)
from app.services import marketplace

router = APIRouter(prefix="/marketplace", tags=["customer marketplace"])


@router.get("/categories", response_model=list[ServiceCategoryRead])
def list_marketplace_categories(
    session: Session = Depends(get_db),
    _user: User = Depends(require_customer),
) -> list[ServiceCategoryRead]:
    """Return active service categories for customer search and filters."""
    return marketplace.list_service_categories(session)


@router.get("/professionals", response_model=ProfessionalPage)
def discover_professionals(
    session: Session = Depends(get_db),
    _user: User = Depends(require_customer),
    query: Annotated[str | None, Query(alias="q", max_length=100)] = None,
    category_id: uuid.UUID | None = None,
    provider_type: Literal["individual", "shop"] | None = None,
    city: Annotated[str | None, Query(max_length=120)] = None,
    latitude: Annotated[float | None, Query(ge=-90, le=90)] = None,
    longitude: Annotated[float | None, Query(ge=-180, le=180)] = None,
    radius_km: Annotated[float | None, Query(ge=1, le=100)] = None,
    min_rating: Annotated[float | None, Query(ge=1, le=5)] = None,
    min_price_minor: Annotated[int | None, Query(ge=0)] = None,
    max_price_minor: Annotated[int | None, Query(ge=0)] = None,
    currency: Annotated[str, Query(pattern=r"^[A-Z]{3}$")] = "PKR",
    available_only: bool = False,
    sort: Literal["nearest", "highest_rated", "lowest_price"] = "highest_rated",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 12,
) -> ProfessionalPage:
    """Search active public professional listings with filters and pagination."""
    return marketplace.discover_professionals(
        session,
        query=query,
        category_id=category_id,
        provider_type=provider_type,
        city=city,
        latitude=latitude,
        longitude=longitude,
        radius_km=radius_km,
        min_rating=min_rating,
        min_price_minor=min_price_minor,
        max_price_minor=max_price_minor,
        currency=currency,
        available_only=available_only,
        sort=sort,
        page=page,
        page_size=page_size,
    )


@router.get("/professionals/{worker_id}", response_model=ProfessionalDetail)
def get_professional_detail(
    worker_id: uuid.UUID,
    session: Session = Depends(get_db),
    _user: User = Depends(require_customer),
    currency: Annotated[str, Query(pattern=r"^[A-Z]{3}$")] = "PKR",
) -> ProfessionalDetail:
    """Return a privacy-safe public profile for a published professional."""
    return marketplace.get_professional_detail(session, worker_id, currency)
