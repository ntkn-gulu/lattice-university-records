"""Server-side authorization.

Every view must be marked with exactly one of:
    @public               — no login needed (login page, health check)
    @authenticated        — any logged-in user (home page, logout)
    @require("perm.name") — the user's roles must grant this permission

check_all_routes_protected() runs at start-up and refuses to start the app
if any route has no mark. That is the default-deny rule for routes.
Record-level scope (own / assigned course / any) is then applied inside the
SQL of each view, using scopes_for().
"""
from functools import wraps
from urllib.parse import urlsplit

from flask import Flask, abort, g, redirect, request, url_for

from . import audit
from .db import commit_now, rollback_now, run_one
from .policy import PERMISSIONS, Scope

ACCESS_ATTR = "_lattice_access"
OPEN_ENDPOINTS = {"static"}                                # Flask's own static file route


def _mark(view, kind: str, permission: str | None = None):
    setattr(view, ACCESS_ATTR, (kind, permission))
    return view


def public(view):
    return _mark(view, "public")


def authenticated(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if g.get("user") is None:
            return login_redirect()
        return view(*args, **kwargs)
    return _mark(wrapper, "authenticated")


def require(permission: str, denied_event: str = audit.ACCESS_DENIED):
    """The user's roles must grant `permission`; otherwise 403 + audit `denied_event`."""
    if permission not in PERMISSIONS:
        raise ValueError(f"Unknown permission: {permission}")

    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            user = g.get("user")
            if user is None:
                return login_redirect()
            if permission not in user.grants:
                deny(denied_event, target=request.path, status=403,
                     details={"permission": permission, "roles": [r.value for r in user.roles],
                              "reason": "role_lacks_permission"})
            return view(*args, **kwargs)
        return _mark(wrapper, "require", permission)
    return decorator


def scopes_for(permission: str) -> set[Scope]:
    user = g.get("user")
    return set(user.grants.get(permission, set())) if user else set()


def has_any_scope(permission: str) -> bool:
    return Scope.ANY in scopes_for(permission)


def teaches_course(user_id: int, course_id: int) -> bool:
    return run_one("SELECT 1 AS yes FROM course_assignments WHERE lecturer_id = %s AND course_id = %s",
                   (user_id, course_id)) is not None


def deny(event_type: str, target: str, status: int = 403, details: dict | None = None,
         message: str | None = None):
    """Refuse the request: undo any change, keep an audit record, stop.

    The data changes of this request are rolled back first, then the audit
    entry is written and committed on its own, so the refusal is recorded
    but nothing else changes.
    """
    rollback_now()
    g.denied_message = message                             # optional, shown instead of the default text
    g.denied_audit_id = audit.write_audit(event_type, audit.DENIED, target=target, details=details)
    commit_now()
    abort(status)


def is_safe_next(target: str | None) -> bool:
    """Only allow local paths after login (no open redirect)."""
    if not target or not target.startswith("/") or target.startswith("//"):
        return False
    parts = urlsplit(target)
    return not parts.scheme and not parts.netloc


def login_redirect():
    if request.method == "GET" and request.accept_mimetypes.accept_html:
        return redirect(url_for("auth.login", next=request.full_path.rstrip("?")))
    abort(401)


def check_all_routes_protected(app: Flask) -> None:
    unmarked = [rule.rule for rule in app.url_map.iter_rules()
                if rule.endpoint not in OPEN_ENDPOINTS
                and not hasattr(app.view_functions[rule.endpoint], ACCESS_ATTR)]
    if unmarked:
        raise RuntimeError("Routes without an access rule (default-deny): " + ", ".join(unmarked))


def route_access_table(app: Flask) -> list[dict]:
    """Every route with its access rule (shown to the Auditor, used by test T23)."""
    rows = []
    for rule in sorted(app.url_map.iter_rules(), key=lambda r: r.rule):
        if rule.endpoint in OPEN_ENDPOINTS:
            continue
        kind, permission = getattr(app.view_functions[rule.endpoint], ACCESS_ATTR, ("none", None))
        methods = sorted(m for m in rule.methods if m not in ("HEAD", "OPTIONS"))
        rows.append({"path": rule.rule, "methods": methods, "access": kind, "permission": permission})
    return rows
