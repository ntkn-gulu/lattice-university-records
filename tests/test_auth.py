"""Authentication and session tests (T01–T04, T21, T22, T28, T32)."""
import statistics
import time

from conftest import DEMO_PASSWORD, last_audit, login, observe, page_csrf

from lattice.auth import GENERIC_LOGIN_ERROR, SESSION_COOKIE


def session_cookie(client):
    cookie = client.get_cookie(SESSION_COOKIE)
    return cookie.value if cookie else None


def is_rejected(response) -> bool:
    """Not logged in: browsers are sent to /login, other clients get 401."""
    if response.status_code == 302:
        return "/login" in response.headers["Location"]
    return response.status_code == 401


# ---------- T01–T03 ----------

def test_t01_correct_username_and_password(client):
    response = login(client, "stu.an")
    assert response.status_code == 302 and response.headers["Location"] == "/"
    assert session_cookie(client)
    home = client.get("/")
    assert home.status_code == 200 and "Nguyễn Văn An" in home.get_data(as_text=True)
    assert last_audit("LOGIN_SUCCESS")["actor_username"] == "stu.an"
    observe(f"Redirect to {response.headers['Location']}; new {len(session_cookie(client))}-char session "
            "cookie; home page greets Nguyễn Văn An")


def test_t02_wrong_password_gives_generic_message(client):
    response = login(client, "stu.an", "not-the-password")
    body = response.get_data(as_text=True)
    assert response.status_code == 401
    assert GENERIC_LOGIN_ERROR in body
    assert session_cookie(client) is None
    entry = last_audit("LOGIN_FAILURE")
    assert entry["actor_username"] == "stu.an" and entry["result"] == "FAILURE"
    observe(f"Page shows only “{GENERIC_LOGIN_ERROR}”; no session cookie")


def test_t03_disabled_account_cannot_log_in(client):
    response = login(client, "stu.old")                    # correct password, disabled account
    assert response.status_code == 401
    assert GENERIC_LOGIN_ERROR in response.get_data(as_text=True)
    assert session_cookie(client) is None
    assert last_audit("LOGIN_FAILURE")["details"]["reason"] == "account_disabled"
    observe(f"Same message “{GENERIC_LOGIN_ERROR}”; audit reason = account_disabled; no session")


# ---------- T04: session after logout ----------

def test_t04_session_cannot_be_reused_after_logout(client, app):
    login(client, "stu.an")
    stolen = session_cookie(client)
    assert client.get("/").status_code == 200

    client.post("/logout", data={"csrf_token": page_csrf(client, "/")})
    assert last_audit("LOGOUT")["actor_username"] == "stu.an"

    attacker = app.test_client()
    attacker.set_cookie(SESSION_COOKIE, stolen)
    assert is_rejected(attacker.get("/"))
    assert is_rejected(attacker.get("/", headers={"Accept": "text/html"}))
    observe("Copied cookie after logout: 401 for API calls, redirect to /login for the browser")


# ---------- T21: session fixation ----------

def test_t21_login_issues_a_new_session_token(client, app):
    planted = "attacker-chosen-session-value"
    client.set_cookie(SESSION_COOKIE, planted)
    login(client, "stu.an")
    assert session_cookie(client) not in (None, planted)

    # The attacker plants their OWN valid session in the victim's browser.
    attacker = app.test_client()
    login(attacker, "stu.binh")
    planted_valid = session_cookie(attacker)
    victim = app.test_client()
    victim.set_cookie(SESSION_COOKIE, planted_valid)
    victim.post("/login", data={"username": "stu.an", "password": DEMO_PASSWORD,
                                "csrf_token": page_csrf(victim, "/")})
    assert session_cookie(victim) != planted_valid         # victim gets a fresh token …
    assert is_rejected(attacker.get("/"))                  # … and the planted one is deleted
    observe("Planted value replaced by a fresh token; the planted valid session no longer works")


# ---------- T22: CSRF ----------

def test_t22_post_without_csrf_token_is_rejected(client):
    login(client, "stu.an")
    response = client.post("/logout")                      # no token
    assert response.status_code == 400
    assert client.get("/").status_code == 200              # still logged in: nothing changed
    assert last_audit("CSRF_REJECTED")["result"] == "DENIED"
    observe("POST /logout without token → 400; the user is still logged in (nothing changed)")


def test_login_form_without_csrf_token_is_rejected(client):
    response = client.post("/login", data={"username": "stu.an", "password": DEMO_PASSWORD})
    assert response.status_code == 400
    assert session_cookie(client) is None
    observe("Login form without token → 400; no session cookie")


# ---------- T28: no username enumeration ----------

def test_t28_unknown_user_and_wrong_password_look_the_same(client):
    def timed(username):
        started = time.perf_counter()
        response = login(client, username, "wrong-password")
        return response, time.perf_counter() - started

    known = [timed("stu.binh") for _ in range(3)]
    unknown = [timed("nobody.here") for _ in range(3)]

    assert {r.status_code for r, _ in known + unknown} == {401}
    assert {GENERIC_LOGIN_ERROR in r.get_data(as_text=True) for r, _ in known + unknown} == {True}
    ratio = statistics.median(t for _, t in unknown) / statistics.median(t for _, t in known)
    assert 0.5 < ratio < 2.0, f"timing differs too much (ratio {ratio:.2f})"
    observe(f"Median time: existing user {statistics.median(t for _, t in known):.3f} s, "
            f"unknown user {statistics.median(t for _, t in unknown):.3f} s (ratio {ratio:.2f}); "
            "same status 401 and same message")
    assert last_audit("LOGIN_FAILURE")["details"]["reason"] == "unknown_user"
    assert "nobody.here" not in str(last_audit("LOGIN_FAILURE"))   # typed name is not logged


# ---------- T32: lockout ----------

def test_t32_account_locks_after_repeated_failures(client):
    for _ in range(5):
        assert login(client, "stu.giang", "wrong-password").status_code == 401
    locked = last_audit("ACCOUNT_LOCKED")
    assert locked["actor_username"] == "stu.giang"

    response = login(client, "stu.giang")                  # correct password, but locked
    assert response.status_code == 401
    assert GENERIC_LOGIN_ERROR in response.get_data(as_text=True)
    assert last_audit("LOGIN_FAILURE")["details"]["reason"] == "account_locked"
    observe("5 wrong passwords → ACCOUNT_LOCKED; then the correct password → 401, same message, "
            "reason account_locked")


def test_background_polling_does_not_keep_an_idle_session_alive(client):
    from conftest import super_connect
    from lattice.auth import token_digest
    login(client, "auditor.minh")
    digest = token_digest(session_cookie(client))
    with super_connect() as conn:                          # pretend the user left 25 minutes ago
        conn.execute("UPDATE lattice.sessions SET last_seen_at = now() - interval '25 minutes' "
                     "WHERE token_hash = %s", (digest,))

    def idle_minutes():
        with super_connect() as conn:
            return conn.execute("SELECT extract(epoch FROM now() - last_seen_at) / 60 AS m "
                                "FROM lattice.sessions WHERE token_hash = %s", (digest,)).fetchone()["m"]

    poll = client.get("/audit?after=0&format=json", headers={"X-Lattice-Poll": "1"})
    assert poll.status_code == 200
    assert idle_minutes() > 24                             # polling did not reset the idle clock
    client.get("/", headers={"Accept": "text/html"})
    assert idle_minutes() < 1                              # a real page view does


def test_head_request_does_not_attempt_a_login(client):
    before = last_audit()["id"]
    assert client.head("/login").status_code == 200
    assert last_audit()["id"] == before                    # no LOGIN_FAILURE row was written


def test_open_redirect_after_login_is_ignored(client):
    token = page_csrf(client, "/login")
    response = client.post("/login", data={"username": "stu.an", "password": DEMO_PASSWORD,
                                           "csrf_token": token, "next": "//evil.example/steal"})
    assert response.headers["Location"] == "/"


def test_session_cookie_flags(client):
    response = login(client, "stu.an")
    header = response.headers["Set-Cookie"]
    assert "HttpOnly" in header and "SameSite=Strict" in header and "Path=/" in header
