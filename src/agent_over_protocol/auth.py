# Copyright (c) 2026 Danny Kim
"""Bearer token guard for the A2A endpoints."""

from __future__ import annotations

import hmac
import logging
from typing import TYPE_CHECKING

from starlette.datastructures import Headers
from starlette.responses import JSONResponse

if TYPE_CHECKING:
    from collections.abc import Collection

    from starlette.types import ASGIApp, Receive, Scope, Send

logger = logging.getLogger(__name__)

BEARER_PREFIX = "Bearer "


class ApiKeyMiddleware:
    """Require the API key on every HTTP request except the open paths.

    The health check and the agent cards stay open: the container probe sends
    no credentials, and A2A clients read the card to learn how to authenticate
    before they make their first call.
    """

    def __init__(
        self,
        app: ASGIApp,
        *,
        api_key: str,
        open_paths: Collection[str],
    ) -> None:
        """Wrap `app` so that guarded paths need `api_key`."""
        self.app = app
        self.api_key = api_key.encode()
        self.open_paths = frozenset(open_paths)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Reject guarded requests that do not present the key."""
        if scope["type"] != "http" or scope["path"] in self.open_paths:
            await self.app(scope, receive, send)
            return
        presented = presented_key(Headers(scope=scope))
        if presented is not None and hmac.compare_digest(
            presented.encode(),
            self.api_key,
        ):
            await self.app(scope, receive, send)
            return
        logger.warning("Rejected an API key on %s", scope["path"])
        response = JSONResponse(
            {"error": "A valid API key is required."},
            status_code=401,
            headers={"WWW-Authenticate": "Bearer"},
        )
        await response(scope, receive, send)


def presented_key(headers: Headers) -> str | None:
    """Return the key from `Authorization: Bearer` or `X-API-Key`, if any."""
    authorization = headers.get("authorization")
    if authorization is not None:
        return authorization.removeprefix(BEARER_PREFIX).strip()
    api_key = headers.get("x-api-key")
    if api_key is not None:
        return api_key.strip()
    return None
