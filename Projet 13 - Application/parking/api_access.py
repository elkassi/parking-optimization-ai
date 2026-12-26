"""Contrôle commun aux deux serveurs, avant la lecture des fichiers envoyés."""

from collections import OrderedDict, deque
from math import ceil
import os
from secrets import compare_digest
from threading import Lock
from time import monotonic

from fastapi import APIRouter, Depends, FastAPI
from fastapi.security import APIKeyHeader
from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send


PUBLIC = {"/", "/sante", "/api/v1/sante", "/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json"}
KEY = APIKeyHeader(name="X-API-Key", auto_error=False, description="Clé du serveur Parkform")


class RequestLimit:
    """Fenêtre glissante partagée par toutes les routes d'un même processus."""

    def __init__(self, maximum: int, seconds: int):
        if maximum < 1 or seconds < 1:
            raise ValueError("La limite et la durée doivent être positives.")
        self.maximum = maximum
        self.seconds = seconds
        self.clients: OrderedDict[str, deque[float]] = OrderedDict()
        self.lock = Lock()

    def retry_after(self, client: str) -> int:
        with self.lock:
            now = monotonic()
            if client not in self.clients and len(self.clients) >= 4096:
                self.clients.popitem(last=False)
            calls = self.clients.setdefault(client, deque())
            self.clients.move_to_end(client)
            while calls and calls[0] <= now - self.seconds:
                calls.popleft()
            if len(calls) >= self.maximum:
                return max(1, ceil(calls[0] + self.seconds - now))
            calls.append(now)
            return 0


def authenticated(scope: Scope, client: str, expected: str) -> bool:
    if not expected.strip():
        return os.environ.get("P13_LOCAL_DEMO") == "1" and client in {"127.0.0.1", "::1"}
    supplied = Headers(scope=scope).getlist("x-api-key")
    return len(supplied) == 1 and compare_digest(supplied[0].encode("latin-1"), expected.encode())


class ApiAccess:
    def __init__(self, app: ASGIApp):
        self.app = app
        self.limit = RequestLimit(
            int(os.getenv("P13_RATE_LIMIT", "120")),
            int(os.getenv("P13_RATE_WINDOW_SECONDS", "60")),
        )

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        path = scope.get("path", "")
        if scope["type"] != "http" or path in PUBLIC or path.startswith("/studio/"):
            return await self.app(scope, receive, send)
        client = scope["client"][0] if scope.get("client") else "unknown"
        delay = self.limit.retry_after(client)
        expected = os.getenv("P13_API_KEY", "")
        if delay:
            response = JSONResponse(
                {"detail": f"Trop de requêtes. Réessayez dans {delay} s."},
                status_code=429, headers={"Retry-After": str(delay)},
            )
        elif not authenticated(scope, client, expected):
            error = {"detail": "Clé API absente ou incorrecte."}
            if not expected.strip():
                error = {
                    "code": "api_unconfigured",
                    "detail": "Définissez P13_API_KEY puis redémarrez le serveur.",
                }
            response = JSONResponse(
                error, status_code=401,
                headers={"WWW-Authenticate": "APIKey", "Cache-Control": "no-store"},
            )
        else:
            return await self.app(scope, receive, send)
        await response(scope, receive, send)


def include_api(app: FastAPI, router: APIRouter, legacy: str, versioned: str):
    """Documenter la clé dans Swagger et garder les anciens clients compatibles."""
    app.include_router(
        router, prefix=versioned, dependencies=[Depends(KEY)],
        responses={401: {"description": "Clé API requise"}, 429: {"description": "Quota atteint"}},
    )
    app.include_router(router, prefix=legacy, include_in_schema=False)
