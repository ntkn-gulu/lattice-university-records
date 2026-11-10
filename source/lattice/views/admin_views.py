"""System Administrator: user accounts and role assignment.

The Administrator has no academic permission (no grades, no profiles).
Rules checked here and again in the database:
  * an administrator cannot change their own roles or disable themselves
  * Administrator + Auditor on one user is refused (separation of duties)
"""
from flask import Blueprint, g, redirect, request, url_for
from psycopg import errors as pg_errors

from .. import audit
from ..auth import hash_password
from ..authz import deny, require
from ..db import run_one, run_query
from ..policy import Role, sod_violation
from ..validation import (USERNAME_RE, ValidationError, clean_password, clean_role,
                          clean_text, clean_username)
from .common import payload, respond

bp = Blueprint("admin", __name__)


def find_user(username: str) -> dict | None:
    if not USERNAME_RE.match(username or ""):
        return None
    return run_one("SELECT id, username, display_name, is_disabled FROM users WHERE username = %s",
                   (username,))


def target_user_or_404(username: str, permission: str) -> dict:
    user = find_user(username)
    if user is None:
        deny(audit.RECORD_ACCESS_DENIED, target=f"user:{username[:32]}", status=404,
             details={"permission": permission, "reason": "missing"})
    return user


def deny_self_change(user: dict, permission: str, event: str) -> None:
    if user["id"] == g.user.id:
        deny(event, target=f"user:{user['username']}", status=403,
             details={"permission": permission, "reason": "own_account"},
             message="You cannot change your own account or roles. Another administrator must do it.")


def done(template_data: dict, status: int = 200):
    if request.is_json:
        return respond("users.html", status, **template_data)
    return redirect(url_for("admin.list_users"))


@bp.get("/users")
@require("user.read")
def list_users():
    rows = run_query(
        """SELECT u.username, u.display_name, u.is_disabled, u.created_at,
                  coalesce(u.locked_until > now(), false) AS is_locked,
                  coalesce(array_agg(ur.role_code ORDER BY ur.role_code)
                           FILTER (WHERE ur.role_code IS NOT NULL), '{}') AS roles
           FROM users u LEFT JOIN user_roles ur ON ur.user_id = u.id
           GROUP BY u.id ORDER BY u.username""")             # never selects password_hash
    return respond("users.html", users=rows, roles=[r.value for r in Role])


@bp.post("/users")
@require("user.create")
def create_user():
    data = payload()
    username = clean_username(data.get("username"))
    display_name = clean_text(data.get("display_name"), "display_name", 100)
    password = clean_password(data.get("password"))
    if find_user(username):
        raise ValidationError("username", "This username is already used.")
    run_query("""INSERT INTO users (username, display_name, password_hash, created_by)
                 VALUES (%s, %s, %s, %s)""",
              (username, display_name, hash_password(password), g.user.id))
    audit_id = audit.write_audit(audit.USER_CREATED, audit.SUCCESS, target=f"user:{username}")
    return done({"ok": True, "username": username, "audit_id": audit_id}, 201)


def set_disabled(username: str, disabled: bool):
    user = target_user_or_404(username, "user.disable")
    deny_self_change(user, "user.disable", audit.ACCESS_DENIED)
    run_query("UPDATE users SET is_disabled = %s, updated_at = now() WHERE id = %s", (disabled, user["id"]))
    if disabled:
        run_query("DELETE FROM sessions WHERE user_id = %s", (user["id"],))   # log the user out now
    event = audit.USER_DISABLED if disabled else audit.USER_ENABLED
    audit_id = audit.write_audit(event, audit.SUCCESS, target=f"user:{user['username']}")
    return done({"ok": True, "audit_id": audit_id})


@bp.post("/users/<username>/disable")
@require("user.disable")
def disable_user(username: str):
    return set_disabled(username, True)


@bp.post("/users/<username>/enable")
@require("user.disable")
def enable_user(username: str):
    return set_disabled(username, False)


@bp.post("/users/<username>/roles")
@require("role.assign", denied_event=audit.ROLE_CHANGE_DENIED)
def assign_role(username: str):
    user = target_user_or_404(username, "role.assign")
    role = clean_role(payload().get("role"))
    target = f"user:{user['username']}"
    deny_self_change(user, "role.assign", audit.ROLE_CHANGE_DENIED)

    current = [Role(r["role_code"]) for r in
               run_query("SELECT role_code FROM user_roles WHERE user_id = %s", (user["id"],))]
    if role in current:
        raise ValidationError("role", "The user already has this role.")
    conflict = sod_violation(current + [role])
    if conflict:
        deny(audit.ROLE_CHANGE_DENIED, target, status=409,
             details={"role": role.value, "reason": "separation_of_duties"},
             message=f"Separation of duties: {conflict}")
    try:
        run_query("INSERT INTO user_roles (user_id, role_code, granted_by) VALUES (%s, %s, %s)",
                  (user["id"], role.value, g.user.id))
    except (pg_errors.CheckViolation, pg_errors.RaiseException):
        deny(audit.ROLE_CHANGE_DENIED, target, status=409,
             details={"role": role.value, "reason": "database_rule"},
             message="The database refused this role change.")
    audit_id = audit.write_audit(audit.ROLE_ASSIGNED, audit.SUCCESS, target, details={"role": role.value})
    return done({"ok": True, "role": role.value, "audit_id": audit_id})


@bp.post("/users/<username>/roles/<role_code>/remove")
@require("role.revoke", denied_event=audit.ROLE_CHANGE_DENIED)
def remove_role(username: str, role_code: str):
    user = target_user_or_404(username, "role.revoke")
    role = clean_role(role_code)
    deny_self_change(user, "role.revoke", audit.ROLE_CHANGE_DENIED)
    removed = run_query("DELETE FROM user_roles WHERE user_id = %s AND role_code = %s RETURNING user_id",
                        (user["id"], role.value))
    if not removed:
        raise ValidationError("role", "The user does not have this role.")
    audit_id = audit.write_audit(audit.ROLE_REMOVED, audit.SUCCESS, target=f"user:{user['username']}",
                                 details={"role": role.value})
    return done({"ok": True, "audit_id": audit_id})
