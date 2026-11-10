"""Helpers shared by the views."""
from flask import g, jsonify, render_template, request

from ..errors import wants_json


def payload() -> dict:
    """Request data from a JSON body or a form, as a plain dict."""
    if request.is_json:
        data = request.get_json(silent=True)
        return data if isinstance(data, dict) else {}
    return request.form.to_dict()


def respond(template: str, status: int = 200, **data):
    """HTML page for browsers, JSON for fetch() calls and tests."""
    if wants_json():
        return jsonify(data), status
    return render_template(template, **data), status


def current_student() -> dict | None:
    """The student record that belongs to the logged-in user, if any."""
    from ..db import run_one
    return run_one("SELECT * FROM students WHERE user_id = %s", (g.user.id,))
