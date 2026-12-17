"""Customer marketplace and professional listing business logic."""

import math
import uuid

from sqlalchemy import String, case, cast, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from app.models import (
    CustomerAddress,
    CustomerProfile,
    ProfessionalPortfolioItem,
    ProfessionalReview,
    ServiceCategory,
    ServiceRequest,
    ServiceRequestStatus,
    ProfessionalVerificationStatus,
    User,
    UserRole,
    WorkerProfile,
    WorkerService,
)
from app.schemas.customer import CustomerRead, CustomerSelfPatch
from app.schemas.marketplace import (
    CustomerAddressCreate,
    CustomerAddressPatch,
    CustomerAddressRead,
    PortfolioItemCreate,
    PortfolioItemRead,
    ProfessionalDetail,
    ProfessionalListing,
    ProfessionalPage,
    ProfessionalReviewCreate,
    ProfessionalReviewRead,
    ProfessionalServiceDetail,
    ServiceCategoryRead,
    WorkerMarketplaceProfileRead,
    WorkerMarketplaceProfilePatch,
    WorkerServiceCreate,
    WorkerServicePatch,
    WorkerServiceRead,
)
from app.services.errors import (
    DatabaseConflict,
    InvalidServiceRequest,
    RequestConflict,
    ResourceNotFound,
    raise_integrity_error,
)


def _customer_profile(session: Session, user: User) -> CustomerProfile:
    if user.role != UserRole.CUSTOMER:
        raise ResourceNotFound("customer", user.id)
    profile = session.scalar(
        select(CustomerProfile).where(CustomerProfile.user_id == user.id)
    )
    if profile is None:
        raise ResourceNotFound("customer", user.id)
    return profile


def _worker_profile(session: Session, user: User) -> WorkerProfile:
    if user.role != UserRole.WORKER:
        raise ResourceNotFound("worker", user.id)
    profile = session.scalar(
        select(WorkerProfile).where(WorkerProfile.user_id == user.id)
    )
    if profile is None:
        raise ResourceNotFound("worker", user.id)
    return profile


def get_my_customer_profile(session: Session, user: User) -> CustomerRead:
    profile = _customer_profile(session, user)
    return CustomerRead.model_validate(profile, from_attributes=True)


def patch_my_customer_profile(
    session: Session,
    user: User,
    data: CustomerSelfPatch,
) -> CustomerRead:
    try:
        with session.begin():
            profile = _customer_profile(session, user)
            updates = data.model_dump(exclude_unset=True)
            for field, value in updates.items():
                setattr(profile, field, value)
            if "address" in updates or "city" in updates:
                default_address = session.scalar(
                    select(CustomerAddress)
                    .where(
                        CustomerAddress.customer_id == profile.id,
                        CustomerAddress.is_default.is_(True),
                    )
                    .with_for_update()
                )
                if default_address is not None:
                    default_address.address = profile.address
                    default_address.city = profile.city
            session.flush()
            return CustomerRead.model_validate(profile, from_attributes=True)
    except IntegrityError as error:
        raise_integrity_error(error)


def list_customer_addresses(
    session: Session,
    user: User,
) -> list[CustomerAddressRead]:
    profile = _customer_profile(session, user)
    addresses = session.scalars(
        select(CustomerAddress)
        .where(CustomerAddress.customer_id == profile.id)
        .order_by(CustomerAddress.is_default.desc(), CustomerAddress.created_at)
    ).all()
    return [CustomerAddressRead.model_validate(address) for address in addresses]


def create_customer_address(
    session: Session,
    user: User,
    data: CustomerAddressCreate,
) -> CustomerAddressRead:
    try:
        with session.begin():
            profile = _customer_profile(session, user)
            address_count = session.scalar(
                select(func.count())
                .select_from(CustomerAddress)
                .where(CustomerAddress.customer_id == profile.id)
            )
            make_default = data.is_default or not address_count
            if make_default:
                session.execute(
                    update(CustomerAddress)
                    .where(CustomerAddress.customer_id == profile.id)
                    .values(is_default=False)
                )
            address = CustomerAddress(
                customer_id=profile.id,
                label=data.label,
                address=data.address,
                city=data.city,
                latitude=data.latitude,
                longitude=data.longitude,
                is_default=make_default,
            )
            session.add(address)
            session.flush()
            return CustomerAddressRead.model_validate(address)
    except IntegrityError as error:
        raise_integrity_error(error)


def patch_customer_address(
    session: Session,
    user: User,
    address_id: uuid.UUID,
    data: CustomerAddressPatch,
) -> CustomerAddressRead:
    try:
        with session.begin():
            profile = _customer_profile(session, user)
            address = session.scalar(
                select(CustomerAddress)
                .where(
                    CustomerAddress.id == address_id,
                    CustomerAddress.customer_id == profile.id,
                )
                .with_for_update()
            )
            if address is None:
                raise ResourceNotFound("customer address", address_id)

            updates = data.model_dump(exclude_unset=True)
            if updates.get("is_default") is True:
                session.execute(
                    update(CustomerAddress)
                    .where(
                        CustomerAddress.customer_id == profile.id,
                        CustomerAddress.id != address.id,
                    )
                    .values(is_default=False)
                )
            elif updates.get("is_default") is False and address.is_default:
                replacement = session.scalar(
                    select(CustomerAddress)
                    .where(
                        CustomerAddress.customer_id == profile.id,
                        CustomerAddress.id != address.id,
                    )
                    .order_by(CustomerAddress.created_at)
                    .with_for_update()
                )
                if replacement is not None:
                    replacement.is_default = True
                    address.is_default = False
                updates.pop("is_default")
            for field, value in updates.items():
                setattr(address, field, value)
            session.flush()
            return CustomerAddressRead.model_validate(address)
    except IntegrityError as error:
        raise_integrity_error(error)


def delete_customer_address(
    session: Session,
    user: User,
    address_id: uuid.UUID,
) -> None:
    with session.begin():
        profile = _customer_profile(session, user)
        address = session.scalar(
            select(CustomerAddress)
            .where(
                CustomerAddress.id == address_id,
                CustomerAddress.customer_id == profile.id,
            )
            .with_for_update()
        )
        if address is None:
            raise ResourceNotFound("customer address", address_id)
        was_default = address.is_default
        session.delete(address)
        if was_default:
            replacement = session.scalar(
                select(CustomerAddress)
                .where(
                    CustomerAddress.customer_id == profile.id,
                    CustomerAddress.id != address.id,
                )
                .order_by(CustomerAddress.created_at)
                .with_for_update()
            )
            if replacement is not None:
                replacement.is_default = True


def list_service_categories(session: Session) -> list[ServiceCategoryRead]:
    categories = session.scalars(
        select(ServiceCategory)
        .where(ServiceCategory.is_active.is_(True))
        .order_by(ServiceCategory.sort_order, ServiceCategory.name)
    ).all()
    return [ServiceCategoryRead.model_validate(category) for category in categories]


def get_my_worker_marketplace_profile(
    session: Session,
    user: User,
) -> WorkerMarketplaceProfileRead:
    profile = _worker_profile(session, user)
    return WorkerMarketplaceProfileRead.model_validate(profile)


def _get_category(
    session: Session,
    category_id: uuid.UUID,
) -> ServiceCategory:
    category = session.scalar(
        select(ServiceCategory).where(
            ServiceCategory.id == category_id,
            ServiceCategory.is_active.is_(True),
        )
    )
    if category is None:
        raise ResourceNotFound("service category", category_id)
    return category


def list_my_worker_services(
    session: Session,
    user: User,
) -> list[WorkerServiceRead]:
    profile = _worker_profile(session, user)
    services = session.scalars(
        select(WorkerService)
        .where(WorkerService.worker_id == profile.id)
        .order_by(WorkerService.created_at.desc())
    ).all()
    return [WorkerServiceRead.model_validate(service) for service in services]


def create_worker_service(
    session: Session,
    user: User,
    data: WorkerServiceCreate,
) -> WorkerServiceRead:
    try:
        with session.begin():
            profile = _worker_profile(session, user)
            _get_category(session, data.category_id)
            service = WorkerService(
                worker_id=profile.id,
                **data.model_dump(),
            )
            session.add(service)
            session.flush()
            return WorkerServiceRead.model_validate(service)
    except IntegrityError as error:
        raise_integrity_error(error)


def patch_worker_service(
    session: Session,
    user: User,
    service_id: uuid.UUID,
    data: WorkerServicePatch,
) -> WorkerServiceRead:
    try:
        with session.begin():
            profile = _worker_profile(session, user)
            service = session.scalar(
                select(WorkerService)
                .where(
                    WorkerService.id == service_id,
                    WorkerService.worker_id == profile.id,
                )
                .with_for_update()
            )
            if service is None:
                raise ResourceNotFound("worker service", service_id)
            updates = data.model_dump(exclude_unset=True)
            if "category_id" in updates:
                _get_category(session, updates["category_id"])
            for field, value in updates.items():
                setattr(service, field, value)
            session.flush()
            return WorkerServiceRead.model_validate(service)
    except IntegrityError as error:
        raise_integrity_error(error)


def delete_worker_service(
    session: Session,
    user: User,
    service_id: uuid.UUID,
) -> None:
    with session.begin():
        profile = _worker_profile(session, user)
        service = session.scalar(
            select(WorkerService)
            .where(
                WorkerService.id == service_id,
                WorkerService.worker_id == profile.id,
            )
            .with_for_update()
        )
        if service is None:
            raise ResourceNotFound("worker service", service_id)
        service.is_active = False


def patch_worker_marketplace_profile(
    session: Session,
    user: User,
    data: WorkerMarketplaceProfilePatch,
) -> WorkerMarketplaceProfileRead:
    with session.begin():
        profile = _worker_profile(session, user)
        updates = data.model_dump(exclude_unset=True)
        if updates.get("is_marketplace_listed") is True:
            service_count = session.scalar(
                select(func.count())
                .select_from(WorkerService)
                .where(
                    WorkerService.worker_id == profile.id,
                    WorkerService.is_active.is_(True),
                )
            )
            location_present = (
                updates.get("location_city", profile.location_city)
                or updates.get("latitude", profile.latitude) is not None
            )
            if not service_count:
                raise InvalidServiceRequest(
                    "is_marketplace_listed",
                    "Add at least one active service before publishing your profile.",
                )
            if not location_present:
                raise InvalidServiceRequest(
                    "location_city",
                    "Set a service city or location before publishing your profile.",
                )
            if (
                updates.get("provider_type", profile.provider_type) == "shop"
                and not updates.get("business_name", profile.business_name)
            ):
                raise InvalidServiceRequest(
                    "business_name",
                    "A shop profile must include a business name.",
                )

        for field, value in updates.items():
            if field == "profile_image_url" and value is not None:
                value = str(value)
            if field == "service_areas" and value is not None:
                value = [area.strip() for area in value]
            setattr(profile, field, value)
        session.flush()
        return WorkerMarketplaceProfileRead.model_validate(profile)


def create_portfolio_item(
    session: Session,
    user: User,
    data: PortfolioItemCreate,
) -> PortfolioItemRead:
    with session.begin():
        profile = _worker_profile(session, user)
        item = ProfessionalPortfolioItem(
            worker_id=profile.id,
            image_url=str(data.image_url),
            caption=data.caption,
        )
        session.add(item)
        session.flush()
        return PortfolioItemRead.model_validate(item)


def delete_portfolio_item(
    session: Session,
    user: User,
    item_id: uuid.UUID,
) -> None:
    with session.begin():
        profile = _worker_profile(session, user)
        item = session.scalar(
            select(ProfessionalPortfolioItem)
            .where(
                ProfessionalPortfolioItem.id == item_id,
                ProfessionalPortfolioItem.worker_id == profile.id,
            )
            .with_for_update()
        )
        if item is None:
            raise ResourceNotFound("portfolio item", item_id)
        session.delete(item)


def _category_tree_ids(
    session: Session,
    category_id: uuid.UUID,
) -> list[uuid.UUID]:
    category_alias = aliased(ServiceCategory)
    category_tree = (
        select(ServiceCategory.id.label("id"))
        .where(ServiceCategory.id == category_id)
        .cte("category_tree", recursive=True)
    )
    tree = category_tree.union_all(
        select(category_alias.id).where(
            category_alias.parent_id == category_tree.c.id,
            category_alias.is_active.is_(True),
        )
    )
    return list(session.scalars(select(tree.c.id)).all())


def _distance_expression(latitude: float, longitude: float):
    latitude_delta = func.radians(WorkerProfile.latitude - latitude)
    longitude_delta = func.radians(WorkerProfile.longitude - longitude)
    latitude_radians = func.radians(WorkerProfile.latitude)
    origin_latitude = func.radians(latitude)
    haversine = (
        func.pow(func.sin(latitude_delta / 2), 2)
        + func.cos(origin_latitude)
        * func.cos(latitude_radians)
        * func.pow(func.sin(longitude_delta / 2), 2)
    )
    bounded_haversine = case(
        (haversine > 1, 1.0),
        else_=haversine,
    )
    return 6371.0 * 2 * func.asin(func.sqrt(bounded_haversine))


def _distance_km(
    latitude: float,
    longitude: float,
    other_latitude: float,
    other_longitude: float,
) -> float:
    latitude_delta = math.radians(other_latitude - latitude)
    longitude_delta = math.radians(other_longitude - longitude)
    haversine = (
        math.sin(latitude_delta / 2) ** 2
        + math.cos(math.radians(latitude))
        * math.cos(math.radians(other_latitude))
        * math.sin(longitude_delta / 2) ** 2
    )
    return 6371.0 * 2 * math.asin(math.sqrt(min(1.0, haversine)))


def discover_professionals(
    session: Session,
    *,
    query: str | None,
    category_id: uuid.UUID | None,
    provider_type: str | None,
    city: str | None,
    latitude: float | None,
    longitude: float | None,
    radius_km: float | None,
    min_rating: float | None,
    min_price_minor: int | None,
    max_price_minor: int | None,
    currency: str,
    available_only: bool,
    sort: str,
    page: int,
    page_size: int,
) -> ProfessionalPage:
    if (latitude is None) != (longitude is None):
        raise InvalidServiceRequest(
            "location",
            "Latitude and longitude must be provided together.",
        )
    if sort == "nearest" and latitude is None:
        raise InvalidServiceRequest(
            "sort",
            "Provide your current location to sort professionals by distance.",
        )
    if radius_km is not None and latitude is None:
        raise InvalidServiceRequest(
            "radius_km",
            "Provide your current location when filtering by distance.",
        )

    active_service_query = select(WorkerService.id).where(
        WorkerService.worker_id == WorkerProfile.id,
        WorkerService.is_active.is_(True),
        WorkerService.currency == currency,
    )
    category_ids: list[uuid.UUID] | None = None
    if category_id is not None:
        category_ids = _category_tree_ids(session, category_id)
        active_service_query = active_service_query.where(
            WorkerService.category_id.in_(category_ids)
        )

    rating_stats = (
        select(
            ProfessionalReview.worker_id.label("worker_id"),
            func.avg(ProfessionalReview.rating).label("rating"),
            func.count(ProfessionalReview.id).label("review_count"),
        )
        .group_by(ProfessionalReview.worker_id)
        .subquery()
    )
    price_stats = (
        select(
            WorkerService.worker_id.label("worker_id"),
            func.min(WorkerService.price_minor).label("min_price_minor"),
        )
        .where(
            WorkerService.is_active.is_(True),
            WorkerService.currency == currency,
            *(
                [WorkerService.category_id.in_(category_ids)]
                if category_ids is not None
                else []
            ),
        )
        .group_by(WorkerService.worker_id)
        .subquery()
    )

    statement = (
        select(
            WorkerProfile,
            rating_stats.c.rating,
            rating_stats.c.review_count,
            price_stats.c.min_price_minor,
        )
        .join(User, User.id == WorkerProfile.user_id)
        .join(price_stats, price_stats.c.worker_id == WorkerProfile.id)
        .outerjoin(rating_stats, rating_stats.c.worker_id == WorkerProfile.id)
        .where(
            User.is_active.is_(True),
            User.is_verified.is_(True),
            WorkerProfile.is_marketplace_listed.is_(True),
            active_service_query.exists(),
        )
    )

    cleaned_query = query.strip() if query else ""
    if cleaned_query:
        pattern = f"%{cleaned_query}%"
        matching_service = (
            select(WorkerService.id)
            .join(ServiceCategory, ServiceCategory.id == WorkerService.category_id)
            .where(
                WorkerService.worker_id == WorkerProfile.id,
                WorkerService.is_active.is_(True),
                WorkerService.currency == currency,
                or_(
                    WorkerService.title.ilike(pattern),
                    WorkerService.description.ilike(pattern),
                    ServiceCategory.name.ilike(pattern),
                ),
            )
            .exists()
        )
        statement = statement.where(
            or_(
                WorkerProfile.full_name.ilike(pattern),
                WorkerProfile.business_name.ilike(pattern),
                WorkerProfile.bio.ilike(pattern),
                cast(WorkerProfile.skills, String).ilike(pattern),
                matching_service,
            )
        )
    if category_id is not None:
        statement = statement.where(active_service_query.exists())
    if provider_type is not None:
        statement = statement.where(WorkerProfile.provider_type == provider_type)
    if city:
        city_pattern = f"%{city.strip()}%"
        statement = statement.where(
            or_(
                WorkerProfile.location_city.ilike(city_pattern),
                cast(WorkerProfile.service_areas, String).ilike(city_pattern),
            )
        )
    if available_only:
        statement = statement.where(WorkerProfile.is_available.is_(True))
    if min_rating is not None:
        statement = statement.where(rating_stats.c.rating >= min_rating)
    if min_price_minor is not None:
        statement = statement.where(price_stats.c.min_price_minor >= min_price_minor)
    if max_price_minor is not None:
        statement = statement.where(price_stats.c.min_price_minor <= max_price_minor)

    distance = None
    if latitude is not None and longitude is not None:
        distance = _distance_expression(latitude, longitude)
        statement = statement.where(
            WorkerProfile.latitude.is_not(None),
            WorkerProfile.longitude.is_not(None),
        )
        if radius_km is not None:
            statement = statement.where(distance <= radius_km)

    if sort == "nearest" and distance is not None:
        statement = statement.order_by(distance, WorkerProfile.full_name)
    elif sort == "lowest_price":
        statement = statement.order_by(
            price_stats.c.min_price_minor,
            rating_stats.c.rating.desc().nullslast(),
            WorkerProfile.full_name,
        )
    else:
        statement = statement.order_by(
            rating_stats.c.rating.desc().nullslast(),
            rating_stats.c.review_count.desc().nullslast(),
            WorkerProfile.full_name,
        )

    count_statement = select(func.count()).select_from(
        statement.with_only_columns(WorkerProfile.id)
        .order_by(None)
        .subquery()
    )
    total = session.scalar(count_statement) or 0
    rows = session.execute(
        statement.offset((page - 1) * page_size).limit(page_size)
    ).all()

    items = []
    for profile, rating, review_count, min_price in rows:
        latitude_value = profile.latitude
        longitude_value = profile.longitude
        distance_value = (
            _distance_km(
                latitude,
                longitude,
                latitude_value,
                longitude_value,
            )
            if latitude is not None
            and longitude is not None
            and latitude_value is not None
            and longitude_value is not None
            else None
        )
        items.append(
            ProfessionalListing(
                id=profile.id,
                display_name=(
                    profile.business_name
                    if profile.provider_type == "shop" and profile.business_name
                    else profile.full_name
                ),
                provider_type=profile.provider_type,
                business_name=profile.business_name,
                profile_image_url=profile.profile_image_url,
                is_professionally_verified=(
                    profile.verification_status == ProfessionalVerificationStatus.VERIFIED
                ),
                bio=profile.bio,
                experience_years=profile.experience_years,
                skills=profile.skills,
                service_areas=profile.service_areas,
                location_city=profile.location_city,
                approximate_latitude=round(latitude_value, 2) if latitude_value is not None else None,
                approximate_longitude=round(longitude_value, 2) if longitude_value is not None else None,
                is_available=profile.is_available,
                distance_km=round(distance_value, 1) if distance_value is not None else None,
                rating=round(float(rating), 1) if rating is not None else None,
                review_count=int(review_count or 0),
                min_price_minor=int(min_price),
                currency=currency,
            )
        )

    return ProfessionalPage(
        items=items,
        total=int(total),
        page=page,
        page_size=page_size,
    )


def get_professional_detail(
    session: Session,
    worker_id: uuid.UUID,
    currency: str,
) -> ProfessionalDetail:
    rating_stats = session.execute(
        select(
            func.avg(ProfessionalReview.rating),
            func.count(ProfessionalReview.id),
        ).where(ProfessionalReview.worker_id == worker_id)
    ).one()
    profile = session.scalar(
        select(WorkerProfile)
        .join(User, User.id == WorkerProfile.user_id)
        .where(
            WorkerProfile.id == worker_id,
            WorkerProfile.is_marketplace_listed.is_(True),
            User.is_active.is_(True),
            User.is_verified.is_(True),
        )
    )
    if profile is None:
        raise ResourceNotFound("professional", worker_id)

    services_result = session.execute(
        select(WorkerService, ServiceCategory.name, ServiceCategory.slug)
        .join(ServiceCategory, ServiceCategory.id == WorkerService.category_id)
        .where(
            WorkerService.worker_id == worker_id,
            WorkerService.is_active.is_(True),
            ServiceCategory.is_active.is_(True),
        )
        .order_by(WorkerService.currency, WorkerService.price_minor, WorkerService.title)
    ).all()
    min_price = min(
        (
            service.price_minor
            for service, _, _ in services_result
            if service.currency == currency
        ),
        default=None,
    )
    if min_price is None:
        raise ResourceNotFound("professional", worker_id)
    portfolio = session.scalars(
        select(ProfessionalPortfolioItem)
        .where(ProfessionalPortfolioItem.worker_id == worker_id)
        .order_by(ProfessionalPortfolioItem.created_at.desc())
        .limit(30)
    ).all()
    reviews = session.scalars(
        select(ProfessionalReview)
        .where(ProfessionalReview.worker_id == worker_id)
        .order_by(ProfessionalReview.created_at.desc())
        .limit(20)
    ).all()
    avg_rating, review_count = rating_stats
    base = ProfessionalListing(
        id=profile.id,
        display_name=(
            profile.business_name
            if profile.provider_type == "shop" and profile.business_name
            else profile.full_name
        ),
        provider_type=profile.provider_type,
        business_name=profile.business_name,
        profile_image_url=profile.profile_image_url,
        is_professionally_verified=(
            profile.verification_status == ProfessionalVerificationStatus.VERIFIED
        ),
        bio=profile.bio,
        experience_years=profile.experience_years,
        skills=profile.skills,
        service_areas=profile.service_areas,
        location_city=profile.location_city,
        approximate_latitude=round(profile.latitude, 2) if profile.latitude is not None else None,
        approximate_longitude=round(profile.longitude, 2) if profile.longitude is not None else None,
        is_available=profile.is_available,
        distance_km=None,
        rating=round(float(avg_rating), 1) if avg_rating is not None else None,
        review_count=int(review_count or 0),
        min_price_minor=int(min_price),
        currency=currency,
    )
    return ProfessionalDetail(
        **base.model_dump(),
        services=[
            ProfessionalServiceDetail(
                id=service.id,
                category_id=service.category_id,
                category_name=category_name,
                category_slug=category_slug,
                title=service.title,
                description=service.description,
                price_minor=service.price_minor,
                currency=service.currency,
                duration_minutes=service.duration_minutes,
            )
            for service, category_name, category_slug in services_result
        ],
        portfolio=[PortfolioItemRead.model_validate(item) for item in portfolio],
        reviews=[ProfessionalReviewRead.model_validate(review) for review in reviews],
    )


def create_professional_review(
    session: Session,
    user: User,
    request_id: uuid.UUID,
    data: ProfessionalReviewCreate,
) -> ProfessionalReviewRead:
    try:
        with session.begin():
            customer = _customer_profile(session, user)
            request = session.scalar(
                select(ServiceRequest)
                .where(
                    ServiceRequest.id == request_id,
                    ServiceRequest.customer_id == customer.id,
                )
                .with_for_update()
            )
            if request is None:
                raise ResourceNotFound("service request", request_id)
            if request.status != ServiceRequestStatus.COMPLETED or request.worker_id is None:
                raise RequestConflict(
                    "Only a completed service request can be reviewed."
                )
            review = ProfessionalReview(
                worker_id=request.worker_id,
                customer_id=customer.id,
                request_id=request.id,
                rating=data.rating,
                comment=data.comment,
            )
            session.add(review)
            session.flush()
            return ProfessionalReviewRead.model_validate(review)
    except IntegrityError as error:
        raise DatabaseConflict from error


def get_customer_review(
    session: Session,
    user: User,
    request_id: uuid.UUID,
) -> ProfessionalReviewRead | None:
    customer = _customer_profile(session, user)
    request = session.scalar(
        select(ServiceRequest).where(
            ServiceRequest.id == request_id,
            ServiceRequest.customer_id == customer.id,
        )
    )
    if request is None:
        raise ResourceNotFound("service request", request_id)
    review = session.scalar(
        select(ProfessionalReview).where(
            ProfessionalReview.request_id == request_id,
            ProfessionalReview.customer_id == customer.id,
        )
    )
    return ProfessionalReviewRead.model_validate(review) if review else None
