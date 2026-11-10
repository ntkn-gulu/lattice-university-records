"""Skeleton checks: app starts, database is reachable, errors stay safe."""
import pytest

from lattice import create_app
from conftest import observe
from lattice.config import ConfigError


def test_health_reports_database_up(client):
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.get_json() == {"status": "ok", "database": "ok"}


def test_security_headers_on_every_response(client):
    response = client.get("/")
    csp = response.headers["Content-Security-Policy"]
    assert "script-src 'self'" in csp
    assert "frame-ancestors 'none'" in csp
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Cache-Control"] == "no-store"
    assert len(response.headers["X-Request-ID"]) == 12


def test_unknown_page_returns_generic_404(client):
    response = client.get("/no-such-page")
    assert response.status_code == 404
    assert b"Not found" in response.data
    observe("Unknown page → 404 with the short generic page")


def test_crash_page_hides_internal_details(app):
    secret_text = "SELECT password_hash FROM users -- db password=hunter2"

    @app.get("/boom")
    def boom():
        raise RuntimeError(secret_text)

    response = app.test_client().get("/boom")
    body = response.get_data(as_text=True)
    assert response.status_code == 500
    assert "Something went wrong" in body
    for leaked in ("Traceback", "RuntimeError", "SELECT", "password", "hunter2"):
        assert leaked not in body
    observe("500 page says “Something went wrong” with a request ID; none of Traceback, RuntimeError, "
            "SELECT, password, hunter2 appear")


def test_app_refuses_to_start_without_secret(monkeypatch):
    monkeypatch.delenv("LATTICE_SECRET_KEY", raising=False)
    with pytest.raises(ConfigError):
        create_app()
