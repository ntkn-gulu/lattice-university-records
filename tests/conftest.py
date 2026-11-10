"""Shared pytest fixtures.

Tests talk to the real PostgreSQL container (docker compose up -d), using the
separate database lattice_test, so the demo database stays clean.
Direct database fixtures never commit: every change is rolled back.
"""
import os

os.environ["DB_NAME"] = "lattice_test"                     # must be set before the app reads its config

import re  # noqa: E402

import psycopg  # noqa: E402
import pytest  # noqa: E402
from psycopg.rows import dict_row  # noqa: E402

import bench_recorder  # noqa: E402
from bench_recorder import observe, quiet  # noqa: E402,F401  (tests import these from conftest)
from bench_recorder import pytest_runtest_makereport, pytest_sessionfinish  # noqa: E402,F401  (hooks)
from lattice import create_app  # noqa: E402
from lattice.config import load_config  # noqa: E402

DEMO_PASSWORD = "Lattice#2026"
CSRF_FIELD = re.compile(r'name="csrf_token" value="([^"]+)"')


@pytest.fixture()
def app():
    app = create_app({"TESTING": True})
    yield app


@pytest.fixture()
def client(app):
    return app.test_client()


def page_csrf(client, path: str = "/login") -> str:
    """Open a page and read the CSRF token from its form."""
    with quiet():                                          # setup step, not part of the test trail
        html = client.get(path).get_data(as_text=True)
    match = CSRF_FIELD.search(html)
    assert match, f"no CSRF token on {path}"
    return match.group(1)


def login(client, username: str, password: str = DEMO_PASSWORD):
    token = page_csrf(client, "/login")
    return client.post("/login", data={"username": username, "password": password,
                                       "csrf_token": token})


def connect(user: str, password: str) -> psycopg.Connection:
    info = load_config()["DB_CONNINFO"]
    return psycopg.connect(host=info["host"], port=info["port"], dbname=info["dbname"],
                           user=user, password=password, row_factory=dict_row,
                           options="-c search_path=lattice")


def super_connect() -> psycopg.Connection:
    return connect("postgres", os.environ["POSTGRES_SUPERUSER_PASSWORD"])


@pytest.fixture()
def app_db():
    """Connection as urs_app: exactly the rights the web app has."""
    conn = connect("urs_app", os.environ["URS_APP_PASSWORD"])
    yield conn
    conn.rollback()
    conn.close()


@pytest.fixture()
def super_db():
    """Connection as the container superuser: plays an attacker with full DB access (TB3)."""
    conn = super_connect()
    yield conn
    conn.rollback()
    conn.close()


# ---------- test report (bench_recorder) ----------

_bench_conn = {}


def _bench_db() -> psycopg.Connection:
    """One autocommit superuser connection, only for reading audit rows for the report."""
    if "conn" not in _bench_conn:
        conn = super_connect()
        conn.autocommit = True
        _bench_conn["conn"] = conn
    return _bench_conn["conn"]


def _max_audit_id() -> int:
    return _bench_db().execute("SELECT coalesce(max(id), 0) AS m FROM lattice.audit_log").fetchone()["m"]


def _audit_rows_after(audit_id: int) -> list[dict]:
    return _bench_db().execute(
        "SELECT id, event_type, result, actor_username, target FROM lattice.audit_log "
        "WHERE id > %s ORDER BY id", (audit_id,)).fetchall()


def _server_version() -> str:
    return _bench_db().execute("SHOW server_version").fetchone()["server_version"]


def observe_error(caught, action: str):
    """Note the exact error the database (or app) gave for a refused action."""
    first_line = str(caught.value).splitlines()[0] if str(caught.value) else ""
    observe(f"{action} → refused: {type(caught.value).__name__}: {first_line}")


bench_recorder.configure_database(_max_audit_id, _audit_rows_after, _server_version)


@pytest.fixture(autouse=True)
def bench_trail(request):
    """Record the HTTP requests and audit rows of each test for the report."""
    bench_recorder.begin(request.node)
    yield
    bench_recorder.end()


# Tables restored after every test (parents first). The audit log is NOT
# restored: it is append-only by design, so it simply keeps growing.
SNAPSHOT_TABLES = ("users", "user_roles", "students", "course_assignments", "enrollments", "grades")


@pytest.fixture(scope="session", autouse=True)
def snapshot_seed_data():
    """Copy the seed data once, before any test changes it."""
    with super_connect() as conn:
        conn.execute("DROP SCHEMA IF EXISTS test_snapshot CASCADE")
        conn.execute("CREATE SCHEMA test_snapshot")
        for table in SNAPSHOT_TABLES:                      # constant names, not user input
            conn.execute(f"CREATE TABLE test_snapshot.{table} AS SELECT * FROM lattice.{table}")
    yield


@pytest.fixture(autouse=True)
def restore_seed_data():
    """Tests through the app commit for real; put the seed data back after each test."""
    yield
    with super_connect() as conn:
        conn.execute("TRUNCATE lattice.sessions, " +
                     ", ".join(f"lattice.{t}" for t in SNAPSHOT_TABLES))
        for table in SNAPSHOT_TABLES:
            conn.execute(f"INSERT INTO lattice.{table} OVERRIDING SYSTEM VALUE "
                         f"SELECT * FROM test_snapshot.{table}")


JSON_HEADERS = {"Accept": "application/json"}


class UserClient:
    """A logged-in test client that talks JSON, like the page's fetch() calls."""

    def __init__(self, app, username: str):
        self.username = username
        self.client = app.test_client()
        with quiet():                                      # logging in is setup, not the test itself
            response = login(self.client, username)
            assert response.status_code == 302, f"login failed for {username}"
            self.csrf = page_csrf(self.client, "/")

    def get(self, path: str, **kwargs):
        return self.client.get(path, headers=JSON_HEADERS, **kwargs)

    def get_html(self, path: str):
        return self.client.get(path, headers={"Accept": "text/html"})

    def post(self, path: str, data: dict | None = None):
        return self.client.post(path, json=data or {},
                                headers=JSON_HEADERS | {"X-CSRF-Token": self.csrf})


@pytest.fixture()
def as_user(app):
    return lambda username: UserClient(app, username)


def db_value(sql: str, params: tuple = ()):
    """First column of the first row, read as superuser in lattice_test."""
    with super_connect() as conn:
        row = conn.execute(sql, params).fetchone()
        return None if row is None else next(iter(row.values()))


def enrollment_id_of(student_number: str, course_code: str) -> int:
    return db_value(
        """SELECT e.id FROM lattice.enrollments e
           JOIN lattice.students s ON s.id = e.student_id
           JOIN lattice.courses  c ON c.id = e.course_id
           WHERE s.student_number = %s AND c.code = %s""", (student_number, course_code))


def score_of(student_number: str, course_code: str):
    value = db_value(
        """SELECT g.score FROM lattice.grades g
           JOIN lattice.enrollments e ON e.id = g.enrollment_id
           JOIN lattice.students s ON s.id = e.student_id
           JOIN lattice.courses  c ON c.id = e.course_id
           WHERE s.student_number = %s AND c.code = %s""", (student_number, course_code))
    return None if value is None else str(value)


def last_audit(event_type: str | None = None) -> dict | None:
    """Newest audit row (optionally of one event type), read as superuser."""
    with super_connect() as conn:
        if event_type:
            return conn.execute("SELECT * FROM lattice.audit_log WHERE event_type = %s "
                                "ORDER BY id DESC LIMIT 1", (event_type,)).fetchone()
        return conn.execute("SELECT * FROM lattice.audit_log ORDER BY id DESC LIMIT 1").fetchone()
