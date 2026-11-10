"""T23: default-deny for routes — every route declares who may use it."""
import pytest

from conftest import observe
from lattice.authz import check_all_routes_protected, route_access_table

PUBLIC_ROUTES = {"/login", "/healthz"}


def test_t23_every_route_has_an_access_rule(app):
    table = route_access_table(app)
    assert table, "no routes found"
    assert [r["path"] for r in table if r["access"] == "none"] == []
    assert {r["path"] for r in table if r["access"] == "public"} == PUBLIC_ROUTES
    observe(f"{len(table)} route rules scanned: 0 without a rule; public only {sorted(PUBLIC_ROUTES)}")


def test_t23_app_refuses_to_start_with_an_unprotected_route(app):
    @app.get("/forgotten-admin-tool")
    def forgotten():                                       # no @public / @authenticated / @require
        return "oops"

    with pytest.raises(RuntimeError, match="forgotten-admin-tool") as caught:
        check_all_routes_protected(app)
    observe(f"Start-up check stops the app: {caught.value}")
