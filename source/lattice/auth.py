"""Authentication: passwords, login, lockout and server-side sessions.

* Passwords: Argon2id (argon2-cffi defaults: t=3, m=64 MiB, p=4).
* Login errors: one generic message for every failure. Unknown usernames
  are checked against a dummy hash so the response time is the same.
* Lockout: MAX_FAILED_LOGINS wrong passwords lock the account for LOCKOUT_PERIOD.
* Sessions: random 256-bit token in an HttpOnly, SameSite=Strict cookie;
  the database stores only its SHA-256. Idle and absolute timeouts.
  A new token is issued at every login (no session fixation) and the row is
  deleted at logout, so an old cookie is useless.
"""
import hashlib
import re
import secrets
from dataclasses import dataclass, field
from datetime import timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from flask import g, request

from . import audit
from .db import run_one, run_query
from .policy import Role, Scope, grants_for

SESSION_COOKIE     = "lattice_session"
PRELOGIN_COOKIE    = "lattice_prelogin"         # CSRF token for the login form (double submit)
POLL_HEADER        = "X-Lattice-Poll"           # set by automatic refreshes; does not extend the session
IDLE_TIMEOUT       = timedelta(minutes=30)
ABSOLUTE_TIMEOUT   = timedelta(hours=8)
MAX_FAILED_LOGINS  = 5
LOCKOUT_PERIOD     = timedelta(minutes=15)
GENERIC_LOGIN_ERROR = "Wrong username or password."
USERNAME_PATTERN   = re.compile(r"^[a-z0-9._-]{3,32}$")
MAX_PASSWORD_LENGTH = 256

password_hasher = PasswordHasher()
DUMMY_HASH = password_hasher.hash(secrets.token_urlsafe(24))   # used for unknown usernames


@dataclass
class CurrentUser:
    id: int
    username: str
    display_name: str
    roles: list[Role]
    csrf_token: str
    grants: dict[str, set[Scope]] = field(default_factory=dict)

    def __post_init__(self):
        self.grants = grants_for(self.roles)

    def has_role(self, role: Role) -> bool:
        return role in self.roles


@dataclass
class LoginResult:
    user_id: int | None
    error: str | None


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(stored_hash: str, password: str) -> bool:
    try:
        return password_hasher.verify(stored_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def token_digest(token: str) -> bytes:
    return hashlib.sha256(token.encode("utf-8")).digest()


# ---------------------------------------------------------------------------
# Login
# ---------------------------------------------------------------------------

def attempt_login(username: str, password: str) -> LoginResult:
    """Check the credentials. Every failure returns the same generic error."""
    username = (username or "").strip().lower()
    password = (password or "")[:MAX_PASSWORD_LENGTH]

    row = None
    if USERNAME_PATTERN.match(username):
        row = run_one(
            """SELECT id, username, password_hash, is_disabled, failed_logins,
                      coalesce(locked_until > now(), false) AS is_locked
               FROM users WHERE username = %s""",
            (username,))

    if row is None:
        verify_password(DUMMY_HASH, password)              # same work as a real check
        # The typed username is NOT logged: users sometimes type a password there.
        audit.write_audit(audit.LOGIN_FAILURE, audit.FAILURE, target="session",
                          details={"reason": "unknown_user"})
        return LoginResult(None, GENERIC_LOGIN_ERROR)

    password_ok = verify_password(row["password_hash"], password)
    actor = {"actor_id": row["id"], "actor_username": row["username"]}

    if row["is_disabled"]:
        audit.write_audit(audit.LOGIN_FAILURE, audit.FAILURE, target="session",
                          details={"reason": "account_disabled"}, **actor)
        return LoginResult(None, GENERIC_LOGIN_ERROR)

    if row["is_locked"]:
        audit.write_audit(audit.LOGIN_FAILURE, audit.FAILURE, target="session",
                          details={"reason": "account_locked"}, **actor)
        return LoginResult(None, GENERIC_LOGIN_ERROR)

    if not password_ok:
        failures = row["failed_logins"] + 1
        if failures >= MAX_FAILED_LOGINS:
            run_query("UPDATE users SET failed_logins = 0, locked_until = now() + %s WHERE id = %s",
                      (LOCKOUT_PERIOD, row["id"]))
            audit.write_audit(audit.ACCOUNT_LOCKED, audit.SUCCESS, target=f"user:{row['username']}",
                              details={"failed_attempts": failures,
                                       "minutes": int(LOCKOUT_PERIOD.total_seconds() // 60)}, **actor)
        else:
            run_query("UPDATE users SET failed_logins = %s WHERE id = %s", (failures, row["id"]))
        audit.write_audit(audit.LOGIN_FAILURE, audit.FAILURE, target="session",
                          details={"reason": "wrong_password", "failed_attempts": failures}, **actor)
        return LoginResult(None, GENERIC_LOGIN_ERROR)

    if password_hasher.check_needs_rehash(row["password_hash"]):
        run_query("UPDATE users SET password_hash = %s, updated_at = now() WHERE id = %s",
                  (hash_password(password), row["id"]))
    run_query("UPDATE users SET failed_logins = 0, locked_until = NULL WHERE id = %s", (row["id"],))
    audit.write_audit(audit.LOGIN_SUCCESS, audit.SUCCESS, target="session", **actor)
    return LoginResult(row["id"], None)


# ---------------------------------------------------------------------------
# Sessions
# ---------------------------------------------------------------------------

def start_session(user_id: int) -> str:
    """Create a new session and return the raw token for the cookie."""
    run_query("DELETE FROM sessions WHERE expires_at < now() OR last_seen_at < now() - %s",
              (IDLE_TIMEOUT,))                             # tidy up old sessions
    old_token = request.cookies.get(SESSION_COOKIE)
    if old_token:
        run_query("DELETE FROM sessions WHERE token_hash = %s", (token_digest(old_token),))

    token = secrets.token_urlsafe(32)                      # 256 bits
    run_query(
        """INSERT INTO sessions (token_hash, user_id, csrf_token, expires_at)
           VALUES (%s, %s, %s, now() + %s)""",
        (token_digest(token), user_id, secrets.token_urlsafe(32), ABSOLUTE_TIMEOUT))
    return token


def end_session() -> None:
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        run_query("DELETE FROM sessions WHERE token_hash = %s", (token_digest(token),))


def load_current_user() -> None:
    """before_request: find the user from the session cookie (or none)."""
    g.user = None
    if request.endpoint == "static":
        return
    token = request.cookies.get(SESSION_COOKIE)
    if not token or len(token) > 128:
        return

    digest = token_digest(token)
    row = run_one(
        """SELECT s.user_id, s.csrf_token, u.username, u.display_name
           FROM sessions s JOIN users u ON u.id = s.user_id
           WHERE s.token_hash = %s
             AND s.expires_at > now()
             AND s.last_seen_at > now() - %s
             AND NOT u.is_disabled""",
        (digest, IDLE_TIMEOUT))
    if row is None:
        g.drop_session_cookie = True
        return

    # Background polling (audit live view) must not keep an idle session alive.
    if request.headers.get(POLL_HEADER) != "1":
        run_query("UPDATE sessions SET last_seen_at = now() WHERE token_hash = %s", (digest,))
    roles = [Role(r["role_code"]) for r in
             run_query("SELECT role_code FROM user_roles WHERE user_id = %s ORDER BY role_code",
                       (row["user_id"],))]
    g.user = CurrentUser(id=row["user_id"], username=row["username"],
                         display_name=row["display_name"], roles=roles,
                         csrf_token=row["csrf_token"])
