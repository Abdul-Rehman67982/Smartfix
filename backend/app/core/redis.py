"""Asynchronous Redis connection manager for authentication state."""

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.config import settings


class RedisUnavailable(Exception):
    """Redis cannot be used to validate authentication or session state."""


class RedisConnectionManager:
    """Create, provide, and close the application's asynchronous Redis client."""

    def __init__(self) -> None:
        """Start without a client until the application lifespan connects."""
        self._client: Redis | None = None

    @property
    def client(self) -> Redis:
        """Return the connected client or report that Redis is unavailable."""
        if self._client is None:
            raise RedisUnavailable("Redis connection is not initialized.")
        return self._client

    async def connect(self) -> Redis:
        """Connect to Redis, verify it responds, and keep the client for reuse."""
        client = Redis.from_url(
            settings.redis_url.get_secret_value(),
            decode_responses=True,
            socket_connect_timeout=settings.redis_connect_timeout_seconds,
            socket_timeout=settings.redis_connect_timeout_seconds,
            health_check_interval=30,
        )
        try:
            await client.ping()
        # except RedisError:
        #     await client.aclose()
        #     raise RedisUnavailable("Redis is unavailable.") from None
        except RedisError as e:
            await client.aclose()
            print("REDIS ERROR:", repr(e))
            raise RedisUnavailable("Redis is unavailable.") from e
        self._client = client
        return client

    async def close(self) -> None:
        """Close the current Redis client and clear the stored reference."""
        client, self._client = self._client, None
        if client is not None:
            await client.aclose()
 

redis_manager = RedisConnectionManager()
