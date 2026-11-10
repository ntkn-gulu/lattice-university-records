"""Security audit log writer.

Each entry has the six fields the brief asks for:
timestamp (set by the database), acting user, event type, target resource,
result, and non-sensitive details. Secrets never reach the log: any detail
whose key looks like a secret is replaced before the insert.
"""
import re

from flask import g, has_request_context, request
from psycopg.types.json import Jsonb

from .db import run_query

# Event types written by the application.
LOGIN_SUCCESS         = "LOGIN_SUCCESS"
LOGIN_FAILURE         = "LOGIN_FAILURE"
ACCOUNT_LOCKED        = "ACCOUNT_LOCKED"
LOGOUT                = "LOGOUT"
CSRF_REJECTED         = "CSRF_REJECTED"
ACCESS_DENIED         = "ACCESS_DENIED"            # role has no permission for the action
RECORD_ACCESS_DENIED  = "RECORD_ACCESS_DENIED"     # permission ok, but record outside the scope
USER_CREATED          = "USER_CREATED"
USER_DISABLED         = "USER_DISABLED"
USER_ENABLED          = "USER_ENABLED"
ROLE_ASSIGNED         = "ROLE_ASSIGNED"
ROLE_REMOVED          = "ROLE_REMOVED"
ROLE_CHANGE_DENIED    = "ROLE_CHANGE_DENIED"
GRADE_CREATED         = "GRADE_CREATED"
GRADE_UPDATED         = "GRADE_UPDATED"
GRADE_UPDATE_DENIED   = "GRADE_UPDATE_DENIED"
PROFILE_UPDATED       = "PROFILE_UPDATED"
STUDENT_CREATED       = "STUDENT_CREATED"
STUDENT_UPDATED       = "STUDENT_UPDATED"
ENROLLMENT_CREATED    = "ENROLLMENT_CREATED"
ENROLLMENT_DROPPED    = "ENROLLMENT_DROPPED"
LECTURER_ASSIGNED     = "LECTURER_ASSIGNED"
LECTURER_REMOVED      = "LECTURER_REMOVED"
AUDIT_CHAIN_VERIFIED  = "AUDIT_CHAIN_VERIFIED"

SUCCESS = "SUCCESS"
DENIED  = "DENIED"
FAILURE = "FAILURE"

SENSITIVE_KEY = re.compile(r"pass|token|secret|csrf|cookie|session|hash|key|credential", re.IGNORECASE)
REDACTED = "[removed]"
MAX_VALUE_LENGTH = 200


def clean_details(value):
    """Copy of the details with secret-looking keys removed and long text cut."""
    if isinstance(value, dict):
        return {str(k): (REDACTED if SENSITIVE_KEY.search(str(k)) else clean_details(v))
                for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean_details(v) for v in value]
    if isinstance(value, str) and len(value) > MAX_VALUE_LENGTH:
        return value[:MAX_VALUE_LENGTH] + "…"
    return value


def write_audit(event_type: str, result: str, target: str | None = None,
                details: dict | None = None, actor_id: int | None = None,
                actor_username: str | None = None) -> int:
    """Insert one audit row in the current transaction; return its id."""
    user = g.get("user") if has_request_context() else None
    if actor_id is None and user is not None:
        actor_id, actor_username = user.id, user.username

    data = dict(details or {})
    request_id = None
    if has_request_context():
        data.setdefault("ip", request.remote_addr)
        data.setdefault("method", request.method)
        data.setdefault("path", request.path)
        request_id = g.get("request_id")

    rows = run_query(
        """INSERT INTO audit_log (actor_user_id, actor_username, event_type, target, result,
                                  details, request_id)
           VALUES (%s, %s, %s, %s, %s, %s, %s)
           RETURNING id""",
        (actor_id, actor_username or "anonymous", event_type, target, result,
         Jsonb(clean_details(data)), request_id))
    return rows[0]["id"]
