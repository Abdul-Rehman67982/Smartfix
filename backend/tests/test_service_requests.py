from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
import threading
import uuid
from typing import Any

from fastapi.testclient import TestClient
from PIL import Image
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.db.base import Base
from app.models import (
    CustomerProfile,
    ServiceRequest,
    ServiceRequestStatus,
    ServiceRequestStatusHistory,
    User,
    UserRole,
    WorkerProfile,
)
from app.services.errors import RequestConflict
from app.services.requests import accept_request

REQUESTS_URL = "/api/v1/requests"
WORKER_REQUESTS_URL = "/api/v1/worker/requests"


def _login(client: TestClient, email: str) -> str:
    """Log in and return the CSRF token used by later write requests."""
    response = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "test-password-123"},
    )
    assert response.status_code == 200
    return response.json()["csrf_token"]


def _create_request(
    client: TestClient,
    csrf_token: str,
    *,
    description: str = "The washing machine is leaking water.",
    files: list[tuple[str, tuple[str, bytes, str]]] | None = None,
    extra_data: dict[str, str] | None = None,
):
    """Submit a service request with optional form fields and file uploads."""
    data = {"description": description, **(extra_data or {})}
    return client.post(
        REQUESTS_URL,
        data=data,
        files=files,
        headers={"X-CSRF-Token": csrf_token},
    )


def _request_history_statuses(
    session_factory: sessionmaker[Session],
    request_id: str,
) -> list[tuple[str | None, str]]:
    """Return one request's stored status-history transitions in order."""
    with session_factory() as session:
        history = session.scalars(
            select(ServiceRequestStatusHistory)
            .where(
                ServiceRequestStatusHistory.request_id == uuid.UUID(request_id)
            )
            .order_by(
                ServiceRequestStatusHistory.created_at,
                ServiceRequestStatusHistory.id,
            )
        ).all()
        return [
            (entry.previous_status, entry.new_status) for entry in history
        ]


def _request_status(
    session_factory: sessionmaker[Session],
    request_id: str,
) -> ServiceRequestStatus:
    """Return a request's persisted lifecycle status."""
    with session_factory() as session:
        request = session.get(ServiceRequest, uuid.UUID(request_id))
        assert request is not None
        return request.status


def _png_bytes() -> bytes:
    """Create a small valid PNG for image upload tests."""
    image = Image.new("RGB", (4, 4), color="blue")
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def test_customer_request_ownership_and_cancellation(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    create_customer: Any,
    create_worker: Any,
) -> None:
    """Check that customers only see their requests and can cancel pending ones."""
    client, _, session_factory = api_client
    owner = create_customer("request-owner@example.com")
    other = create_customer("request-other@example.com")
    create_worker("request-cancel-worker@example.com")

    owner_csrf = _login(client, "request-owner@example.com")
    created = _create_request(
        client,
        owner_csrf,
        extra_data={"customer_id": str(other["id"])},
    )
    assert created.status_code == 201
    created_body = created.json()
    assert created_body["status"] == "pending"
    assert created_body["description"] == "The washing machine is leaking water."
    assert "customer_id" not in created_body
    request_id = created_body["id"]
    initial_history = [(None, "pending")]
    assert (
        _request_history_statuses(session_factory, request_id) == initial_history
    )

    assert [
        item["id"]
        for item in client.get(f"{REQUESTS_URL}/my").json()
    ] == [request_id]

    worker_csrf = _login(client, "request-cancel-worker@example.com")
    assert client.post(
        f"{REQUESTS_URL}/{request_id}/cancel",
        headers={"X-CSRF-Token": worker_csrf},
    ).status_code == 403
    assert (
        _request_history_statuses(session_factory, request_id) == initial_history
    )

    other_csrf = _login(client, "request-other@example.com")
    assert client.get(f"{REQUESTS_URL}/{request_id}").status_code == 404
    assert client.post(
        f"{REQUESTS_URL}/{request_id}/cancel",
        headers={"X-CSRF-Token": other_csrf},
    ).status_code == 404
    assert (
        _request_history_statuses(session_factory, request_id) == initial_history
    )
    assert _request_status(session_factory, request_id) == ServiceRequestStatus.PENDING

    owner_csrf = _login(client, "request-owner@example.com")
    cancelled = client.post(
        f"{REQUESTS_URL}/{request_id}/cancel",
        headers={"X-CSRF-Token": owner_csrf},
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    cancelled_history = initial_history + [("pending", "cancelled")]
    assert (
        _request_history_statuses(session_factory, request_id) == cancelled_history
    )
    assert client.post(
        f"{REQUESTS_URL}/{request_id}/cancel",
        headers={"X-CSRF-Token": owner_csrf},
    ).status_code == 409
    assert (
        _request_history_statuses(session_factory, request_id) == cancelled_history
    )
    assert _request_status(session_factory, request_id) == ServiceRequestStatus.CANCELLED
    assert owner["id"] != other["id"]


def test_workers_reject_accept_and_customer_sees_assignment(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    create_customer: Any,
    create_worker: Any,
) -> None:
    """Check worker request discovery, rejection, assignment, and visibility."""
    client, _, session_factory = api_client
    create_customer("assignment-customer@example.com")
    first_worker = create_worker("first-worker@example.com")
    second_worker = create_worker("second-worker@example.com")

    customer_csrf = _login(client, "assignment-customer@example.com")
    created = _create_request(client, customer_csrf)
    assert created.status_code == 201
    request_id = created.json()["id"]
    initial_history = [(None, "pending")]
    assert (
        _request_history_statuses(session_factory, request_id) == initial_history
    )

    customer_accept = client.post(
        f"{WORKER_REQUESTS_URL}/{request_id}/accept",
        headers={"X-CSRF-Token": customer_csrf},
    )
    assert customer_accept.status_code == 403
    assert (
        _request_history_statuses(session_factory, request_id) == initial_history
    )
    assert _request_status(session_factory, request_id) == ServiceRequestStatus.PENDING

    first_csrf = _login(client, "first-worker@example.com")
    available = client.get(WORKER_REQUESTS_URL)
    assert available.status_code == 200
    assert [item["id"] for item in available.json()] == [request_id]
    assert client.get(f"{REQUESTS_URL}/{request_id}").status_code == 200

    rejected = client.post(
        f"{WORKER_REQUESTS_URL}/{request_id}/reject",
        headers={"X-CSRF-Token": first_csrf},
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "pending"
    assert client.post(
        f"{WORKER_REQUESTS_URL}/{request_id}/reject",
        headers={"X-CSRF-Token": first_csrf},
    ).status_code == 200
    assert client.get(WORKER_REQUESTS_URL).json() == []

    second_csrf = _login(client, "second-worker@example.com")
    assert [item["id"] for item in client.get(WORKER_REQUESTS_URL).json()] == [
        request_id
    ]
    accepted = client.post(
        f"{WORKER_REQUESTS_URL}/{request_id}/accept",
        headers={"X-CSRF-Token": second_csrf},
    )
    assert accepted.status_code == 200
    accepted_body = accepted.json()
    assert accepted_body["status"] == "accepted"
    assert accepted_body["worker"] == {
        "id": second_worker["id"],
        "full_name": "Test Worker",
    }
    assert [
        item["id"]
        for item in client.get(f"{WORKER_REQUESTS_URL}/my").json()
    ] == [request_id]
    assert client.get(WORKER_REQUESTS_URL).json() == []

    customer_csrf = _login(client, "assignment-customer@example.com")
    customer_view = client.get(f"{REQUESTS_URL}/{request_id}")
    assert customer_view.status_code == 200
    assert customer_view.json()["worker"]["id"] == second_worker["id"]
    assert client.post(
        f"{REQUESTS_URL}/{request_id}/cancel",
        headers={"X-CSRF-Token": customer_csrf},
    ).status_code == 409

    first_csrf = _login(client, "first-worker@example.com")
    assert client.get(f"{REQUESTS_URL}/{request_id}").status_code == 404
    assert client.post(
        f"{WORKER_REQUESTS_URL}/{request_id}/accept",
        headers={"X-CSRF-Token": first_csrf},
    ).status_code == 409
    assert first_worker["id"] != second_worker["id"]
    assert customer_csrf

    accepted_history = initial_history + [("pending", "accepted")]
    assert (
        _request_history_statuses(session_factory, request_id) == accepted_history
    )
    with session_factory() as session:
        persisted_request = session.get(ServiceRequest, uuid.UUID(request_id))
        assert persisted_request is not None
        assert persisted_request.status == ServiceRequestStatus.ACCEPTED
        assert str(persisted_request.worker_id) == second_worker["id"]


def test_private_image_and_optional_audio_uploads(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    create_customer: Any,
    create_worker: Any,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Check upload storage and that only permitted users can view images."""
    client, _, session_factory = api_client
    create_customer("upload-customer@example.com")
    csrf_token = _login(client, "upload-customer@example.com")
    monkeypatch.setattr(settings, "request_upload_dir", tmp_path)

    image_bytes = _png_bytes()
    created = _create_request(
        client,
        csrf_token,
        files=[
            ("images", ("machine.png", image_bytes, "image/png")),
            ("audio", ("voice.mp3", b"ID3" + bytes(32), "audio/mpeg")),
        ],
    )
    assert created.status_code == 201
    body = created.json()
    assert body["has_audio"] is True
    assert len(body["images"]) == 1
    image = body["images"][0]
    image_response = client.get(image["url"])
    assert image_response.status_code == 200
    assert image_response.content == image_bytes
    assert image_response.headers["cache-control"] == "private, no-store"
    assert image_response.headers["x-content-type-options"] == "nosniff"

    create_worker("image-view-worker@example.com")
    _login(client, "image-view-worker@example.com")
    assert client.get(image["url"]).status_code == 200

    with session_factory() as session:
        request = session.scalar(
            select(ServiceRequest).where(ServiceRequest.id == uuid.UUID(body["id"]))
        )
        assert request is not None
        assert request.audio_storage_key is not None
        assert (tmp_path / request.audio_storage_key).is_file()

    create_customer("other-upload-customer@example.com")
    _login(client, "other-upload-customer@example.com")
    assert client.get(image["url"]).status_code == 404


def test_invalid_and_oversized_uploads_are_rejected(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    create_customer: Any,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Reject invalid image data and uploads that exceed configured limits."""
    client, _, _ = api_client
    create_customer("upload-validation@example.com")
    csrf_token = _login(client, "upload-validation@example.com")
    monkeypatch.setattr(settings, "request_upload_dir", tmp_path)

    invalid = _create_request(
        client,
        csrf_token,
        files=[("images", ("not-image.png", b"not an image", "image/png"))],
    )
    assert invalid.status_code == 415
    assert invalid.json()["error"]["code"] == "invalid_upload"

    monkeypatch.setattr(settings, "request_image_max_bytes", 16)
    oversized = _create_request(
        client,
        csrf_token,
        files=[("images", ("large.png", _png_bytes(), "image/png"))],
    )
    assert oversized.status_code == 413
    assert oversized.json()["error"]["code"] == "upload_too_large"
    assert list(tmp_path.iterdir()) == []


def test_role_authentication_and_csrf_permissions(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    create_customer: Any,
    create_worker: Any,
) -> None:
    """Check that request routes enforce account roles and CSRF protection."""
    client, _, _ = api_client
    assert client.get(f"{REQUESTS_URL}/my").status_code == 401
    customer = create_customer("role-customer@example.com")
    create_worker("role-worker@example.com")

    customer_csrf = _login(client, "role-customer@example.com")
    assert client.get(WORKER_REQUESTS_URL).status_code == 403
    assert _create_request(client, "").status_code == 403

    worker_csrf = _login(client, "role-worker@example.com")
    assert client.get(f"{REQUESTS_URL}/{customer['id']}").status_code == 404
    assert client.post(
        f"{REQUESTS_URL}/{uuid.uuid4()}/cancel",
        headers={"X-CSRF-Token": worker_csrf},
    ).status_code == 403
    assert client.post(
        f"{WORKER_REQUESTS_URL}/{uuid.uuid4()}/accept",
        headers={"X-CSRF-Token": customer_csrf},
    ).status_code == 403


def test_only_one_worker_can_accept_a_request_concurrently(tmp_path: Path) -> None:
    """Ensure concurrent workers cannot both accept the same request."""
    database_path = tmp_path / "concurrent-acceptance.sqlite"
    engine = create_engine(
        f"sqlite+pysqlite:///{database_path}",
        connect_args={"timeout": 10},
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, class_=Session, expire_on_commit=False)

    with factory.begin() as session:
        customer_user = User(
            email="concurrent-customer@example.com",
            password_hash="not-used",
            role=UserRole.CUSTOMER,
        )
        worker_users = [
            User(
                email=f"concurrent-worker-{index}@example.com",
                password_hash="not-used",
                role=UserRole.WORKER,
            )
            for index in range(2)
        ]
        session.add_all([customer_user, *worker_users])
        session.flush()
        customer_profile = CustomerProfile(
            user_id=customer_user.id,
            full_name="Concurrent Customer",
            phone_number="555-0100",
            address="100 Test Street",
            city="Test City",
        )
        worker_profiles = [
            WorkerProfile(
                user_id=worker.id,
                full_name=f"Worker {index}",
                phone_number=f"555-010{index}",
                skills=[],
                experience_years=0,
                service_areas=[],
                is_available=True,
            )
            for index, worker in enumerate(worker_users)
        ]
        session.add_all([customer_profile, *worker_profiles])
        session.flush()
        service_request = ServiceRequest(
            customer_id=customer_profile.id,
            description="Concurrent acceptance test.",
            status=ServiceRequestStatus.PENDING,
        )
        session.add(service_request)
        session.flush()
        request_id = service_request.id
        worker_ids = [worker.id for worker in worker_users]
        worker_profile_ids = [worker.id for worker in worker_profiles]

    barrier = threading.Barrier(2)

    def attempt_acceptance(worker_id: uuid.UUID) -> str:
        """Try to accept the request and return the resulting outcome."""
        barrier.wait()
        user = User(
            id=worker_id,
            email="unused@example.com",
            password_hash="not-used",
            role=UserRole.WORKER,
        )
        with factory() as session:
            try:
                accept_request(session, user, request_id)
                return "accepted"
            except RequestConflict:
                return "conflict"

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            outcomes = list(executor.map(attempt_acceptance, worker_ids))

        assert sorted(outcomes) == ["accepted", "conflict"]
        with factory() as session:
            accepted_request = session.get(ServiceRequest, request_id)
            assert accepted_request is not None
            assert accepted_request.status == ServiceRequestStatus.ACCEPTED
            assert accepted_request.worker_id in worker_profile_ids
    finally:
        engine.dispose()
