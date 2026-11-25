"""Security headers on every API response.

  X-Content-Type-Options: nosniff   browsers must not guess file types (uploads stay data)
  X-Frame-Options: DENY             the API can never be shown inside another site's frame
  Referrer-Policy: no-referrer      no URLs leak to other sites
  Cache-Control: no-store           banking data is never kept in browser or proxy caches
  Content-Security-Policy           JSON needs no scripts, styles or frames at all
  Strict-Transport-Security         only over HTTPS: always use HTTPS from now on

The interactive API docs (/docs) load Swagger UI from a CDN, so they get a looser policy.
"""

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

DOCS_PATHS = ("/docs", "/redoc", "/openapi.json")

COMMON = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Cross-Origin-Opener-Policy": "same-origin",
}
API_ONLY = {
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    "Cache-Control": "no-store",
}


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)
        headers = dict(COMMON)
        if not request.url.path.startswith(DOCS_PATHS):
            headers.update(API_ONLY)
        if request.url.scheme == "https":
            headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        for name, value in headers.items():
            response.headers.setdefault(name, value)
        return response
