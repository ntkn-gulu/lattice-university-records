"""Safe error pages.

Users only see a short message and a request ID. Stack traces, SQL and
settings are written to the server log, never to the page.
JSON clients get the same information as JSON.
"""
import logging

from flask import Flask, g, jsonify, render_template, request
from werkzeug.exceptions import HTTPException

from .validation import ValidationError

log = logging.getLogger("lattice")

MESSAGES = {
    400: ("Bad request",          "We could not read that request. Please check the form and try again."),
    401: ("Please sign in",       "You need to sign in to see this page."),
    403: ("Access denied",        "You do not have permission for this action. This attempt was recorded."),
    404: ("Not found",            "This page does not exist, or you cannot see it."),
    405: ("Not allowed",          "This action is not allowed here."),
    409: ("Not possible",         "This action cannot be done in the current state. Nothing was changed."),
    413: ("Too large",            "The data you sent is too large."),
    500: ("Something went wrong", "An unexpected error happened. No data was changed."),
}


def wants_json() -> bool:
    if request.is_json or request.args.get("format") == "json":
        return True
    best = request.accept_mimetypes.best_match(["application/json", "text/html"])
    return best == "application/json"


def render_error(status: int, message: str | None = None, field: str | None = None):
    title, default_message = MESSAGES.get(status, MESSAGES[500])
    message = message or g.get("denied_message") or default_message
    request_id = g.get("request_id", "-")
    audit_id = g.get("denied_audit_id")                    # set by authz.deny()
    if wants_json():
        body = {"error": title, "message": message, "request_id": request_id}
        if field:
            body["field"] = field
        if audit_id:
            body["audit_id"] = audit_id
        return jsonify(body), status
    return render_template("errors/error.html", status=status, title=title, message=message,
                           request_id=request_id, audit_id=audit_id), status


def register_error_handlers(app: Flask) -> None:
    @app.errorhandler(ValidationError)
    def handle_validation_error(error: ValidationError):
        return render_error(400, error.message, error.field)

    @app.errorhandler(HTTPException)
    def handle_http_error(error: HTTPException):
        return render_error(error.code or 500)

    @app.errorhandler(Exception)
    def handle_unexpected_error(error: Exception):
        log.exception("Unhandled error (request_id=%s)", g.get("request_id", "-"))
        return render_error(500)
