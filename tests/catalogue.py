"""Test catalogue: the 35 test cases of the report (T01–T35).

Each case lists the fixed fields of the brief (ID, precondition, role, request,
expected result) and the pytest functions that prove it. The other three
fields (actual result, pass/fail, evidence) are filled in from the real run by
bench_recorder.py, so the report always matches what the code did.

T01–T20 are the mandatory tests from the brief; T21–T35 are our own.
"""

GROUPS = {
    "auth":      "Authentication & sessions",
    "authz":     "Authorization",
    "input":     "Injection & validation",
    "audit":     "Audit log",
    "platform":  "Platform & secrets",
}

CASES = [
    # ---------- mandatory T01–T20 ----------
    {"id": "T01", "group": "auth", "title": "Correct username and password",
     "role": "Student (stu.an)",
     "precondition": "Active account stu.an with the demo password.",
     "request": "POST /login with username stu.an and the correct password",
     "expected": "Login succeeds: redirect to /, new session cookie, LOGIN_SUCCESS in the audit log.",
     "tests": ["test_t01_correct_username_and_password"]},

    {"id": "T02", "group": "auth", "title": "Wrong password",
     "role": "Anonymous (types stu.an)",
     "precondition": "Active account stu.an.",
     "request": "POST /login with username stu.an and a wrong password",
     "expected": "401 with the generic message only, no session cookie, LOGIN_FAILURE logged.",
     "tests": ["test_t02_wrong_password_gives_generic_message"]},

    {"id": "T03", "group": "auth", "title": "Disabled account tries to log in",
     "role": "Anonymous (types stu.old)",
     "precondition": "stu.old is disabled (is_disabled = true); the password is correct.",
     "request": "POST /login with username stu.old and the correct password",
     "expected": "401 with the same generic message, no session; reason account_disabled logged.",
     "tests": ["test_t03_disabled_account_cannot_log_in"]},

    {"id": "T04", "group": "auth", "title": "Reuse a session after logout",
     "role": "Student (stu.an), then an attacker with the copied cookie",
     "precondition": "stu.an is logged in; the session cookie value is copied.",
     "request": "POST /logout, then GET / with the copied cookie in a new client",
     "expected": "The old cookie is rejected (401 / redirect to /login); LOGOUT logged.",
     "tests": ["test_t04_session_cannot_be_reused_after_logout"]},

    {"id": "T05", "group": "auth", "title": "Look at the users table",
     "role": "DB account urs_app; System Administrator (admin.linh)",
     "precondition": "Seed data with 14 accounts.",
     "request": "SELECT username, password_hash FROM users; INSERT a plaintext password; GET /users as admin",
     "expected": "Only Argon2id hashes with a unique salt each; plaintext insert refused by a CHECK; "
                 "the users page never shows hashes.",
     "tests": ["test_t05_user_table_holds_only_argon2id_hashes",
               "test_database_refuses_a_plaintext_password",
               "test_administrator_user_list_has_no_password_hashes"]},

    {"id": "T06", "group": "authz", "title": "Student views own grades",
     "role": "Student (stu.an)",
     "precondition": "stu.an has grades in IS101 (8.50) and DB201 (9.00).",
     "request": "GET /students/523H0101/grades and GET /me",
     "expected": "Allowed (200) and the student's own scores are returned.",
     "tests": ["test_t06_student_views_own_grade"]},

    {"id": "T07", "group": "authz", "title": "Student changes the ID to another student (IDOR)",
     "role": "Student (stu.an)",
     "precondition": "Another student 523H0102 (stu.binh) exists.",
     "request": "GET /students/523H0102/grades and GET /students/523H0102",
     "expected": "Rejected with 404 (same as a missing record); RECORD_ACCESS_DENIED logged.",
     "tests": ["test_t07_student_cannot_open_another_students_record"]},

    {"id": "T08", "group": "authz", "title": "Student sends a grade change directly",
     "role": "Student (stu.an)",
     "precondition": "stu.an has 8.50 in IS101; no button exists for this.",
     "request": "POST /grades/<IS101 enrollment of stu.an> {score: 10}",
     "expected": "Rejected (403), score still 8.50, GRADE_UPDATE_DENIED logged.",
     "tests": ["test_t08_student_cannot_submit_a_grade_change"]},

    {"id": "T09", "group": "authz", "title": "Lecturer views an assigned class list",
     "role": "Lecturer (lec.tuan)",
     "precondition": "lec.tuan is assigned to IS101, not to SE301.",
     "request": "GET /courses/IS101, then GET /courses/SE301",
     "expected": "IS101 roster with scores is allowed (200); SE301 gives 404.",
     "tests": ["test_t09_lecturer_views_assigned_course_roster"]},

    {"id": "T10", "group": "authz", "title": "Lecturer changes a grade in an assigned course",
     "role": "Lecturer (lec.tuan)",
     "precondition": "stu.an has 8.50 in IS101; stu.chi has no IS101 grade yet.",
     "request": "POST /grades/<an, IS101> {score: 9.5}; POST /grades/<chi, IS101> {score: 7.25}",
     "expected": "Allowed (200); the new scores are saved; GRADE_UPDATED (old 8.50 → new 9.50) "
                 "and GRADE_CREATED logged.",
     "tests": ["test_t10_lecturer_updates_grade_in_assigned_course",
               "test_t10_lecturer_creates_a_new_grade"]},

    {"id": "T11", "group": "authz", "title": "Lecturer changes a grade in a course they do not teach",
     "role": "Lecturer (lec.mai, teaches SE301 only)",
     "precondition": "stu.an has 8.50 in IS101.",
     "request": "POST /grades/<an, IS101> {score: 0}; the same UPDATE straight in the DB as urs_app",
     "expected": "Rejected (404 from the app, error from the DB trigger); score still 8.50; "
                 "GRADE_UPDATE_DENIED logged.",
     "tests": ["test_t11_lecturer_cannot_modify_grade_in_unassigned_course",
               "test_t11_database_refuses_grade_from_unassigned_lecturer"]},

    {"id": "T12", "group": "authz", "title": "Registrar creates an enrollment",
     "role": "Registrar (registrar.hoa)",
     "precondition": "stu.ha (523H0105) is not enrolled in IS101.",
     "request": "POST /enrollments {student_number: 523H0105, course_code: IS101}",
     "expected": "Allowed (201); the enrollment exists; ENROLLMENT_CREATED logged.",
     "tests": ["test_t12_registrar_creates_enrollment"]},

    {"id": "T13", "group": "authz", "title": "Registrar tries to change a grade",
     "role": "Registrar (registrar.hoa)",
     "precondition": "stu.an has 8.50 in IS101.",
     "request": "GET /students/523H0101/grades, then POST /grades/<an, IS101> {score: 10}",
     "expected": "Reading is allowed (200); the change is rejected (403); score still 8.50.",
     "tests": ["test_t13_registrar_views_but_cannot_modify_grades"]},

    {"id": "T14", "group": "authz", "title": "Auditor reads the audit log",
     "role": "Security Auditor (auditor.minh)",
     "precondition": "The audit log has entries.",
     "request": "GET /audit",
     "expected": "Allowed (200); each entry has time, actor, event, target, result and details.",
     "tests": ["test_t14_auditor_reads_logs"]},

    {"id": "T15", "group": "authz", "title": "Auditor tries to change a student record",
     "role": "Security Auditor (auditor.minh)",
     "precondition": "Student 523H0101 is named Nguyễn Văn An.",
     "request": "POST /students/523H0101 {full_name: Changed, ...}",
     "expected": "Rejected (403); the record is unchanged; ACCESS_DENIED (student.update) logged.",
     "tests": ["test_t15_auditor_cannot_modify_a_student_record"]},

    {"id": "T16", "group": "authz", "title": "Administrator assigns a role",
     "role": "System Administrator (admin.linh)",
     "precondition": "stu.ha has only the Student role.",
     "request": "POST /users/stu.ha/roles {role: lecturer}",
     "expected": "Allowed (200); stu.ha now has Lecturer; ROLE_ASSIGNED logged.",
     "tests": ["test_t16_administrator_assigns_a_role"]},

    {"id": "T17", "group": "authz", "title": "Administrator tries to view grades (no other role)",
     "role": "System Administrator (admin.linh)",
     "precondition": "admin.linh holds only the Administrator role.",
     "request": "GET /students/523H0101/grades, /students/523H0101, /courses/IS101, /students",
     "expected": "Every request is rejected (403); ACCESS_DENIED logged.",
     "tests": ["test_t17_administrator_cannot_view_grades_without_another_role"]},

    {"id": "T18", "group": "input", "title": "SQL injection in login and search",
     "role": "Anonymous (login); Registrar (search)",
     "precondition": "Normal seed data.",
     "request": "Login and search with ' OR '1'='1' --, admin.linh'--, ; DROP TABLE ..., UNION SELECT ..., "
                "% and _; an injection string in the URL",
     "expected": "No login, no extra rows, no database error (401 / empty list / 404); grades table intact.",
     "tests": ["test_t18_sql_injection_in_login_does_not_log_in",
               "test_t18_sql_injection_in_search_matches_nothing",
               "test_t18_injection_in_url_is_rejected_before_the_database"]},

    {"id": "T19", "group": "input", "title": "Stored XSS: save a script, then show it",
     "role": "Student (stu.an) saves; Registrar (registrar.hoa) views",
     "precondition": "stu.an may edit own address.",
     "request": "POST /me/contact {address: <script>alert(\"xss\")</script><img onerror=...>}; "
                "GET /students/523H0101 as registrar",
     "expected": "The text is shown encoded (&lt;script&gt;...) and cannot run; CSP script-src 'self' is sent.",
     "tests": ["test_t19_stored_script_is_shown_as_text_not_run"]},

    {"id": "T20", "group": "audit", "title": "A rejected privileged action is logged",
     "role": "Registrar (registrar.hoa)",
     "precondition": "Registrar has no grade.write permission.",
     "request": "POST /grades/<an, IS101> {score: 10}",
     "expected": "403 and a GRADE_UPDATE_DENIED row with result DENIED and all six required fields.",
     "tests": ["test_t20_rejected_privileged_action_appears_in_audit_log",
               "test_every_required_event_type_is_written"]},

    # ---------- our own T21–T35 ----------
    {"id": "T21", "group": "auth", "title": "Session fixation",
     "role": "Attacker plants a cookie; Student (stu.an) logs in",
     "precondition": "The browser already holds a chosen or a valid foreign session cookie.",
     "request": "Set lattice_session to a planted value, then POST /login as stu.an",
     "expected": "Login issues a new token; the planted session is deleted and no longer works.",
     "tests": ["test_t21_login_issues_a_new_session_token"]},

    {"id": "T22", "group": "auth", "title": "State-changing POST without a CSRF token",
     "role": "Student (stu.an)",
     "precondition": "stu.an is logged in.",
     "request": "POST /logout without csrf_token; POST /login without csrf_token",
     "expected": "Rejected (400); nothing changes (still logged in); CSRF_REJECTED logged.",
     "tests": ["test_t22_post_without_csrf_token_is_rejected",
               "test_login_form_without_csrf_token_is_rejected"]},

    {"id": "T23", "group": "authz", "title": "Every route has an access rule (default-deny)",
     "role": "Developer / start-up check",
     "precondition": "The app is built with all blueprints.",
     "request": "Scan the route table; add a route with no rule and start the check again",
     "expected": "No route without a rule; only /login and /healthz are public; "
                 "an unprotected route stops the app at start-up.",
     "tests": ["test_t23_every_route_has_an_access_rule",
               "test_t23_app_refuses_to_start_with_an_unprotected_route"]},

    {"id": "T24", "group": "authz", "title": "Lecturer grades a student who is not enrolled",
     "role": "Lecturer (lec.tuan)",
     "precondition": "stu.binh dropped IS101 (status = dropped), last score 7.00.",
     "request": "POST /grades/<binh, IS101> {score: 10}; POST /grades/99999999",
     "expected": "Rejected (409 not enrolled / 404 unknown); score still 7.00; reason logged.",
     "tests": ["test_t24_lecturer_cannot_grade_a_student_who_is_not_enrolled"]},

    {"id": "T25", "group": "input", "title": "Grade outside 0–10 or not a number",
     "role": "Lecturer (lec.tuan)",
     "precondition": "stu.an has 8.50 in IS101.",
     "request": "POST /grades/<an, IS101> with 11, -1, abc, 9.999, NaN, Infinity, '', 1e1, +5, 10.5, 0x9, true, null",
     "expected": "Each value is rejected (400, field = score); the score stays 8.50.",
     "tests": ["test_t25_invalid_grade_is_rejected_and_unchanged",
               "test_database_refuses_grade_outside_0_to_10"]},

    {"id": "T26", "group": "authz", "title": "Administrator changes own roles",
     "role": "System Administrator (admin.linh)",
     "precondition": "admin.linh is logged in.",
     "request": "POST /users/admin.linh/roles {role: registrar}; POST /users/admin.linh/disable; "
                "INSERT a self-granted role as urs_app",
     "expected": "Rejected (403) and logged (reason own_account); the DB CHECK no_self_grant also refuses.",
     "tests": ["test_t26_administrator_cannot_change_own_roles",
               "test_t26_database_refuses_self_granted_role"]},

    {"id": "T27", "group": "authz", "title": "Role combination that breaks separation of duties",
     "role": "System Administrator (admin.linh)",
     "precondition": "auditor.minh holds the Auditor role.",
     "request": "POST /users/auditor.minh/roles {role: admin}; the same INSERT in the DB",
     "expected": "Rejected (409, separation_of_duties) and logged; the DB trigger also refuses.",
     "tests": ["test_t27_separation_of_duties_admin_plus_auditor_is_refused",
               "test_t27_database_refuses_admin_plus_auditor"]},

    {"id": "T28", "group": "auth", "title": "Unknown username vs. wrong password",
     "role": "Anonymous",
     "precondition": "stu.binh exists; nobody.here does not.",
     "request": "3 logins with a wrong password for each name; compare body and median time",
     "expected": "Same status and message; time ratio between 0.5 and 2.0; the typed unknown name is not logged.",
     "tests": ["test_t28_unknown_user_and_wrong_password_look_the_same"]},

    {"id": "T29", "group": "audit", "title": "Audit row changed directly by the DB superuser",
     "role": "DB superuser (attacker with full DB access)",
     "precondition": "Triggers switched off (session_replication_role = replica).",
     "request": "UPDATE lattice.audit_log SET result = 'FAILURE' WHERE id = 1; SELECT * FROM audit_verify()",
     "expected": "Chain verification reports row 1: content does not match its hash.",
     "tests": ["test_t29_chain_verification_detects_tampering",
               "test_trigger_blocks_audit_changes_even_for_superuser",
               "test_auditor_verifies_the_chain"]},

    {"id": "T30", "group": "audit", "title": "App account tries UPDATE / DELETE on the audit log",
     "role": "DB account urs_app",
     "precondition": "Connected with the web app's own DB account.",
     "request": "UPDATE audit_log ...; DELETE FROM audit_log; TRUNCATE audit_log",
     "expected": "The database refuses each one (permission denied).",
     "tests": ["test_t30_app_account_cannot_update_audit_log",
               "test_t30_app_account_cannot_delete_audit_log",
               "test_t30_app_account_cannot_truncate_audit_log"]},

    {"id": "T31", "group": "audit", "title": "Search the logs for secrets",
     "role": "Tester (reads audit table and server log)",
     "precondition": "Login, logout and account creation with a known password were done.",
     "request": "Search every audit row and the server log for passwords, session/CSRF tokens, DB passwords, secret key",
     "expected": "None of these values is found; secret-looking detail keys become [removed].",
     "tests": ["test_t31_no_passwords_tokens_or_db_credentials_in_logs",
               "test_secret_looking_detail_keys_are_removed"]},

    {"id": "T32", "group": "auth", "title": "Repeated failed logins",
     "role": "Anonymous (types stu.giang)",
     "precondition": "stu.giang is active with 0 failures.",
     "request": "5 wrong passwords, then the correct password",
     "expected": "Account locked for 15 minutes (ACCOUNT_LOCKED); the correct password is refused with the "
                 "same generic message.",
     "tests": ["test_t32_account_locks_after_repeated_failures"]},

    {"id": "T33", "group": "authz", "title": "Mass assignment on the contact form",
     "role": "Student (stu.an)",
     "precondition": "stu.an may change email, phone and address only.",
     "request": "POST /me/contact with contact fields plus student_number, full_name, status, user_id",
     "expected": "Only email, phone and address change; the extra fields are ignored.",
     "tests": ["test_t33_student_can_change_only_contact_fields"]},

    {"id": "T34", "group": "platform", "title": "Server error page",
     "role": "Any user",
     "precondition": "A route raises an error whose text holds SQL and a password.",
     "request": "GET /boom (test-only route)",
     "expected": "500 with a short generic page: no stack trace, SQL, setting or password.",
     "tests": ["test_crash_page_hides_internal_details", "test_unknown_page_returns_generic_404"]},

    {"id": "T35", "group": "platform", "title": "Secret scan of the git repository",
     "role": "Tester",
     "precondition": "Real secrets are in .env.",
     "request": "git check-ignore .env; search every committable file for each secret value",
     "expected": ".env is ignored; no secret value appears in any committable file.",
     "tests": ["test_t35_env_file_is_ignored_by_git", "test_t35_no_secret_in_committable_files"]},
]
