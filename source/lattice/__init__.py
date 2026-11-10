"""Lattice — University Records System (Flask app factory)."""
import logging

from flask import Flask, g

from .auth import SESSION_COOKIE, load_current_user
from .authz import check_all_routes_protected
from .config import load_config
from .csrf import register_csrf
from .db import init_db
from .errors import register_error_handlers
from .security_headers import register_security_headers
from .ui import register_ui
from .views import (admin_views, audit_views, auth_views, course_views, grade_views, home_views,
                    student_views)


def drop_stale_session_cookie(response):
    if g.get("drop_session_cookie"):
        response.delete_cookie(SESSION_COOKIE, path="/")
    return response


def create_app(overrides: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.update(load_config())
    if overrides:
        app.config.update(overrides)

    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    # Order matters: request ID -> current user -> CSRF check.
    init_db(app)
    register_security_headers(app)
    app.before_request(load_current_user)
    app.after_request(drop_stale_session_cookie)
    register_csrf(app)
    register_error_handlers(app)

    app.jinja_env.globals["current_user"] = lambda: g.get("user")
    register_ui(app)

    for blueprint in (auth_views.bp, home_views.bp, student_views.bp, course_views.bp,
                      grade_views.bp, audit_views.bp, admin_views.bp):
        app.register_blueprint(blueprint)

    check_all_routes_protected(app)                        # refuse to start with an open route
    return app
