"""Role authorization dependencies for authenticated API routes."""

from typing import Annotated

from fastapi import Depends

from app.api.dependencies.auth import get_current_active_user
from app.models import User, UserRole
from app.services.errors import AuthorizationDenied


async def require_customer(
    user: Annotated[User, Depends(get_current_active_user)],
) -> User:
    """Allow the request only when the signed-in account is a customer."""
    if user.role != UserRole.CUSTOMER:
        raise AuthorizationDenied()
    return user


async def require_worker(
    user: Annotated[User, Depends(get_current_active_user)],
) -> User:
    """Allow the request only when the signed-in account is a worker."""
    if user.role != UserRole.WORKER:
        raise AuthorizationDenied()
    return user


async def require_admin(
    user: Annotated[User, Depends(get_current_active_user)],
) -> User:
    """Allow only server-provisioned administrator accounts."""
    if user.role != UserRole.ADMIN:
        raise AuthorizationDenied()
    return user
