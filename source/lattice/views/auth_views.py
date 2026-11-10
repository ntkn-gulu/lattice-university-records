"""Login and logout."""
from flask import Blueprint, current_app, g, redirect, render_template, request, url_for

from .. import audit
from ..auth import (ABSOLUTE_TIMEOUT, GENERIC_LOGIN_ERROR, SESSION_COOKIE, attempt_login,
                    end_session, start_session)
from ..authz import authenticated, is_safe_next, public
from ..db import commit_now, run_query

bp = Blueprint("auth", __name__)


@bp.context_processor
def login_texts():
    # The page script shows this same text after a failed sign-in.
    return {"generic_error": GENERIC_LOGIN_ERROR}


def demo_accounts() -> list[dict]:
    """Demo mode only: usernames and roles to click on (never passwords)."""
    if not current_app.config.get("DEMO_MODE"):
        return []
    return run_query(
        """SELECT u.username, u.is_disabled, string_agg(ur.role_code, ' + ' ORDER BY ur.role_code) AS roles
           FROM users u JOIN user_roles ur ON ur.user_id = u.id
           GROUP BY u.id
           ORDER BY min(CASE ur.role_code WHEN 'student' THEN 1 WHEN 'lecturer' THEN 2
                        WHEN 'registrar' THEN 3 WHEN 'auditor' THEN 4 ELSE 5 END), u.username""")


def set_session_cookie(response, token: str):
    response.set_cookie(SESSION_COOKIE, token, httponly=True, samesite="Strict",
                        secure=current_app.config["SESSION_COOKIE_SECURE"], path="/",
                        max_age=int(ABSOLUTE_TIMEOUT.total_seconds()))
    return response


@bp.route("/login", methods=["GET", "POST"])
@public
def login():
    next_path = request.values.get("next")
    if not is_safe_next(next_path):
        next_path = None

    if request.method != "POST":                           # GET and HEAD only show the form
        if g.get("user") is not None:
            return redirect(next_path or url_for("home.index"))
        return render_template("login.html", error=None, next_path=next_path, username="",
                               demo_accounts=demo_accounts())

    # A POST always runs a fresh login, even if the browser already holds a
    # session: start_session() deletes that old token (no session swap).

    username = request.form.get("username", "")
    result = attempt_login(username, request.form.get("password", ""))
    if result.error:
        commit_now()                                       # keep the audit row and failure counter
        return render_template("login.html", error=result.error, next_path=next_path,
                               username=username[:32], demo_accounts=demo_accounts()), 401

    token = start_session(result.user_id)
    return set_session_cookie(redirect(next_path or url_for("home.index")), token)


@bp.post("/logout")
@authenticated
def logout():
    audit.write_audit(audit.LOGOUT, audit.SUCCESS, target="session")
    end_session()
    response = redirect(url_for("auth.login"))
    response.delete_cookie(SESSION_COOKIE, path="/")
    return response
