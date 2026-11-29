import os
import secrets
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

bearer_scheme = HTTPBearer(auto_error=False)


def require_gateway_key(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(bearer_scheme)
    ],
    request: Request,
) -> None:
    if request.url.path in {"/", "/ui"}:
        return

    configured_key = os.getenv("GATEWAY_API_KEY")
    if not configured_key or configured_key == "change-me":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Gateway authentication is not configured.",
        )

    if credentials is None or not secrets.compare_digest(
        credentials.credentials, configured_key
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing gateway credentials.",
            headers={"WWW-Authenticate": "Bearer"},
        )
