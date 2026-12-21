"""Admin token authentication dependency for write/cleaning endpoints."""

from __future__ import annotations

import secrets
from typing import Annotated

from fastapi import Depends, Header

from backend.app.config import Settings, get_settings
from backend.app.errors import ForbiddenError, ServiceUnavailableError, UnauthorizedError


def require_admin(
    settings: Annotated[Settings, Depends(get_settings)],
    x_admin_token: Annotated[str | None, Header(alias="X-Admin-Token")] = None,
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
) -> None:
    """Verify constant-time match against WATERDASH_ADMIN_TOKEN; fail closed when unset."""
    expected = settings.admin_token.get_secret_value().strip() if settings.admin_token else ""
    if not expected:
        raise ServiceUnavailableError(
            "Admin API is disabled; configure WATERDASH_ADMIN_TOKEN on the server."
        )

    supplied = (x_admin_token or "").strip()
    if not supplied and authorization:
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() == "bearer":
            supplied = token.strip()

    if not supplied:
        raise UnauthorizedError("Missing admin credentials (X-Admin-Token or Bearer token).")

    if not secrets.compare_digest(supplied, expected):
        raise ForbiddenError("Invalid admin token.")


AdminAuth = Annotated[None, Depends(require_admin)]
