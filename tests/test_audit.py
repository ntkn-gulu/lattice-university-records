"""Audit-log tests (T14 is in test_authorization; here T20, T31 and chain checks)."""
import logging
import os

from conftest import DEMO_PASSWORD, enrollment_id_of, last_audit, observe, super_connect

from lattice.auth import SESSION_COOKIE

REQUIRED_FIELDS = ("occurred_at", "actor_username", "event_type", "target", "result", "details")


def test_t20_rejected_privileged_action_appears_in_audit_log(as_user):
    hoa = as_user("registrar.hoa")
    response = hoa.post(f"/grades/{enrollment_id_of('523H0101', 'IS101')}", {"score": "10"})
    assert response.status_code == 403

    entry = last_audit("GRADE_UPDATE_DENIED")
    assert entry["actor_username"] == "registrar.hoa"
    assert entry["result"] == "DENIED"
    assert entry["details"]["permission"] == "grade.write"
    for field in REQUIRED_FIELDS:                          # the six fields from the brief
        assert entry[field] not in (None, ""), field
    observe(f"Row #{entry['id']}: {entry['occurred_at'].isoformat(timespec='seconds')} · {entry['actor_username']} · "
            f"{entry['event_type']} · {entry['target']} · {entry['result']} · permission "
            f"{entry['details']['permission']}")


def test_every_required_event_type_is_written(as_user, client):
    """Successful login, failed login, logout, user creation/disabling, role assignment/removal,
    grade creation/modification, rejected grade modification, rejected record access."""
    from conftest import login, page_csrf
    login(client, "stu.an", "wrong")
    login(client, "stu.an")
    client.post("/logout", data={"csrf_token": page_csrf(client, "/")})
    linh = as_user("admin.linh")
    linh.post("/users", {"username": "temp.user", "display_name": "Temp", "password": "a-long-demo-password"})
    linh.post("/users/temp.user/disable")
    linh.post("/users/stu.ha/roles", {"role": "lecturer"})
    linh.post("/users/stu.ha/roles/lecturer/remove")
    tuan = as_user("lec.tuan")
    tuan.post(f"/grades/{enrollment_id_of('523H0103', 'IS101')}", {"score": "6"})
    tuan.post(f"/grades/{enrollment_id_of('523H0101', 'IS101')}", {"score": "9"})
    as_user("lec.mai").post(f"/grades/{enrollment_id_of('523H0101', 'IS101')}", {"score": "1"})
    as_user("stu.an").get("/students/523H0102")

    for event in ("LOGIN_SUCCESS", "LOGIN_FAILURE", "LOGOUT", "USER_CREATED", "USER_DISABLED",
                  "ROLE_ASSIGNED", "ROLE_REMOVED", "GRADE_CREATED", "GRADE_UPDATED",
                  "GRADE_UPDATE_DENIED", "RECORD_ACCESS_DENIED"):
        assert last_audit(event) is not None, event
    observe("All 11 required event types were written: LOGIN_SUCCESS, LOGIN_FAILURE, LOGOUT, USER_CREATED, "
            "USER_DISABLED, ROLE_ASSIGNED, ROLE_REMOVED, GRADE_CREATED, GRADE_UPDATED, GRADE_UPDATE_DENIED, "
            "RECORD_ACCESS_DENIED")


def test_t31_no_passwords_tokens_or_db_credentials_in_logs(as_user, client, caplog):
    caplog.set_level(logging.DEBUG)
    from conftest import login, page_csrf
    login(client, "stu.an")
    token = client.get_cookie(SESSION_COOKIE).value
    csrf = page_csrf(client, "/")
    client.post("/logout", data={"csrf_token": csrf})
    as_user("admin.linh").post("/users", {"username": "secret.test", "display_name": "S",
                                          "password": "a-very-secret-password-123"})

    secrets = [DEMO_PASSWORD, "a-very-secret-password-123", token, csrf,
               os.environ["URS_APP_PASSWORD"], os.environ["URS_OWNER_PASSWORD"],
               os.environ["POSTGRES_SUPERUSER_PASSWORD"], os.environ["LATTICE_SECRET_KEY"]]
    with super_connect() as conn:
        all_rows = str(conn.execute("SELECT * FROM lattice.audit_log").fetchall())
    for secret in secrets:
        assert secret not in all_rows
        assert secret not in caplog.text                   # server log too
    observe(f"{len(secrets)} secret values (2 passwords, session token, CSRF token, 3 DB passwords, "
            "secret key) searched in every audit row and the server log: 0 found")


def test_secret_looking_detail_keys_are_removed():
    from lattice.audit import clean_details
    cleaned = clean_details({"password": "x", "csrf_token": "y", "nested": {"api_key": "z"},
                             "course": "IS101"})
    assert cleaned == {"password": "[removed]", "csrf_token": "[removed]",
                       "nested": {"api_key": "[removed]"}, "course": "IS101"}
    observe("password, csrf_token, nested api_key → [removed]; course kept")


def test_auditor_verifies_the_chain(as_user):
    response = as_user("auditor.minh").post("/audit/verify")
    data = response.get_json()
    assert response.status_code == 200 and data["ok"] is True and data["checked"] > 1
    observe(f"Auditor verify: {data['checked']} rows checked, chain ok")
    assert last_audit("AUDIT_CHAIN_VERIFIED")["result"] == "SUCCESS"


def test_only_the_auditor_reads_the_log(as_user):
    for username in ("registrar.hoa", "admin.linh", "lec.tuan", "stu.an"):
        assert as_user(username).get("/audit").status_code == 403, username


def test_audit_filters_are_validated(as_user):
    minh = as_user("auditor.minh")
    assert minh.get("/audit", query_string={"event": "LOGIN_FAILURE"}).status_code == 200
    assert minh.get("/audit", query_string={"event": "x' OR 1=1"}).status_code == 400
    assert minh.get("/audit", query_string={"limit": "100000"}).status_code == 400
