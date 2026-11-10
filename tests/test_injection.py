"""Injection and input-validation tests (T18, T19, T25)."""
import pytest

from conftest import enrollment_id_of, login, observe, score_of

from lattice.auth import GENERIC_LOGIN_ERROR

AN = "523H0101"
SQLI_STRINGS = [
    "' OR '1'='1' --",
    "admin.linh'--",
    "x'; DROP TABLE lattice.grades; --",
    "' UNION SELECT password_hash FROM lattice.users --",
]


# ---------- T18: SQL injection ----------

@pytest.mark.parametrize("payload", SQLI_STRINGS)
def test_t18_sql_injection_in_login_does_not_log_in(client, payload):
    response = login(client, payload, payload)
    assert response.status_code == 401                     # normal failure, not a 500
    assert GENERIC_LOGIN_ERROR in response.get_data(as_text=True)
    observe(f"Login with {payload!r} → 401 generic message (no login, no DB error)")


@pytest.mark.parametrize("payload", SQLI_STRINGS + ["%", "_"])
def test_t18_sql_injection_in_search_matches_nothing(as_user, payload):
    response = as_user("registrar.hoa").get("/students", query_string={"q": payload})
    assert response.status_code == 200
    assert response.get_json()["students"] == []           # treated as plain text
    assert score_of(AN, "IS101") == "8.50"                 # grades table still there
    observe(f"Search {payload!r} → 200 with 0 rows; grades table intact")


def test_t18_injection_in_url_is_rejected_before_the_database(as_user):
    response = as_user("registrar.hoa").get("/students/523H0101' OR '1'='1")
    assert response.status_code == 404
    observe("Injection in the URL fails the student-number format check → 404 before any SQL")


# ---------- T19: stored XSS ----------

XSS = '<script>alert("xss")</script><img src=x onerror="alert(1)">'


def test_t19_stored_script_is_shown_as_text_not_run(as_user):
    an = as_user("stu.an")
    assert an.post("/me/contact", {"email": "an.nguyen@student.lattice.edu",
                                   "phone": "0901 234 101", "address": XSS}).status_code == 200

    page = as_user("registrar.hoa").get_html(f"/students/{AN}")
    html = page.get_data(as_text=True)
    assert page.status_code == 200
    assert "<script>alert" not in html and "<img src=x" not in html
    assert "&lt;script&gt;alert(&#34;xss&#34;)&lt;/script&gt;" in html   # encoded output
    assert "script-src 'self'" in page.headers["Content-Security-Policy"]  # second layer
    observe("Registrar page shows &lt;script&gt;alert(&#34;xss&#34;)&lt;/script&gt; as text; "
            "no raw <script> or <img onerror>; CSP script-src 'self'")


# ---------- T25: invalid grade values ----------

@pytest.mark.parametrize("bad_score", ["11", "-1", "abc", "9.999", "NaN", "Infinity", "", "1e1",
                                       "+5", "10.5", "0x9", True, None])
def test_t25_invalid_grade_is_rejected_and_unchanged(as_user, bad_score):
    tuan = as_user("lec.tuan")
    response = tuan.post(f"/grades/{enrollment_id_of(AN, 'IS101')}", {"score": bad_score})
    assert response.status_code == 400
    assert response.get_json()["field"] == "score"
    assert score_of(AN, "IS101") == "8.50"
    observe(f"score {bad_score!r} → 400 (field score); DB still 8.50")


@pytest.mark.parametrize("field,value", [("phone", "<b>call me</b>"), ("email", "not-an-email"),
                                         ("address", "x" * 201)])
def test_invalid_contact_info_is_rejected(as_user, field, value):
    data = {"email": "an.nguyen@student.lattice.edu", "phone": "0901 234 101", "address": "ok"}
    response = as_user("stu.an").post("/me/contact", data | {field: value})
    assert response.status_code == 400 and response.get_json()["field"] == field
