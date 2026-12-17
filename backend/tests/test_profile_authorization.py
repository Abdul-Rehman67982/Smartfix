from __future__ import annotations

import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.models import CustomerProfile, WorkerProfile


def _login(client: TestClient, email: str) -> str:
    """Log in and return the CSRF token for protected profile operations."""
    response = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "test-password-123"},
    )
    assert response.status_code == 200
    return response.json()["csrf_token"]


def _customer_update() -> dict[str, str]:
    """Return a valid full customer update payload."""
    return {
        "email": "changed-customer@example.com",
        "full_name": "Changed Customer",
        "phone_number": "555-0199",
        "address": "200 Changed Street",
        "city": "Changed City",
    }


def _worker_update() -> dict[str, Any]:
    """Return a valid full worker update payload."""
    return {
        "email": "changed-worker@example.com",
        "full_name": "Changed Worker",
        "phone_number": "555-0198",
        "bio": "Updated worker bio",
        "skills": ["electrical"],
        "experience_years": 3,
        "service_areas": ["Lahore"],
        "is_available": True,
    }


def test_customer_own_profile_operations(
    api_client: tuple[TestClient, Any, Any],
    create_customer: Any,
) -> None:
    """A customer can read and update their own profile."""
    client, _, _ = api_client
    profile = create_customer("own-customer@example.com")
    csrf = _login(client, "own-customer@example.com")

    own_read = client.get(f"/api/v1/customers/{profile['id']}")
    assert own_read.status_code == 200

    updated = client.put(
        f"/api/v1/customers/{profile['id']}",
        json={**_customer_update(), "email": "own-customer@example.com"},
        headers={"X-CSRF-Token": csrf},
    )
    assert updated.status_code == 200
    assert updated.json()["full_name"] == "Changed Customer"

    patched = client.patch(
        f"/api/v1/customers/{profile['id']}",
        json={"phone_number": "555-0188"},
        headers={"X-CSRF-Token": csrf},
    )
    assert patched.status_code == 200
    assert patched.json()["phone_number"] == "555-0188"


def test_customer_cannot_access_another_customer(
    api_client: tuple[TestClient, Any, Any],
    create_customer: Any,
) -> None:
    """Another customer's UUID does not grant read or write access."""
    client, _, _ = api_client
    create_customer("customer-owner@example.com")
    other = create_customer("customer-other@example.com")
    csrf = _login(client, "customer-owner@example.com")

    assert client.get(
        f"/api/v1/customers/{other['id']}"
    ).status_code == 404
    assert client.put(
        f"/api/v1/customers/{other['id']}",
        json=_customer_update(),
        headers={"X-CSRF-Token": csrf},
    ).status_code == 404
    assert client.delete(
        f"/api/v1/customers/{other['id']}",
        headers={"X-CSRF-Token": csrf},
    ).status_code == 404


def test_customer_can_delete_only_own_profile(
    api_client: tuple[TestClient, Any, Any],
    create_customer: Any,
) -> None:
    """A customer's own account deletion remains valid."""
    client, _, _ = api_client
    profile = create_customer("delete-customer@example.com")
    csrf = _login(client, "delete-customer@example.com")

    deleted = client.delete(
        f"/api/v1/customers/{profile['id']}",
        headers={"X-CSRF-Token": csrf},
    )
    assert deleted.status_code == 204
    assert client.get(f"/api/v1/customers/{profile['id']}").status_code == 401


def test_worker_own_profile_operations(
    api_client: tuple[TestClient, Any, Any],
    create_worker: Any,
) -> None:
    """A worker can read and update their own profile."""
    client, _, _ = api_client
    profile = create_worker("own-worker@example.com")
    csrf = _login(client, "own-worker@example.com")

    own_read = client.get(f"/api/v1/workers/{profile['id']}")
    assert own_read.status_code == 200

    updated = client.put(
        f"/api/v1/workers/{profile['id']}",
        json={**_worker_update(), "email": "own-worker@example.com"},
        headers={"X-CSRF-Token": csrf},
    )
    assert updated.status_code == 200
    assert updated.json()["full_name"] == "Changed Worker"


def test_worker_cannot_modify_another_worker(
    api_client: tuple[TestClient, Any, Any],
    create_worker: Any,
) -> None:
    """Another worker's UUID does not grant read or write access."""
    client, _, _ = api_client
    create_worker("worker-owner@example.com")
    other = create_worker("worker-other@example.com")
    csrf = _login(client, "worker-owner@example.com")

    assert client.get(
        f"/api/v1/workers/{other['id']}"
    ).status_code == 404
    assert client.put(
        f"/api/v1/workers/{other['id']}",
        json=_worker_update(),
        headers={"X-CSRF-Token": csrf},
    ).status_code == 404
    assert client.delete(
        f"/api/v1/workers/{other['id']}",
        headers={"X-CSRF-Token": csrf},
    ).status_code == 404


def test_cross_role_profile_access_is_denied(
    api_client: tuple[TestClient, Any, Any],
    create_customer: Any,
    create_worker: Any,
) -> None:
    """Customers and workers cannot read or modify the other role's profiles."""
    client, _, _ = api_client
    customer = create_customer("cross-customer@example.com")
    worker = create_worker("cross-worker@example.com")

    customer_csrf = _login(client, "cross-customer@example.com")
    assert client.get(
        f"/api/v1/workers/{worker['id']}"
    ).status_code == 404
    assert client.put(
        f"/api/v1/workers/{worker['id']}",
        json=_worker_update(),
        headers={"X-CSRF-Token": customer_csrf},
    ).status_code == 404

    worker_csrf = _login(client, "cross-worker@example.com")
    assert client.get(
        f"/api/v1/customers/{customer['id']}"
    ).status_code == 404
    assert client.put(
        f"/api/v1/customers/{customer['id']}",
        json=_customer_update(),
        headers={"X-CSRF-Token": worker_csrf},
    ).status_code == 404


def test_profile_reads_require_authentication(
    api_client: tuple[TestClient, Any, Any],
    create_customer: Any,
    create_worker: Any,
) -> None:
    """Unauthenticated users cannot read private profile details."""
    client, _, _ = api_client
    customer = create_customer("anonymous-customer@example.com")
    worker = create_worker("anonymous-worker@example.com")

    assert client.get(
        f"/api/v1/customers/{customer['id']}"
    ).status_code == 401
    assert client.get(
        f"/api/v1/workers/{worker['id']}"
    ).status_code == 401


def test_nonexistent_profile_ids_return_not_found(
    api_client: tuple[TestClient, Any, Any],
    create_customer: Any,
) -> None:
    """Missing profile IDs return 404 for reads and mutations."""
    client, _, _ = api_client
    create_customer("missing-profile-customer@example.com")
    csrf = _login(client, "missing-profile-customer@example.com")
    missing = uuid.uuid4()

    assert client.get(
        f"/api/v1/customers/{missing}"
    ).status_code == 404
    assert client.put(
        f"/api/v1/customers/{missing}",
        json=_customer_update(),
        headers={"X-CSRF-Token": csrf},
    ).status_code == 404
    assert client.delete(
        f"/api/v1/customers/{missing}",
        headers={"X-CSRF-Token": csrf},
    ).status_code == 404


def test_worker_delete_own_profile(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    create_worker: Any,
) -> None:
    """A worker can delete their own profile and account."""
    client, _, _ = api_client
    profile = create_worker("delete-worker@example.com")
    csrf = _login(client, "delete-worker@example.com")

    deleted = client.delete(
        f"/api/v1/workers/{profile['id']}",
        headers={"X-CSRF-Token": csrf},
    )
    assert deleted.status_code == 204
    assert client.get(f"/api/v1/workers/{profile['id']}").status_code == 401


def test_customer_cannot_delete_worker_profile(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    create_customer: Any,
    create_worker: Any,
) -> None:
    """A customer cannot delete a worker profile."""
    client, _, session_factory = api_client
    create_customer("customer-delete-worker@example.com")
    worker = create_worker("worker-delete-target@example.com")
    csrf = _login(client, "customer-delete-worker@example.com")

    denied = client.delete(
        f"/api/v1/workers/{worker['id']}",
        headers={"X-CSRF-Token": csrf},
    )
    assert denied.status_code == 404

    with session_factory() as session:
        target = session.scalar(
            select(WorkerProfile).where(
                WorkerProfile.id == uuid.UUID(worker["id"])
            )
        )
        assert target is not None
        assert target.full_name == "Test Worker"


def test_worker_cannot_delete_customer_profile(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    create_customer: Any,
    create_worker: Any,
) -> None:
    """A worker cannot delete a customer profile."""
    client, _, session_factory = api_client
    customer = create_customer("customer-delete-target@example.com")
    create_worker("worker-delete-customer@example.com")
    csrf = _login(client, "worker-delete-customer@example.com")

    denied = client.delete(
        f"/api/v1/customers/{customer['id']}",
        headers={"X-CSRF-Token": csrf},
    )
    assert denied.status_code == 404

    with session_factory() as session:
        target = session.scalar(
            select(CustomerProfile).where(
                CustomerProfile.id == uuid.UUID(customer["id"])
            )
        )
        assert target is not None
        assert target.full_name == "Test Customer"


def test_customer_patch_cannot_modify_another_customer(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    create_customer: Any,
) -> None:
    """A customer cannot patch another customer's profile."""
    client, _, session_factory = api_client
    create_customer("customer-patch-owner@example.com")
    target = create_customer("customer-patch-target@example.com")
    csrf = _login(client, "customer-patch-owner@example.com")

    denied = client.patch(
        f"/api/v1/customers/{target['id']}",
        json={"full_name": "Unauthorized Change"},
        headers={"X-CSRF-Token": csrf},
    )
    assert denied.status_code == 404

    with session_factory() as session:
        unchanged = session.scalar(
            select(CustomerProfile).where(
                CustomerProfile.id == uuid.UUID(target["id"])
            )
        )
        assert unchanged is not None
        assert unchanged.full_name == "Test Customer"


def test_worker_cannot_put_another_worker(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    create_worker: Any,
) -> None:
    """A worker cannot replace another worker's profile."""
    client, _, session_factory = api_client
    create_worker("worker-put-owner@example.com")
    target = create_worker("worker-put-target@example.com")
    csrf = _login(client, "worker-put-owner@example.com")

    denied = client.put(
        f"/api/v1/workers/{target['id']}",
        json=_worker_update(),
        headers={"X-CSRF-Token": csrf},
    )
    assert denied.status_code == 404

    with session_factory() as session:
        unchanged = session.scalar(
            select(WorkerProfile).where(
                WorkerProfile.id == uuid.UUID(target["id"])
            )
        )
        assert unchanged is not None
        assert unchanged.full_name == "Test Worker"
        assert unchanged.phone_number == "555-0101"
        assert unchanged.skills == []


def test_worker_cannot_delete_another_worker(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    create_worker: Any,
) -> None:
    """A worker cannot delete another worker's profile."""
    client, _, session_factory = api_client
    create_worker("worker-delete-owner@example.com")
    target = create_worker("worker-delete-target@example.com")
    csrf = _login(client, "worker-delete-owner@example.com")

    denied = client.delete(
        f"/api/v1/workers/{target['id']}",
        headers={"X-CSRF-Token": csrf},
    )
    assert denied.status_code == 404

    with session_factory() as session:
        unchanged = session.scalar(
            select(WorkerProfile).where(
                WorkerProfile.id == uuid.UUID(target["id"])
            )
        )
        assert unchanged is not None
        assert unchanged.full_name == "Test Worker"


def test_worker_mutations_against_nonexistent_profile_ids(
    api_client: tuple[TestClient, Any, Any],
    create_worker: Any,
) -> None:
    """Worker PUT and DELETE return 404 for nonexistent profile IDs."""
    client, _, _ = api_client
    create_worker("worker-missing-owner@example.com")
    csrf = _login(client, "worker-missing-owner@example.com")
    missing = uuid.uuid4()

    assert client.put(
        f"/api/v1/workers/{missing}",
        json=_worker_update(),
        headers={"X-CSRF-Token": csrf},
    ).status_code == 404
    assert client.delete(
        f"/api/v1/workers/{missing}",
        headers={"X-CSRF-Token": csrf},
    ).status_code == 404


def test_unauthenticated_profile_mutations(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    create_customer: Any,
    create_worker: Any,
) -> None:
    """Unauthenticated PUT, PATCH, and DELETE requests are rejected."""
    client, _, session_factory = api_client
    customer = create_customer("unauth-customer-target@example.com")
    worker = create_worker("unauth-worker-target@example.com")

    assert client.put(
        f"/api/v1/customers/{customer['id']}",
        json=_customer_update(),
    ).status_code == 401
    assert client.patch(
        f"/api/v1/customers/{customer['id']}",
        json={"full_name": "Unauthorized Change"},
    ).status_code == 401
    assert client.delete(
        f"/api/v1/customers/{customer['id']}",
    ).status_code == 401
    assert client.put(
        f"/api/v1/workers/{worker['id']}",
        json=_worker_update(),
    ).status_code == 401
    assert client.delete(
        f"/api/v1/workers/{worker['id']}",
    ).status_code == 401

    with session_factory() as session:
        unchanged_customer = session.scalar(
            select(CustomerProfile).where(
                CustomerProfile.id == uuid.UUID(customer["id"])
            )
        )
        unchanged_worker = session.scalar(
            select(WorkerProfile).where(
                WorkerProfile.id == uuid.UUID(worker["id"])
            )
        )
        assert unchanged_customer is not None
        assert unchanged_customer.full_name == "Test Customer"
        assert unchanged_worker is not None
        assert unchanged_worker.full_name == "Test Worker"


def test_profile_mutations_require_valid_csrf(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    create_customer: Any,
    create_worker: Any,
) -> None:
    """PUT, PATCH, and DELETE reject invalid CSRF tokens."""
    client, _, session_factory = api_client
    customer = create_customer("csrf-customer-owner@example.com")
    worker = create_worker("csrf-worker-owner@example.com")
    customer_csrf = _login(client, "csrf-customer-owner@example.com")

    assert client.put(
        f"/api/v1/customers/{customer['id']}",
        json=_customer_update(),
        headers={"X-CSRF-Token": "invalid"},
    ).status_code == 403
    assert client.patch(
        f"/api/v1/customers/{customer['id']}",
        json={"full_name": "Unauthorized Change"},
        headers={"X-CSRF-Token": "invalid"},
    ).status_code == 403
    assert client.delete(
        f"/api/v1/customers/{customer['id']}",
        headers={"X-CSRF-Token": "invalid"},
    ).status_code == 403

    worker_csrf = _login(client, "csrf-worker-owner@example.com")
    assert client.put(
        f"/api/v1/workers/{worker['id']}",
        json=_worker_update(),
        headers={"X-CSRF-Token": "invalid"},
    ).status_code == 403
    assert client.delete(
        f"/api/v1/workers/{worker['id']}",
        headers={"X-CSRF-Token": "invalid"},
    ).status_code == 403

    assert customer_csrf
    assert worker_csrf

    with session_factory() as session:
        unchanged_customer = session.scalar(
            select(CustomerProfile).where(
                CustomerProfile.id == uuid.UUID(customer["id"])
            )
        )
        unchanged_worker = session.scalar(
            select(WorkerProfile).where(
                WorkerProfile.id == uuid.UUID(worker["id"])
            )
        )
        assert unchanged_customer is not None
        assert unchanged_customer.full_name == "Test Customer"
        assert unchanged_worker is not None
        assert unchanged_worker.full_name == "Test Worker"
