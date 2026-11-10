"""CSRF protection for every state-changing request.

Logged in:   the token is stored in the user's session row and must come
             back in the form field "csrf_token" or the "X-CSRF-Token" header.
Logged out:  the login form uses a double-submit cookie (lattice_prelogin).
The session cookie is also SameSite=Strict, a second layer.
"""
import hmac
import secrets

from flask import Flask, abort, current_app, g, request

from . import audit
from .auth import PRELOGIN_COOKIE
from .db import commit_now, rollback_now

STATE_CHANGING = {"POST", "PUT", "PATCH", "DELETE"}


def csrf_token() -> str:
    """Token for the page being rendered (used by templates)."""
    user = g.get("user")
    if user is not None:
        return user.csrf_token
    token = request.cookies.get(PRELOGIN_COOKIE)
    if not token or len(token) > 128:
        token = g.get("new_prelogin_token") or secrets.token_urlsafe(32)
        g.new_prelogin_token = token                       # set as a cookie in after_request
    return token


def check_csrf() -> None:
    """before_request: refuse a state-changing request without a valid token."""
    if request.method not in STATE_CHANGING:
        return
    sent = request.headers.get("X-CSRF-Token") or request.form.get("csrf_token") or ""
    user = g.get("user")
    expected = user.csrf_token if user is not None else request.cookies.get(PRELOGIN_COOKIE, "")
    if expected and sent and hmac.compare_digest(sent.encode(), expected.encode()):
        return
    rollback_now()
    audit.write_audit(audit.CSRF_REJECTED, audit.DENIED, target=request.path,
                      details={"has_token": bool(sent)})
    commit_now()
    abort(400)


def set_prelogin_cookie(response):
    token = g.get("new_prelogin_token")
    if token:
        response.set_cookie(PRELOGIN_COOKIE, token, httponly=True, samesite="Strict",
                            secure=current_app.config["SESSION_COOKIE_SECURE"], path="/")
    return response


def register_csrf(app: Flask) -> None:
    app.before_request(check_csrf)
    app.after_request(set_prelogin_cookie)
    app.jinja_env.globals["csrf_token"] = csrf_token
