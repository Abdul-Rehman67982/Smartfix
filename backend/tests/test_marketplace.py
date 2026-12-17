from __future__ import annotations

import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.models import (
    CustomerAddress,
    CustomerProfile,
    ProfessionalVerificationStatus,
    ProfessionalReview,
    ServiceCategory,
    ServiceRequest,
    ServiceRequestStatus,
    User,
    WorkerProfile,
)


def _login(client: TestClient, email: str) -> str:
    response = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "test-password-123"},
    )
    assert response.status_code == 200
    return response.json()["csrf_token"]


def _seed_categories(session_factory: sessionmaker[Session]) -> tuple[uuid.UUID, uuid.UUID]:
    parent_id = uuid.uuid4()
    child_id = uuid.uuid4()
    with session_factory.begin() as session:
        session.add_all(
            [
                ServiceCategory(
                    id=parent_id,
                    slug="plumbing-test",
                    name="Plumbing",
                    sort_order=1,
                ),
                ServiceCategory(
                    id=child_id,
                    parent_id=parent_id,
                    slug="leak-repair-test",
                    name="Leak repair",
                    sort_order=2,
                ),
            ]
        )
    return parent_id, child_id


def _create_professional(
    client: TestClient,
    session_factory: sessionmaker[Session],
    category_id: uuid.UUID,
    *,
    email: str,
    price_minor: int,
    latitude: float,
    longitude: float,
    provider_type: str = "individual",
) -> tuple[dict[str, Any], str, uuid.UUID]:
    worker = client.post(
        "/api/v1/workers/register",
        json={
            "email": email,
            "password": "test-password-123",
            "full_name": "Marketplace Worker",
            "phone_number": "555-0190",
            "bio": "Experienced household professional.",
            "skills": ["plumbing"],
            "experience_years": 5,
            "service_areas": ["Test City"],
            "is_available": True,
        },
    )
    assert worker.status_code == 201
    with session_factory.begin() as session:
        profile = session.scalar(
            select(WorkerProfile).where(
                WorkerProfile.id == uuid.UUID(worker.json()["id"])
            )
        )
        assert profile is not None
        account = session.get(User, profile.user_id)
        assert account is not None
        account.is_verified = True

    csrf = _login(client, email)
    service = client.post(
        "/api/v1/workers/me/services",
        headers={"X-CSRF-Token": csrf},
        json={
            "category_id": str(category_id),
            "title": "Faucet leak repair",
            "description": "Diagnose and repair a leaking faucet.",
            "price_minor": price_minor,
            "currency": "PKR",
            "duration_minutes": 60,
        },
    )
    assert service.status_code == 201, service.text
    profile_update: dict[str, Any] = {
        "provider_type": provider_type,
        "location_city": "Test City",
        "latitude": latitude,
        "longitude": longitude,
        "is_marketplace_listed": True,
        "bio": "Experienced household professional.",
    }
    if provider_type == "shop":
        profile_update["business_name"] = "Fixit Local Shop"
    published = client.patch(
        "/api/v1/workers/me/marketplace",
        headers={"X-CSRF-Token": csrf},
        json=profile_update,
    )
    assert published.status_code == 200, published.text
    return worker.json(), csrf, uuid.UUID(service.json()["id"])


def test_customer_self_profile_and_default_address_management(
    api_client: tuple[TestClient, Any, Any],
    create_customer: Any,
) -> None:
    client, _, session_factory = api_client
    customer = create_customer("market-profile@example.com")
    csrf = _login(client, "market-profile@example.com")

    profile = client.get("/api/v1/customers/me")
    assert profile.status_code == 200
    assert profile.json()["id"] == customer["id"]
    assert profile.json()["email"] == "market-profile@example.com"

    addresses = client.get("/api/v1/customers/me/addresses")
    assert addresses.status_code == 200
    assert len(addresses.json()) == 1
    assert addresses.json()[0]["is_default"] is True

    saved = client.post(
        "/api/v1/customers/me/addresses",
        headers={"X-CSRF-Token": csrf},
        json={
            "label": "Office",
            "address": "22 Market Street",
            "city": "Test City",
            "latitude": 24.86,
            "longitude": 67.01,
        },
    )
    assert saved.status_code == 201
    assert saved.json()["is_default"] is False

    selected = client.patch(
        f"/api/v1/customers/me/addresses/{saved.json()['id']}",
        headers={"X-CSRF-Token": csrf},
        json={"is_default": True},
    )
    assert selected.status_code == 200
    rows = client.get("/api/v1/customers/me/addresses").json()
    assert sum(address["is_default"] for address in rows) == 1
    assert next(address for address in rows if address["is_default"])["id"] == saved.json()["id"]

    updated = client.patch(
        "/api/v1/customers/me",
        headers={"X-CSRF-Token": csrf},
        json={"full_name": "Updated Customer", "city": "New City"},
    )
    assert updated.status_code == 200
    default_address = next(
        address
        for address in client.get("/api/v1/customers/me/addresses").json()
        if address["is_default"]
    )
    assert default_address["city"] == "New City"

    deleted = client.delete(
        f"/api/v1/customers/me/addresses/{saved.json()['id']}",
        headers={"X-CSRF-Token": csrf},
    )
    assert deleted.status_code == 204
    remaining = client.get("/api/v1/customers/me/addresses").json()
    assert len(remaining) == 1
    assert remaining[0]["is_default"] is True
    with session_factory() as session:
        leftover = session.scalar(
            select(CustomerAddress).where(
                CustomerAddress.customer_id == uuid.UUID(customer["id"])
            )
        )
        assert leftover is not None
        assert leftover.label == "Home"


def test_customer_address_routes_enforce_role_ownership_and_coordinate_pairs(
    api_client: tuple[TestClient, Any, Any],
    create_customer: Any,
    create_worker: Any,
) -> None:
    client, _, _ = api_client
    create_customer("address-owner@example.com")
    other_customer = create_customer("address-other@example.com")
    customer_csrf = _login(client, "address-owner@example.com")
    worker = create_worker("address-worker@example.com")
    worker_csrf = _login(client, "address-worker@example.com")

    assert client.get("/api/v1/customers/me/addresses").status_code == 403

    customer_csrf = _login(client, "address-owner@example.com")
    address = client.get("/api/v1/customers/me/addresses").json()[0]
    forbidden = client.patch(
        f"/api/v1/customers/me/addresses/{address['id']}",
        headers={"X-CSRF-Token": worker_csrf},
        json={"label": "Changed"},
    )
    assert forbidden.status_code == 403

    cross_owner = client.patch(
        f"/api/v1/customers/me/addresses/{other_customer['id']}",
        headers={"X-CSRF-Token": customer_csrf},
        json={"label": "Changed"},
    )
    assert cross_owner.status_code == 404
    invalid_coordinates = client.post(
        "/api/v1/customers/me/addresses",
        headers={"X-CSRF-Token": customer_csrf},
        json={
            "label": "Invalid",
            "address": "1 Test Street",
            "city": "Test City",
            "latitude": 24.0,
        },
    )
    assert invalid_coordinates.status_code == 422
    null_label = client.patch(
        f"/api/v1/customers/me/addresses/{address['id']}",
        headers={"X-CSRF-Token": customer_csrf},
        json={"label": None},
    )
    assert null_label.status_code == 422
    assert worker["id"]


def test_discovery_filters_sorts_and_returns_privacy_safe_listings(
    api_client: tuple[TestClient, Any, Any],
    create_customer: Any,
) -> None:
    client, _, session_factory = api_client
    customer = create_customer("market-search@example.com")
    customer_csrf = _login(client, "market-search@example.com")
    parent_id, child_id = _seed_categories(session_factory)
    nearby, _, _ = _create_professional(
        client,
        session_factory,
        child_id,
        email="nearby-professional@example.com",
        price_minor=250000,
        latitude=24.8600,
        longitude=67.0100,
    )
    distant, _, _ = _create_professional(
        client,
        session_factory,
        child_id,
        email="distant-shop@example.com",
        price_minor=150000,
        latitude=25.0100,
        longitude=67.2000,
        provider_type="shop",
    )
    customer_csrf = _login(client, "market-search@example.com")

    categories = client.get("/api/v1/marketplace/categories")
    assert categories.status_code == 200
    assert any(category["id"] == str(child_id) for category in categories.json())

    nearest = client.get(
        "/api/v1/marketplace/professionals",
        params={
            "latitude": 24.86,
            "longitude": 67.01,
            "sort": "nearest",
            "category_id": str(parent_id),
            "city": "Test City",
            "page": 1,
            "page_size": 1,
        },
    )
    assert nearest.status_code == 200, nearest.text
    assert nearest.json()["total"] == 2
    listing = nearest.json()["items"][0]
    assert listing["id"] == nearby["id"]
    assert listing["location_city"] == "Test City"
    assert listing["distance_km"] == 0
    assert listing["approximate_latitude"] == 24.86
    assert "email" not in listing
    assert "phone_number" not in listing

    cheapest = client.get(
        "/api/v1/marketplace/professionals",
        params={
            "sort": "lowest_price",
            "provider_type": "shop",
            "max_price_minor": 160000,
            "q": "faucet",
        },
    )
    assert cheapest.status_code == 200, cheapest.text
    assert cheapest.json()["total"] == 1
    assert cheapest.json()["items"][0]["id"] == distant["id"]
    assert cheapest.json()["items"][0]["currency"] == "PKR"

    outside_radius = client.get(
        "/api/v1/marketplace/professionals",
        params={
            "latitude": 24.86,
            "longitude": 67.01,
            "radius_km": 1,
        },
    )
    assert outside_radius.status_code == 200
    assert outside_radius.json()["total"] == 1

    details = client.get(
        f"/api/v1/marketplace/professionals/{nearby['id']}"
    )
    assert details.status_code == 200, details.text
    assert details.json()["services"][0]["category_slug"] == "leak-repair-test"
    assert details.json()["approximate_latitude"] == 24.86
    assert details.json()["is_professionally_verified"] is False
    assert "email" not in details.json()
    assert "phone_number" not in details.json()
    assert "verification_status" not in details.json()
    assert "documents" not in details.json()
    with session_factory.begin() as session:
        profile = session.get(WorkerProfile, uuid.UUID(nearby["id"]))
        assert profile is not None
        profile.verification_status = ProfessionalVerificationStatus.PENDING
    pending_detail = client.get(
        f"/api/v1/marketplace/professionals/{nearby['id']}"
    )
    assert pending_detail.json()["is_professionally_verified"] is False
    with session_factory.begin() as session:
        profile = session.get(WorkerProfile, uuid.UUID(nearby["id"]))
        assert profile is not None
        profile.verification_status = ProfessionalVerificationStatus.VERIFIED
    verified_detail = client.get(
        f"/api/v1/marketplace/professionals/{nearby['id']}"
    )
    assert verified_detail.json()["is_professionally_verified"] is True

    invalid_sort = client.get(
        "/api/v1/marketplace/professionals",
        params={"sort": "nearest"},
    )
    assert invalid_sort.status_code == 422
    assert customer["id"]
    assert customer_csrf


def test_worker_marketplace_mutations_require_owner_and_valid_publication(
    api_client: tuple[TestClient, Any, Any],
    create_worker: Any,
) -> None:
    client, _, session_factory = api_client
    _, child_id = _seed_categories(session_factory)
    first, first_csrf, service_id = _create_professional(
        client,
        session_factory,
        child_id,
        email="service-owner@example.com",
        price_minor=100000,
        latitude=24.86,
        longitude=67.01,
    )
    second = create_worker("service-other@example.com")
    second_csrf = _login(client, "service-other@example.com")

    cross_owner = client.patch(
        f"/api/v1/workers/me/services/{service_id}",
        headers={"X-CSRF-Token": second_csrf},
        json={"price_minor": 1},
    )
    assert cross_owner.status_code == 404
    assert client.get("/api/v1/workers/me/services").status_code == 200

    invalid_publish = client.patch(
        "/api/v1/workers/me/marketplace",
        headers={"X-CSRF-Token": second_csrf},
        json={"is_marketplace_listed": True, "location_city": "Test City"},
    )
    assert invalid_publish.status_code == 422
    null_service_areas = client.patch(
        "/api/v1/workers/me/marketplace",
        headers={"X-CSRF-Token": second_csrf},
        json={"service_areas": None},
    )
    assert null_service_areas.status_code == 422
    assert first["id"]
    assert first_csrf


def test_reviews_require_owned_completed_request_and_are_not_repeatable(
    api_client: tuple[TestClient, Any, Any],
    create_customer: Any,
    create_worker: Any,
) -> None:
    client, _, session_factory = api_client
    customer = create_customer("review-owner@example.com")
    other_customer = create_customer("review-other@example.com")
    worker = create_worker("review-worker@example.com")
    customer_csrf = _login(client, "review-owner@example.com")
    worker_csrf = _login(client, "review-worker@example.com")

    with session_factory.begin() as session:
        customer_profile = session.scalar(
            select(CustomerProfile).where(
                CustomerProfile.id == uuid.UUID(customer["id"])
            )
        )
        worker_profile = session.scalar(
            select(WorkerProfile).where(
                WorkerProfile.id == uuid.UUID(worker["id"])
            )
        )
        assert customer_profile is not None
        assert worker_profile is not None
        completed_request = ServiceRequest(
            customer_id=customer_profile.id,
            worker_id=worker_profile.id,
            description="Repair a leaking tap",
            status=ServiceRequestStatus.COMPLETED,
        )
        session.add(completed_request)
        session.flush()
        completed_request_id = completed_request.id

    customer_csrf = _login(client, "review-owner@example.com")
    accepted_request = client.post(
        "/api/v1/requests",
        headers={"X-CSRF-Token": customer_csrf},
        data={"description": "Another repair"},
    )
    assert accepted_request.status_code == 201

    review = client.post(
        f"/api/v1/requests/{completed_request_id}/review",
        headers={"X-CSRF-Token": customer_csrf},
        json={"rating": 5, "comment": "Arrived on time and fixed it."},
    )
    assert review.status_code == 201, review.text
    saved_review = client.get(
        f"/api/v1/requests/{completed_request_id}/review"
    )
    assert saved_review.status_code == 200
    assert saved_review.json()["rating"] == 5

    repeated = client.post(
        f"/api/v1/requests/{completed_request_id}/review",
        headers={"X-CSRF-Token": customer_csrf},
        json={"rating": 4},
    )
    assert repeated.status_code == 409

    wrong_owner_csrf = _login(client, "review-other@example.com")
    wrong_owner = client.post(
        f"/api/v1/requests/{completed_request_id}/review",
        headers={"X-CSRF-Token": wrong_owner_csrf},
        json={"rating": 1},
    )
    assert wrong_owner.status_code == 404

    customer_csrf = _login(client, "review-owner@example.com")
    invalid_state = client.post(
        f"/api/v1/requests/{accepted_request.json()['id']}/review",
        headers={"X-CSRF-Token": customer_csrf},
        json={"rating": 5},
    )
    assert invalid_state.status_code == 409
    assert worker_csrf
    with session_factory() as session:
        reviews = session.scalars(
            select(ProfessionalReview).where(
                ProfessionalReview.request_id == completed_request_id
            )
        ).all()
        assert len(reviews) == 1
        assert reviews[0].customer_id == uuid.UUID(customer["id"])
        assert other_customer["id"]


def test_direct_booking_stays_with_selected_professional_and_is_idempotent(
    api_client: tuple[TestClient, Any, Any],
    create_customer: Any,
    create_worker: Any,
) -> None:
    client, _, session_factory = api_client
    category_id, _ = _seed_categories(session_factory)
    customer = create_customer("direct-booking-customer@example.com")
    selected, _, service_id = _create_professional(
        client,
        session_factory,
        category_id,
        email="direct-booking-selected@example.com",
        price_minor=25000,
        latitude=24.86,
        longitude=67.01,
    )
    other = create_worker("direct-booking-other@example.com")
    customer_csrf = _login(client, "direct-booking-customer@example.com")
    address = client.get("/api/v1/customers/me/addresses").json()[0]
    idempotency_key = str(uuid.uuid4())
    booking_data = {
        "description": "Repair the leaking kitchen faucet.",
        "requested_professional_id": selected["id"],
        "service_id": str(service_id),
        "address_id": address["id"],
    }

    created = client.post(
        "/api/v1/requests",
        data=booking_data,
        headers={
            "X-CSRF-Token": customer_csrf,
            "Idempotency-Key": idempotency_key,
        },
    )
    assert created.status_code == 201, created.text
    booking = created.json()
    assert booking["status"] == "pending"
    assert booking["requested_professional"]["id"] == selected["id"]
    assert booking["selected_service"]["id"] == str(service_id)
    assert booking["selected_service"]["price_minor"] == 25000
    assert booking["service_city"] == "Test City"
    assert booking["worker"] is None

    repeated = client.post(
        "/api/v1/requests",
        data=booking_data,
        headers={
            "X-CSRF-Token": customer_csrf,
            "Idempotency-Key": idempotency_key,
        },
    )
    assert repeated.status_code == 201, repeated.text
    assert repeated.json()["id"] == booking["id"]

    other_customer = create_customer("direct-booking-other-customer@example.com")
    _login(client, "direct-booking-other-customer@example.com")
    foreign_address = client.get("/api/v1/customers/me/addresses").json()[0]
    customer_csrf = _login(client, "direct-booking-customer@example.com")
    invalid_address = client.post(
        "/api/v1/requests",
        data={**booking_data, "address_id": foreign_address["id"]},
        headers={
            "X-CSRF-Token": customer_csrf,
            "Idempotency-Key": str(uuid.uuid4()),
        },
    )
    assert invalid_address.status_code == 404
    invalid_service = client.post(
        "/api/v1/requests",
        data={**booking_data, "service_id": str(uuid.uuid4())},
        headers={
            "X-CSRF-Token": customer_csrf,
            "Idempotency-Key": str(uuid.uuid4()),
        },
    )
    assert invalid_service.status_code == 422
    invalid_professional = client.post(
        "/api/v1/requests",
        data={**booking_data, "requested_professional_id": str(uuid.uuid4())},
        headers={
            "X-CSRF-Token": customer_csrf,
            "Idempotency-Key": str(uuid.uuid4()),
        },
    )
    assert invalid_professional.status_code == 404

    other_csrf = _login(client, "direct-booking-other@example.com")
    assert client.get("/api/v1/worker/requests").json() == []
    assert client.get(f"/api/v1/requests/{booking['id']}").status_code == 404
    assert client.post(
        f"/api/v1/worker/requests/{booking['id']}/accept",
        headers={"X-CSRF-Token": other_csrf},
    ).status_code == 404
    assert other["id"] != selected["id"]

    selected_csrf = _login(client, "direct-booking-selected@example.com")
    available = client.get("/api/v1/worker/requests")
    assert [request["id"] for request in available.json()] == [booking["id"]]
    accepted = client.post(
        f"/api/v1/worker/requests/{booking['id']}/accept",
        headers={"X-CSRF-Token": selected_csrf},
    )
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["worker"]["id"] == selected["id"]
    assert accepted.json()["requested_professional"]["id"] == selected["id"]

    customer_csrf = _login(client, "direct-booking-customer@example.com")
    history = client.get(f"/api/v1/requests/{booking['id']}/history")
    assert [item["new_status"] for item in history.json()] == [
        "pending",
        "accepted",
    ]
    with session_factory() as session:
        rows = session.scalars(
            select(ServiceRequest).where(
                ServiceRequest.customer_id == uuid.UUID(customer["id"])
            )
        ).all()
        assert len(rows) == 1
        assert other_customer["id"] != customer["id"]
    assert customer_csrf
