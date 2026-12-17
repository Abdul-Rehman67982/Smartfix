from __future__ import annotations

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.models import (
    ServiceRequest,
    ServiceRequestStatus,
    ServiceRequestStatusHistory,
)


REQUESTS_URL = "/api/v1/requests"
WORKER_REQUESTS_URL = "/api/v1/worker/requests"


def _login(client: TestClient, email: str) -> str:
    """Log in and return the CSRF token for lifecycle mutations."""
    response = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "test-password-123"},
    )
    assert response.status_code == 200
    return response.json()["csrf_token"]


def _create_request(client: TestClient, csrf: str) -> str:
    """Create a pending request owned by the currently signed-in customer."""
    response = client.post(
        REQUESTS_URL,
        data={"description": "Lifecycle test request."},
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 201
    return response.json()["id"]


def _accept_request(
    client: TestClient,
    csrf: str,
    request_id: str,
) -> None:
    """Accept a pending request as the currently signed-in worker."""
    response = client.post(
        f"{WORKER_REQUESTS_URL}/{request_id}/accept",
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 200


def _history_count(
    session_factory: sessionmaker[Session],
    request_id: str,
) -> int:
    """Return the lifecycle history row count for one request."""
    with session_factory() as session:
        return len(
            session.scalars(
                select(ServiceRequestStatusHistory).where(
                    ServiceRequestStatusHistory.request_id
                    == uuid.UUID(request_id)
                )
            ).all()
        )


def _request_status(
    session_factory: sessionmaker[Session],
    request_id: str,
) -> ServiceRequestStatus:
    """Return a request's persisted lifecycle status."""
    with session_factory() as session:
        request = session.get(ServiceRequest, uuid.UUID(request_id))
        assert request is not None
        return request.status


def test_assigned_worker_starts_accepted_request(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    create_customer: Any,
    create_worker: Any,
) -> None:
    """An assigned worker can start an accepted request exactly once."""
    client, _, session_factory = api_client
    create_customer("lifecycle-start-owner@example.com")
    create_worker("lifecycle-assigned-worker@example.com")

    customer_csrf = _login(client, "lifecycle-start-owner@example.com")
    request_id = _create_request(client, customer_csrf)

    worker_csrf = _login(client, "lifecycle-assigned-worker@example.com")
    _accept_request(client, worker_csrf, request_id)
    before = _history_count(session_factory, request_id)

    started = client.post(
        f"{REQUESTS_URL}/{request_id}/start",
        headers={"X-CSRF-Token": worker_csrf},
    )
    assert started.status_code == 200
    assert started.json()["status"] == "in_progress"
    assert _history_count(session_factory, request_id) == before + 1

    repeated = client.post(
        f"{REQUESTS_URL}/{request_id}/start",
        headers={"X-CSRF-Token": worker_csrf},
    )
    assert repeated.status_code == 409
    assert _request_status(session_factory, request_id) == (
        ServiceRequestStatus.IN_PROGRESS
    )
    assert _history_count(session_factory, request_id) == before + 1


def test_unassigned_worker_cannot_start_request(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    create_customer: Any,
    create_worker: Any,
) -> None:
    """A worker not assigned to the request cannot start it."""
    client, _, session_factory = api_client
    create_customer("lifecycle-cross-owner@example.com")
    create_worker("lifecycle-assigned@example.com")
    create_worker("lifecycle-unassigned@example.com")

    customer_csrf = _login(client, "lifecycle-cross-owner@example.com")
    request_id = _create_request(client, customer_csrf)

    assigned_csrf = _login(client, "lifecycle-assigned@example.com")
    _accept_request(client, assigned_csrf, request_id)
    before = _history_count(session_factory, request_id)

    unassigned_csrf = _login(client, "lifecycle-unassigned@example.com")
    denied = client.post(
        f"{REQUESTS_URL}/{request_id}/start",
        headers={"X-CSRF-Token": unassigned_csrf},
    )
    assert denied.status_code == 404
    assert _request_status(session_factory, request_id) == (
        ServiceRequestStatus.ACCEPTED
    )
    assert _history_count(session_factory, request_id) == before


def test_customer_cannot_start_request(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    create_customer: Any,
    create_worker: Any,
) -> None:
    """A customer cannot use a worker-only lifecycle endpoint."""
    client, _, session_factory = api_client
    create_customer("lifecycle-start-role-owner@example.com")
    create_worker("lifecycle-start-role-worker@example.com")

    customer_csrf = _login(client, "lifecycle-start-role-owner@example.com")
    request_id = _create_request(client, customer_csrf)
    worker_csrf = _login(client, "lifecycle-start-role-worker@example.com")
    _accept_request(client, worker_csrf, request_id)
    before = _history_count(session_factory, request_id)

    customer_csrf = _login(client, "lifecycle-start-role-owner@example.com")
    denied = client.post(
        f"{REQUESTS_URL}/{request_id}/start",
        headers={"X-CSRF-Token": customer_csrf},
    )
    assert denied.status_code == 403
    assert _request_status(session_factory, request_id) == (
        ServiceRequestStatus.ACCEPTED
    )
    assert _history_count(session_factory, request_id) == before


def test_assigned_worker_submits_completion(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    create_customer: Any,
    create_worker: Any,
) -> None:
    """An assigned worker can submit completion once work is in progress."""
    client, _, session_factory = api_client
    create_customer("lifecycle-submit-owner@example.com")
    create_worker("lifecycle-submit-worker@example.com")

    customer_csrf = _login(client, "lifecycle-submit-owner@example.com")
    request_id = _create_request(client, customer_csrf)
    worker_csrf = _login(client, "lifecycle-submit-worker@example.com")
    _accept_request(client, worker_csrf, request_id)
    assert client.post(
        f"{REQUESTS_URL}/{request_id}/start",
        headers={"X-CSRF-Token": worker_csrf},
    ).status_code == 200

    before = _history_count(session_factory, request_id)
    submitted = client.post(
        f"{REQUESTS_URL}/{request_id}/submit-completion",
        headers={"X-CSRF-Token": worker_csrf},
    )
    assert submitted.status_code == 200
    assert submitted.json()["status"] == "completion_submitted"
    assert _history_count(session_factory, request_id) == before + 1

    repeated = client.post(
        f"{REQUESTS_URL}/{request_id}/submit-completion",
        headers={"X-CSRF-Token": worker_csrf},
    )
    assert repeated.status_code == 409
    assert _request_status(session_factory, request_id) == (
        ServiceRequestStatus.COMPLETION_SUBMITTED
    )
    assert _history_count(session_factory, request_id) == before + 1


def test_unassigned_worker_cannot_submit_completion(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    create_customer: Any,
    create_worker: Any,
) -> None:
    """A worker not assigned to a request cannot submit its completion."""
    client, _, session_factory = api_client
    create_customer("lifecycle-submit-private-owner@example.com")
    create_worker("lifecycle-submit-assigned@example.com")
    create_worker("lifecycle-submit-unassigned@example.com")

    customer_csrf = _login(client, "lifecycle-submit-private-owner@example.com")
    request_id = _create_request(client, customer_csrf)
    assigned_csrf = _login(client, "lifecycle-submit-assigned@example.com")
    _accept_request(client, assigned_csrf, request_id)
    assert client.post(
        f"{REQUESTS_URL}/{request_id}/start",
        headers={"X-CSRF-Token": assigned_csrf},
    ).status_code == 200
    before = _history_count(session_factory, request_id)

    unassigned_csrf = _login(client, "lifecycle-submit-unassigned@example.com")
    denied = client.post(
        f"{REQUESTS_URL}/{request_id}/submit-completion",
        headers={"X-CSRF-Token": unassigned_csrf},
    )
    assert denied.status_code == 404
    assert _request_status(session_factory, request_id) == (
        ServiceRequestStatus.IN_PROGRESS
    )
    assert _history_count(session_factory, request_id) == before


def test_worker_cannot_submit_completion_from_invalid_status(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    create_customer: Any,
    create_worker: Any,
) -> None:
    """Completion submission fails without IN_PROGRESS and adds no history."""
    client, _, session_factory = api_client
    create_customer("lifecycle-invalid-submit-owner@example.com")
    create_worker("lifecycle-invalid-submit-worker@example.com")

    customer_csrf = _login(client, "lifecycle-invalid-submit-owner@example.com")
    request_id = _create_request(client, customer_csrf)
    worker_csrf = _login(client, "lifecycle-invalid-submit-worker@example.com")
    _accept_request(client, worker_csrf, request_id)
    before = _history_count(session_factory, request_id)

    denied = client.post(
        f"{REQUESTS_URL}/{request_id}/submit-completion",
        headers={"X-CSRF-Token": worker_csrf},
    )
    assert denied.status_code == 409
    assert _request_status(session_factory, request_id) == (
        ServiceRequestStatus.ACCEPTED
    )
    assert _history_count(session_factory, request_id) == before


def test_owner_customer_confirms_completion(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    create_customer: Any,
    create_worker: Any,
) -> None:
    """The owning customer can confirm completion exactly once."""
    client, _, session_factory = api_client
    create_customer("lifecycle-confirm-owner@example.com")
    create_worker("lifecycle-confirm-worker@example.com")

    customer_csrf = _login(client, "lifecycle-confirm-owner@example.com")
    request_id = _create_request(client, customer_csrf)
    worker_csrf = _login(client, "lifecycle-confirm-worker@example.com")
    _accept_request(client, worker_csrf, request_id)
    assert client.post(
        f"{REQUESTS_URL}/{request_id}/start",
        headers={"X-CSRF-Token": worker_csrf},
    ).status_code == 200
    assert client.post(
        f"{REQUESTS_URL}/{request_id}/submit-completion",
        headers={"X-CSRF-Token": worker_csrf},
    ).status_code == 200

    customer_csrf = _login(client, "lifecycle-confirm-owner@example.com")
    before = _history_count(session_factory, request_id)
    confirmed = client.post(
        f"{REQUESTS_URL}/{request_id}/confirm-completion",
        headers={"X-CSRF-Token": customer_csrf},
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "completed"
    assert _history_count(session_factory, request_id) == before + 1

    repeated = client.post(
        f"{REQUESTS_URL}/{request_id}/confirm-completion",
        headers={"X-CSRF-Token": customer_csrf},
    )
    assert repeated.status_code == 409
    assert _request_status(session_factory, request_id) == (
        ServiceRequestStatus.COMPLETED
    )
    assert _history_count(session_factory, request_id) == before + 1


def test_another_customer_cannot_confirm_completion(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    create_customer: Any,
    create_worker: Any,
) -> None:
    """A different customer cannot confirm another customer's request."""
    client, _, session_factory = api_client
    create_customer("lifecycle-confirm-owner2@example.com")
    create_customer("lifecycle-confirm-other@example.com")
    create_worker("lifecycle-confirm-worker2@example.com")

    owner_csrf = _login(client, "lifecycle-confirm-owner2@example.com")
    request_id = _create_request(client, owner_csrf)
    worker_csrf = _login(client, "lifecycle-confirm-worker2@example.com")
    _accept_request(client, worker_csrf, request_id)
    assert client.post(
        f"{REQUESTS_URL}/{request_id}/start",
        headers={"X-CSRF-Token": worker_csrf},
    ).status_code == 200
    assert client.post(
        f"{REQUESTS_URL}/{request_id}/submit-completion",
        headers={"X-CSRF-Token": worker_csrf},
    ).status_code == 200

    other_csrf = _login(client, "lifecycle-confirm-other@example.com")
    before = _history_count(session_factory, request_id)
    denied = client.post(
        f"{REQUESTS_URL}/{request_id}/confirm-completion",
        headers={"X-CSRF-Token": other_csrf},
    )
    assert denied.status_code == 404
    assert _request_status(session_factory, request_id) == (
        ServiceRequestStatus.COMPLETION_SUBMITTED
    )
    assert _history_count(session_factory, request_id) == before


def test_worker_cannot_confirm_completion(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    create_customer: Any,
    create_worker: Any,
) -> None:
    """A worker role cannot use the customer confirmation endpoint."""
    client, _, session_factory = api_client
    create_customer("lifecycle-worker-confirm-owner@example.com")
    create_worker("lifecycle-worker-confirm@example.com")

    customer_csrf = _login(client, "lifecycle-worker-confirm-owner@example.com")
    request_id = _create_request(client, customer_csrf)
    worker_csrf = _login(client, "lifecycle-worker-confirm@example.com")
    before = _history_count(session_factory, request_id)

    denied = client.post(
        f"{REQUESTS_URL}/{request_id}/confirm-completion",
        headers={"X-CSRF-Token": worker_csrf},
    )
    assert denied.status_code == 403
    assert _request_status(session_factory, request_id) == (
        ServiceRequestStatus.PENDING
    )
    assert _history_count(session_factory, request_id) == before


def test_missing_authentication_is_rejected(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    create_customer: Any,
    create_worker: Any,
) -> None:
    """Lifecycle mutations require an authenticated active session."""
    client, _, session_factory = api_client
    create_customer("lifecycle-auth-owner@example.com")
    create_worker("lifecycle-auth-worker@example.com")

    customer_csrf = _login(client, "lifecycle-auth-owner@example.com")
    request_id = _create_request(client, customer_csrf)
    worker_csrf = _login(client, "lifecycle-auth-worker@example.com")
    _accept_request(client, worker_csrf, request_id)
    before = _history_count(session_factory, request_id)

    client.cookies.clear()
    assert client.post(
        f"{REQUESTS_URL}/{request_id}/start",
    ).status_code == 401
    assert client.post(
        f"{REQUESTS_URL}/{request_id}/submit-completion",
    ).status_code == 401
    assert client.post(
        f"{REQUESTS_URL}/{request_id}/confirm-completion",
    ).status_code == 401
    assert _history_count(session_factory, request_id) == before


@pytest.mark.parametrize(
    ("endpoint", "starting_status"),
    [
        ("start", "accepted"),
        ("submit-completion", "in_progress"),
        ("confirm-completion", "completion_submitted"),
    ],
)
def test_lifecycle_mutations_reject_missing_and_invalid_csrf(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    create_customer: Any,
    create_worker: Any,
    endpoint: str,
    starting_status: str,
) -> None:
    """Each lifecycle mutation rejects absent or invalid CSRF without changes."""
    client, _, session_factory = api_client
    owner_email = f"lifecycle-csrf-{endpoint}-owner@example.com"
    worker_email = f"lifecycle-csrf-{endpoint}-worker@example.com"
    create_customer(owner_email)
    create_worker(worker_email)

    customer_csrf = _login(client, owner_email)
    request_id = _create_request(client, customer_csrf)
    worker_csrf = _login(client, worker_email)
    _accept_request(client, worker_csrf, request_id)
    if starting_status in {"in_progress", "completion_submitted"}:
        started = client.post(
            f"{REQUESTS_URL}/{request_id}/start",
            headers={"X-CSRF-Token": worker_csrf},
        )
        assert started.status_code == 200
    if starting_status == "completion_submitted":
        submitted = client.post(
            f"{REQUESTS_URL}/{request_id}/submit-completion",
            headers={"X-CSRF-Token": worker_csrf},
        )
        assert submitted.status_code == 200
        _login(client, owner_email)

    path = f"{REQUESTS_URL}/{request_id}/{endpoint}"
    before = _history_count(session_factory, request_id)

    missing_token = client.post(path)
    assert missing_token.status_code == 403
    invalid_token = client.post(path, headers={"X-CSRF-Token": "invalid"})
    assert invalid_token.status_code == 403
    assert _history_count(session_factory, request_id) == before


def test_history_rows_match_successful_status_transitions(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    create_customer: Any,
    create_worker: Any,
) -> None:
    """One complete lifecycle produces the expected status history sequence."""
    client, _, session_factory = api_client
    create_customer("lifecycle-history-owner@example.com")
    create_worker("lifecycle-history-worker@example.com")

    customer_csrf = _login(client, "lifecycle-history-owner@example.com")
    request_id = _create_request(client, customer_csrf)
    worker_csrf = _login(client, "lifecycle-history-worker@example.com")
    _accept_request(client, worker_csrf, request_id)
    assert client.post(
        f"{REQUESTS_URL}/{request_id}/start",
        headers={"X-CSRF-Token": worker_csrf},
    ).status_code == 200
    assert client.post(
        f"{REQUESTS_URL}/{request_id}/submit-completion",
        headers={"X-CSRF-Token": worker_csrf},
    ).status_code == 200
    customer_csrf = _login(client, "lifecycle-history-owner@example.com")
    assert client.post(
        f"{REQUESTS_URL}/{request_id}/confirm-completion",
        headers={"X-CSRF-Token": customer_csrf},
    ).status_code == 200

    with session_factory() as session:
        request = session.scalar(
            select(ServiceRequest).where(
                ServiceRequest.id == uuid.UUID(request_id)
            )
        )
        assert request is not None
        assert request.status == ServiceRequestStatus.COMPLETED
        history = session.scalars(
            select(ServiceRequestStatusHistory)
            .where(ServiceRequestStatusHistory.request_id == uuid.UUID(request_id))
            .order_by(ServiceRequestStatusHistory.created_at)
        ).all()
        assert [row.previous_status for row in history] == [
            None,
            "pending",
            "accepted",
            "in_progress",
            "completion_submitted",
        ]
        assert [row.new_status for row in history] == [
            "pending",
            "accepted",
            "in_progress",
            "completion_submitted",
            "completed",
        ]


def test_history_owner_customer_can_view_initial_history(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    create_customer: Any,
) -> None:
    """The owning customer can read the initial PENDING history entry."""
    client, _, _ = api_client
    create_customer("history-owner@example.com")
    customer_csrf = _login(client, "history-owner@example.com")
    request_id = _create_request(client, customer_csrf)

    response = client.get(f"{REQUESTS_URL}/{request_id}/history")
    assert response.status_code == 200
    body = response.json()
    assert len(body) == 1
    assert body[0]["request_id"] == request_id
    assert body[0]["previous_status"] is None
    assert body[0]["new_status"] == "pending"
    assert uuid.UUID(body[0]["id"])
    assert uuid.UUID(body[0]["changed_by_user_id"])
    assert body[0]["created_at"]
    assert set(body[0]) == {
        "id",
        "request_id",
        "previous_status",
        "new_status",
        "changed_by_user_id",
        "created_at",
    }


def test_history_assigned_worker_can_view_history(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    create_customer: Any,
    create_worker: Any,
) -> None:
    """A worker assigned to the request can read lifecycle history."""
    client, _, _ = api_client
    create_customer("history-assigned-owner@example.com")
    create_worker("history-assigned-worker@example.com")

    customer_csrf = _login(client, "history-assigned-owner@example.com")
    request_id = _create_request(client, customer_csrf)
    worker_csrf = _login(client, "history-assigned-worker@example.com")
    _accept_request(client, worker_csrf, request_id)

    response = client.get(f"{REQUESTS_URL}/{request_id}/history")
    assert response.status_code == 200
    assert [item["new_status"] for item in response.json()] == [
        "pending",
        "accepted",
    ]


def test_history_unassigned_worker_and_other_customer_are_denied(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    create_customer: Any,
    create_worker: Any,
) -> None:
    """Unassigned workers and unrelated customers receive 404 history access."""
    client, _, _ = api_client
    create_customer("history-private-owner@example.com")
    create_customer("history-private-other@example.com")
    create_worker("history-assigned-worker2@example.com")
    create_worker("history-unassigned-worker@example.com")

    owner_csrf = _login(client, "history-private-owner@example.com")
    request_id = _create_request(client, owner_csrf)
    assigned_csrf = _login(client, "history-assigned-worker2@example.com")
    _accept_request(client, assigned_csrf, request_id)

    unassigned_csrf = _login(client, "history-unassigned-worker@example.com")
    assert unassigned_csrf
    assert client.get(
        f"{REQUESTS_URL}/{request_id}/history",
    ).status_code == 404

    other_csrf = _login(client, "history-private-other@example.com")
    assert other_csrf
    assert client.get(
        f"{REQUESTS_URL}/{request_id}/history",
    ).status_code == 404


def test_history_missing_request_returns_not_found(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    create_customer: Any,
) -> None:
    """A nonexistent request ID returns 404."""
    client, _, _ = api_client
    create_customer("history-missing-owner@example.com")
    _login(client, "history-missing-owner@example.com")

    response = client.get(
        f"{REQUESTS_URL}/{uuid.uuid4()}/history",
    )
    assert response.status_code == 404


def test_history_is_chronological_oldest_first(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    create_customer: Any,
    create_worker: Any,
) -> None:
    """History is returned oldest first through a complete lifecycle."""
    client, _, _ = api_client
    create_customer("history-order-owner@example.com")
    create_worker("history-order-worker@example.com")

    customer_csrf = _login(client, "history-order-owner@example.com")
    request_id = _create_request(client, customer_csrf)
    worker_csrf = _login(client, "history-order-worker@example.com")
    _accept_request(client, worker_csrf, request_id)
    assert client.post(
        f"{REQUESTS_URL}/{request_id}/start",
        headers={"X-CSRF-Token": worker_csrf},
    ).status_code == 200
    assert client.post(
        f"{REQUESTS_URL}/{request_id}/submit-completion",
        headers={"X-CSRF-Token": worker_csrf},
    ).status_code == 200
    customer_csrf = _login(client, "history-order-owner@example.com")
    assert client.post(
        f"{REQUESTS_URL}/{request_id}/confirm-completion",
        headers={"X-CSRF-Token": customer_csrf},
    ).status_code == 200

    response = client.get(f"{REQUESTS_URL}/{request_id}/history")
    assert response.status_code == 200
    body = response.json()
    assert [item["new_status"] for item in body] == [
        "pending",
        "accepted",
        "in_progress",
        "completion_submitted",
        "completed",
    ]
    history_fields = {
        "id",
        "request_id",
        "previous_status",
        "new_status",
        "changed_by_user_id",
        "created_at",
    }
    assert all(set(item) == history_fields for item in body)
    timestamps = [item["created_at"] for item in body]
    assert timestamps == sorted(timestamps)
