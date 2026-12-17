from __future__ import annotations

from pathlib import Path
from typing import Any
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.core.security import decode_access_token, hash_password
from app.models import (
    ProfessionalVerificationStatus,
    User,
    UserRole,
    WorkerProfile,
    WorkerVerificationHistory,
)


def _login(client: TestClient, email: str) -> str:
    response = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "test-password-123"},
    )
    assert response.status_code == 200
    return response.json()["csrf_token"]


def _create_admin(session_factory: sessionmaker[Session]) -> str:
    email = "verification-admin@example.com"
    with session_factory.begin() as session:
        session.add(
            User(
                email=email,
                password_hash=hash_password("test-password-123"),
                role=UserRole.ADMIN,
                is_verified=True,
            )
        )
    return email


def _submit_identity_document(
    client: TestClient,
    csrf_token: str,
) -> Any:
    return client.post(
        "/api/v1/workers/me/verification",
        data={"document_types": "identity"},
        files={
            "documents": (
                "identity.pdf",
                b"%PDF-1.4\nprivate identity data",
                "application/pdf",
            )
        },
        headers={"X-CSRF-Token": csrf_token},
    )


def test_verification_submission_review_and_private_document_access(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    create_customer: Any,
    create_worker: Any,
    monkeypatch: Any,
    tmp_path: Path,
) -> None:
    client, _, session_factory = api_client
    monkeypatch.setattr(settings, "verification_upload_dir", tmp_path)
    worker = create_worker("verification-worker@example.com")
    customer = create_customer("verification-customer@example.com")
    worker_csrf = _login(client, "verification-worker@example.com")
    admin_email = _create_admin(session_factory)

    initial = client.get("/api/v1/workers/me/verification")
    assert initial.status_code == 200
    assert initial.json()["status"] == "not_submitted"
    assert client.get("/api/v1/admin/verifications").status_code == 403

    invalid_type = client.post(
        "/api/v1/workers/me/verification",
        data={"document_types": "identity"},
        files={
            "documents": ("identity.exe", b"private", "application/octet-stream")
        },
        headers={"X-CSRF-Token": worker_csrf},
    )
    assert invalid_type.status_code == 415

    submitted = _submit_identity_document(client, worker_csrf)
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["status"] == "pending"
    assert submitted.json()["document_count"] == 1
    assert client.post(
        "/api/v1/workers/me/verification",
        data={"document_types": "identity"},
        files={
            "documents": (
                "identity.pdf",
                b"%PDF-1.4\nsecond submission",
                "application/pdf",
            )
        },
        headers={"X-CSRF-Token": worker_csrf},
    ).status_code == 409

    admin_csrf = _login(client, admin_email)
    access_token = client.cookies.get("smartfix_access")
    assert access_token is not None
    assert decode_access_token(access_token)["role"] == "admin"
    current_admin = client.get("/api/v1/auth/me")
    assert current_admin.status_code == 200, current_admin.text
    assert current_admin.json()["role"] == "admin"
    queue = client.get("/api/v1/admin/verifications")
    assert queue.status_code == 200, queue.text
    detail = client.get(f"/api/v1/admin/verifications/{worker['id']}")
    assert detail.status_code == 200, detail.text
    assert detail.json()["document_count"] == 1
    document = detail.json()["documents"][0]
    downloaded = client.get(document["download_url"])
    assert downloaded.status_code == 200
    assert downloaded.content.startswith(b"%PDF-1.4")
    assert downloaded.headers["cache-control"] == "private, no-store"
    worker_csrf = _login(client, "verification-worker@example.com")
    assert client.get("/api/v1/workers/me/verification").status_code == 200
    assert client.get(
        f"/api/v1/admin/verifications/{worker['id']}/documents/{document['id']}"
    ).status_code == 403
    admin_csrf = _login(client, admin_email)

    worker_status = client.patch(
        f"/api/v1/admin/verifications/{worker['id']}",
        headers={"X-CSRF-Token": admin_csrf},
        json={
            "submission_id": detail.json()["submission_id"],
            "status": "rejected",
            "review_note": "Please provide a clearer identity document.",
        },
    )
    assert worker_status.status_code == 200, worker_status.text
    assert worker_status.json()["status"] == "rejected"
    assert worker_status.json()["review_note"] == (
        "Please provide a clearer identity document."
    )

    worker_csrf = _login(client, "verification-worker@example.com")
    resubmitted = _submit_identity_document(client, worker_csrf)
    assert resubmitted.status_code == 200, resubmitted.text
    assert resubmitted.json()["status"] == "pending"
    admin_csrf = _login(client, admin_email)
    latest_detail = client.get(f"/api/v1/admin/verifications/{worker['id']}")
    assert latest_detail.status_code == 200
    assert latest_detail.json()["submission_id"] != detail.json()["submission_id"]

    stale_review = client.patch(
        f"/api/v1/admin/verifications/{worker['id']}",
        headers={"X-CSRF-Token": admin_csrf},
        json={
            "submission_id": detail.json()["submission_id"],
            "status": "verified",
        },
    )
    assert stale_review.status_code == 409

    verified = client.patch(
        f"/api/v1/admin/verifications/{worker['id']}",
        headers={"X-CSRF-Token": admin_csrf},
        json={
            "submission_id": latest_detail.json()["submission_id"],
            "status": "verified",
        },
    )
    assert verified.status_code == 200, verified.text
    assert verified.json()["status"] == "verified"
    assert client.patch(
        f"/api/v1/admin/verifications/{worker['id']}",
        headers={"X-CSRF-Token": admin_csrf},
        json={
            "submission_id": latest_detail.json()["submission_id"],
            "status": "verified",
        },
    ).status_code == 409

    worker_csrf = _login(client, "verification-worker@example.com")
    assert client.get("/api/v1/admin/verifications").status_code == 403
    assert client.get("/api/v1/workers/me/verification").json()["status"] == "verified"
    assert client.patch(
        f"/api/v1/admin/verifications/{worker['id']}",
        headers={"X-CSRF-Token": worker_csrf},
        json={
            "submission_id": latest_detail.json()["submission_id"],
            "status": "rejected",
            "review_note": "Not authorized.",
        },
    ).status_code == 403
    customer_csrf = _login(client, "verification-customer@example.com")
    assert client.get("/api/v1/workers/me/verification").status_code == 403
    assert client.get("/api/v1/admin/verifications").status_code == 403
    assert customer["id"] != worker["id"]

    with session_factory() as session:
        profile = session.scalar(
            select(WorkerProfile).where(
                WorkerProfile.id == uuid.UUID(worker["id"])
            )
        )
        assert profile is not None
        assert profile.verification_status == ProfessionalVerificationStatus.VERIFIED
        history = session.scalars(
            select(WorkerVerificationHistory).where(
                WorkerVerificationHistory.worker_id == profile.id
            )
        ).all()
        assert [entry.new_status for entry in history] == [
            "not_submitted",
            "pending",
            "rejected",
            "pending",
            "verified",
        ]
    assert customer_csrf


def test_shop_verification_requires_identity_and_business_documents(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    create_worker: Any,
) -> None:
    client, _, session_factory = api_client
    shop = create_worker("verification-shop@example.com")
    with session_factory.begin() as session:
        profile = session.get(WorkerProfile, uuid.UUID(shop["id"]))
        assert profile is not None
        profile.provider_type = "shop"
        profile.business_name = "Verified Shop Test"
    worker_csrf = _login(client, "verification-shop@example.com")

    missing_business_document = client.post(
        "/api/v1/workers/me/verification",
        data={"document_types": "identity"},
        files={
            "documents": (
                "identity.pdf",
                b"%PDF-1.4\nidentity",
                "application/pdf",
            )
        },
        headers={"X-CSRF-Token": worker_csrf},
    )
    assert missing_business_document.status_code == 422
    assert client.get("/api/v1/workers/me/verification").json()["status"] == (
        "not_submitted"
    )

    submitted = client.post(
        "/api/v1/workers/me/verification",
        data={
            "document_types": ["identity", "business_registration"],
        },
        files=[
            (
                "documents",
                ("identity.pdf", b"%PDF-1.4\nidentity", "application/pdf"),
            ),
            (
                "documents",
                ("business.pdf", b"%PDF-1.4\nbusiness", "application/pdf"),
            ),
        ],
        headers={"X-CSRF-Token": worker_csrf},
    )
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["provider_type"] == "shop"
    assert submitted.json()["status"] == "pending"
    assert submitted.json()["document_count"] == 2
