"""FastAPI application entry point."""

from contextlib import asynccontextmanager
from collections.abc import AsyncGenerator

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from scalar_fastapi import add_scalar_reference

from app.api.router import api_router
from app.core.config import settings
from redis.exceptions import RedisError
from app.core.redis import RedisUnavailable, redis_manager
from app.services.errors import ApiError, AuthenticationServiceUnavailable


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncGenerator[None, None]:
    """Connect Redis before serving requests and close it during shutdown."""
    try:
        await redis_manager.connect()
    except RedisUnavailable as e:
        print("LIFESPAN REDIS ERROR:", repr(e))
        raise

    application.state.redis_manager = redis_manager

    try:
        yield
    finally:
        await redis_manager.close()
# async def lifespan(application: FastAPI) -> AsyncGenerator[None, None]:
#     try:
#         await redis_manager.connect()
#     except RedisUnavailable:
#         raise RuntimeError("Redis is required for authentication.") from None
#     application.state.redis_manager = redis_manager
#     try:
#         yield
#     finally:
#         await redis_manager.close()


app = FastAPI(
    title="SmartFix AI API",
    description=(
        "Secure customer and worker accounts, customer marketplace discovery, "
        "professional profiles, and service request APIs."
    ),
    version="1.0.0",
    docs_url=None,
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan,
    openapi_tags=[
        {
            "name": "customers",
            "description": "Register and manage customer profiles.",
        },
        {
            "name": "workers",
            "description": "Register and manage worker profiles and service listings.",
        },
        {
            "name": "customer marketplace",
            "description": "Search categories and published professional profiles.",
        },
        {
            "name": "authentication",
            "description": "Secure cookie-based account authentication.",
        },
    ],
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.frontend_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "X-CSRF-Token", "Idempotency-Key"],
)
app.include_router(api_router)
add_scalar_reference(
    app,
    route="/docs",
    title="SmartFix AI API",
    openapi_url=app.openapi_url,
)


@app.exception_handler(ApiError)
async def handle_api_error(
    request: Request,
    exc: ApiError,
) -> JSONResponse:
    """Return application errors in the API's standard response format."""
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": exc.code,
                "message": exc.message,
                "details": exc.details,
            },
            "path": request.url.path,
        },
        headers=getattr(exc, "headers", None),
    )


@app.get("/health", tags=["health"])
async def health() -> JSONResponse:
    """Check that the required Redis session store is responding."""
    try:
        await redis_manager.client.ping()
    except (RedisError, RedisUnavailable):
        raise AuthenticationServiceUnavailable() from None
    return JSONResponse(content={"status": "ok"})


@app.exception_handler(RequestValidationError)
async def handle_validation_error(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    """Format request validation issues as a consistent 422 response."""
    details = [
        {
            "field": ".".join(str(part) for part in error["loc"]),
            "message": error["msg"],
            "type": error["type"],
        }
        for error in exc.errors()
    ]
    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "code": "validation_error",
                "message": "Request validation failed.",
                "details": details,
            },
            "path": request.url.path,
        },
    )
