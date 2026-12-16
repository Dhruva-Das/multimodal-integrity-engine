import logging

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from config import settings

logger = logging.getLogger(__name__)

PUBLIC_PATHS = {"/", "/health", "/docs", "/redoc", "/openapi.json", "/favicon.ico"}


class TokenAuthMiddleware(BaseHTTPMiddleware):
    """Checks the Authorization header against AI_AUTH_TOKEN.

    If no token is configured the check is skipped, which is what you want
    when running the engine locally.
    """

    async def dispatch(self, request: Request, call_next):
        expected = settings.AI_AUTH_TOKEN
        if not expected or request.url.path in PUBLIC_PATHS:
            return await call_next(request)

        token = request.headers.get("Authorization")
        if token != expected:
            client = request.client.host if request.client else "unknown"
            logger.warning("rejected request to %s from %s", request.url.path, client)
            return JSONResponse(
                status_code=401,
                content={
                    "status": "ERROR",
                    "statusCode": 401,
                    "message": "AUTH_TOKEN_INVALID_OR_MISSING",
                    "data": {},
                },
            )
        return await call_next(request)
