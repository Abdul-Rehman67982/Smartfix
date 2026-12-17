"""Versioned API router."""

from fastapi import APIRouter

from app.api.routes import (
    auth,
    customers,
    marketplace,
    requests,
    verification,
    worker_requests,
    workers,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(customers.router)
api_router.include_router(workers.router)
api_router.include_router(marketplace.router)
api_router.include_router(requests.router)
api_router.include_router(worker_requests.router)
api_router.include_router(verification.router)
