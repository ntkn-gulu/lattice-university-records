"""Request ID and HTTP security headers added to every response."""
import secrets

from flask import Flask, g

# Strict CSP: only our own files, no inline scripts, no framing.
CSP = "; ".join([
    "default-src 'self'",
    "script-src 'self'",
    "style-src 'self'",
    "img-src 'self' data:",
    "font-src 'self'",
    "object-src 'none'",
    "base-uri 'none'",
    "form-action 'self'",
    "frame-ancestors 'none'",
])

HEADERS = {
    "Content-Security-Policy": CSP,
    "X-Content-Type-Options":  "nosniff",
    "X-Frame-Options":         "DENY",
    "Referrer-Policy":         "no-referrer",
    "Permissions-Policy":      "camera=(), microphone=(), geolocation=()",
    "Cache-Control":           "no-store",                 # pages hold private records
}


def register_security_headers(app: Flask) -> None:
    @app.before_request
    def set_request_id():
        g.request_id = secrets.token_hex(6)

    @app.after_request
    def add_headers(response):
        for name, value in HEADERS.items():
            response.headers.setdefault(name, value)
        response.headers["X-Request-ID"] = g.get("request_id", "-")
        return response
