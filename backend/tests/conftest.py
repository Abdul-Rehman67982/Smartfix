"""Isolated test settings and async Redis/session fakes."""

from __future__ import annotations

import os
from collections.abc import AsyncGenerator
from collections.abc import Iterator
from contextlib import asynccontextmanager
from pathlib import Path
import sys
from typing import Any

os.environ.update(
    {
        "DATABASE_URL": "sqlite+pysqlite:///:memory:",
        "REDIS_URL": "redis://localhost:6379/0",
        "JWT_SECRET_KEY": "test-jwt-secret-key-with-at-least-thirty-two-bytes",
        "CSRF_SECRET_KEY": "test-csrf-secret-key-with-at-least-thirty-two-bytes",
        "APP_ENV": "test",
        "ACCESS_TOKEN_MINUTES": "15",
        "REFRESH_TOKEN_DAYS": "7",
        "COOKIE_SECURE": "false",
        "COOKIE_SAMESITE": "lax",
        "FRONTEND_ORIGINS": '["http://localhost:3000"]',
        "SMTP_USERNAME": "",
        "GMAIL_APP_PASSWORD": "",
        "SMTP_FROM_EMAIL": "",
        "GOOGLE_CLIENT_ID": "",
        "GOOGLE_ALLOWED_CLIENT_IDS": "[]",
    }
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
from fastapi.testclient import TestClient
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.dependencies.auth import get_redis
from app.core.config import settings
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import User
from app.services.auth_service import (
    _RATE_LIMIT_SCRIPT,
    _REVOKE_ALL_SCRIPT,
    _REVOKE_SESSION_SCRIPT,
    _ROTATE_SESSION_SCRIPT,
)


class FakePipeline:
    """Mimic the Redis pipeline calls used by authentication tests."""

    def __init__(self, redis: FakeRedis) -> None:
        """Store the fake client and prepare a list of queued commands."""
        self.redis = redis
        self.commands: list[tuple[str, tuple[Any, ...]]] = []

    async def __aenter__(self) -> FakePipeline:
        """Return this pipeline when used in an async context."""
        return self

    async def __aexit__(
        self,
        _exc_type: type[BaseException] | None,
        _exc: BaseException | None,
        _traceback: Any,
    ) -> None:
        """Finish the async context without suppressing any test errors."""
        return None

    def zremrangebyscore(self, *args: Any) -> FakePipeline:
        """Queue removal of expired session index entries."""
        self.commands.append(("zremrangebyscore", args))
        return self

    def hset(self, *args: Any, **kwargs: Any) -> FakePipeline:
        """Queue a Redis hash update."""
        mapping = kwargs.get("mapping")
        if mapping is None and len(args) > 1:
            mapping = args[1]
        self.commands.append(("hset", (args[0], mapping)))
        return self

    def expire(self, *args: Any) -> FakePipeline:
        """Queue a key expiry command."""
        self.commands.append(("expire", args))
        return self

    def zadd(self, *args: Any) -> FakePipeline:
        """Queue updates to a Redis sorted set."""
        self.commands.append(("zadd", args))
        return self

    async def execute(self) -> list[Any]:
        """Apply queued pipeline commands to the in-memory fake store."""
        results = []
        for name, args in self.commands:
            if name == "zremrangebyscore":
                key, _minimum, maximum = args
                cutoff = float(maximum)
                expired = [
                    member
                    for member, score in self.redis.sorted_sets.get(key, {}).items()
                    if score <= cutoff
                ]
                for member in expired:
                    self.redis.sorted_sets[key].pop(member, None)
                results.append(len(expired))
            elif name == "hset":
                key, mapping = args
                self.redis.hashes.setdefault(key, {}).update(mapping)
                results.append(len(mapping))
            elif name == "expire":
                results.append(True)
            elif name == "zadd":
                key, mapping = args
                self.redis.sorted_sets.setdefault(key, {}).update(mapping)
                results.append(len(mapping))
        self.commands.clear()
        return results


class FakeRedis:
    """In-memory Redis substitute for isolated API tests."""

    def __init__(self) -> None:
        """Create empty stores for hashes, sorted sets, and counters."""
        self.hashes: dict[str, dict[str, str]] = {}
        self.sorted_sets: dict[str, dict[str, float]] = {}
        self.counters: dict[str, int] = {}
        self.fail = False

    def _check(self) -> None:
        """Raise a connection error when the test enables failure mode."""
        if self.fail:
            raise RedisConnectionError("test Redis is unavailable")

    async def ping(self) -> bool:
        """Simulate a Redis health check."""
        self._check()
        return True

    async def aclose(self) -> None:
        """Match the async Redis client's close method."""
        return None

    def pipeline(self, transaction: bool = True) -> FakePipeline:
        """Return a fake pipeline; transaction mode is not needed in tests."""
        _ = transaction
        return FakePipeline(self)

    async def hgetall(self, key: str) -> dict[str, str]:
        """Return a copy of the requested hash."""
        self._check()
        return dict(self.hashes.get(key, {}))

    async def hget(self, key: str, field: str) -> str | None:
        """Return one value from a hash, if present."""
        self._check()
        return self.hashes.get(key, {}).get(field)

    async def set(self, key: str, value: str, *, ex: int, nx: bool) -> bool:
        self._check()
        if nx and key in self.counters:
            return False
        self.counters[key] = 1
        return True

    async def eval(self, script: str, numkeys: int, *values: Any) -> Any:
        """Simulate the authentication Lua scripts used by the app."""
        self._check()
        keys = values[:numkeys]
        args = values[numkeys:]
        if script == _RATE_LIMIT_SCRIPT:
            counts = []
            for key in keys:
                self.counters[key] = self.counters.get(key, 0) + 1
                counts.append(self.counters[key])
            return [max(counts), int(args[1])]
        if script == _ROTATE_SESSION_SCRIPT:
            session_key, user_sessions_key = keys
            old_hash, csrf_nonce, new_hash, new_nonce, _, expiry, session_id = args
            session = self.hashes.get(session_key)
            if not session:
                return [0, ""]
            if session.get("refresh_hash") != old_hash:
                self.hashes.pop(session_key, None)
                self.sorted_sets.get(user_sessions_key, {}).pop(session_id, None)
                return [-1, ""]
            if session.get("csrf_nonce") != csrf_nonce:
                return [-2, ""]
            session.update(refresh_hash=new_hash, csrf_nonce=new_nonce)
            self.sorted_sets.setdefault(user_sessions_key, {})[session_id] = float(expiry)
            return [1, session["user_id"]]
        if script == _REVOKE_SESSION_SCRIPT:
            session_key, user_sessions_key = keys
            refresh_hash, csrf_nonce, session_id = args
            session = self.hashes.get(session_key)
            if not session:
                return 0
            if session.get("refresh_hash") != refresh_hash:
                self.hashes.pop(session_key, None)
                self.sorted_sets.get(user_sessions_key, {}).pop(session_id, None)
                return -1
            if session.get("csrf_nonce") != csrf_nonce:
                return -2
            self.hashes.pop(session_key, None)
            self.sorted_sets.get(user_sessions_key, {}).pop(session_id, None)
            return 1
        if script == _REVOKE_ALL_SCRIPT:
            user_sessions_key = keys[0]
            key_prefix = args[0]
            sessions = list(self.sorted_sets.pop(user_sessions_key, {}))
            for session_id in sessions:
                self.hashes.pop(f"{key_prefix}{session_id}", None)
            return len(sessions)
        raise AssertionError("Unexpected Redis Lua script.")


class FakeRedisManager:
    """Expose the fake Redis client through the production manager interface."""

    def __init__(self, client: FakeRedis) -> None:
        """Keep the supplied fake client available to API dependencies."""
        self.client = client


@pytest.fixture
def api_client(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[TestClient, FakeRedis, Any]]:
    """Provide an API client backed by temporary SQLite and fake Redis."""
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, class_=Session, expire_on_commit=False)

    def override_db() -> Iterator[Session]:
        """Replace the database dependency with a test session."""
        with session_factory() as session:
            yield session

    fake_redis = FakeRedis()
    manager = FakeRedisManager(fake_redis)
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_redis] = lambda: manager
    monkeypatch.setattr(
        "app.api.routes.customers.send_verification_email",
        lambda *_args: True,
    )
    monkeypatch.setattr(
        "app.api.routes.workers.send_verification_email",
        lambda *_args: True,
    )

    @asynccontextmanager
    async def test_lifespan(application: Any) -> AsyncGenerator[None, None]:
        """Attach fake Redis during the test app's lifespan."""
        application.state.redis_manager = manager
        yield

    monkeypatch.setattr(app.router, "lifespan_context", test_lifespan)
    monkeypatch.setattr(settings, "login_rate_limit", 100)
    monkeypatch.setattr(settings, "cookie_secure", False)
    try:
        with TestClient(app, client=("198.51.100.10", 50000)) as client:
            yield client, fake_redis, session_factory
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


@pytest.fixture
def create_customer(api_client: tuple[TestClient, FakeRedis, Any]):
    """Provide a helper that registers a customer through the API."""
    client, _, session_factory = api_client

    def create(email: str = "auth-test@example.com") -> dict[str, Any]:
        """Register a customer with standard test profile details."""
        response = client.post(
            "/api/v1/customers/register",
            json={
                "email": email,
                "password": "test-password-123",
                "full_name": "Test Customer",
                "phone_number": "555-0100",
                "address": "100 Test Street",
                "city": "Test City",
            },
        )
        assert response.status_code == 201
        with session_factory.begin() as session:
            user = session.scalar(select(User).where(User.email == email))
            assert user is not None
            user.is_verified = True
        return response.json()

    return create


@pytest.fixture
def create_worker(api_client: tuple[TestClient, FakeRedis, Any]):
    """Provide a helper that registers a worker through the API."""
    client, _, session_factory = api_client

    def create(email: str = "worker-test@example.com") -> dict[str, Any]:
        """Register a worker with standard test profile details."""
        response = client.post(
            "/api/v1/workers/register",
            json={
                "email": email,
                "password": "test-password-123",
                "full_name": "Test Worker",
                "phone_number": "555-0101",
                "skills": [],
                "experience_years": 0,
                "service_areas": [],
                "is_available": True,
            },
        )
        assert response.status_code == 201
        with session_factory.begin() as session:
            user = session.scalar(select(User).where(User.email == email))
            assert user is not None
            user.is_verified = True
        return response.json()

    return create
