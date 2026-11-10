# Evidence

All screenshots were taken on **10 Nov 2026** from a freshly rebuilt demo database
(`docker compose down -v && docker compose up -d`), in the order below, so the audit row
numbers in the pictures follow one another. The dark strip at the bottom of each screenshot
is a caption we added to say which request the picture shows; the rest is the real page.

## Screenshots (`screenshots/`)

| File | What it shows | Requirement / test |
|---|---|---|
| `01_login.png` | Login page; demo usernames only, no passwords | 3.1 |
| `02_login_wrong_password_generic.png` | Wrong password → one generic message | 3.1 · T02 |
| `03_login_disabled_account_generic.png` | Disabled account `stu.old`, correct password → same generic message | 3.1 · T03 |
| `04_allowed_student_own_record.png` | **Allowed:** student sees own record and grades | 3.2 · T06 |
| `05_denied_student_idor_404.png` | **Denied:** student changes the ID in the URL → 404, logged (audit #5) | 3.2 · T07 |
| `06_xss_stored_script_shown_as_text.png` | A `<script>` saved in the address is shown as plain text to the registrar | 3.3 · T19 |
| `07_allowed_lecturer_grade_update.png` | **Allowed:** lecturer changes a grade in an assigned course (8.50 → 9.25), audit #12 | 3.2 · T10 |
| `08_denied_lecturer_unassigned_course.png` | **Denied:** lecturer opens a course they do not teach → 404 | 3.2 · T09, T11 |
| `09_denied_registrar_grade_change.png` | Registrar sees grades read-only; a forced `POST /grades/4` → 403, audit #15 | 3.2 · T13, T20 |
| `10_allowed_admin_assigns_role.png` | **Allowed:** administrator assigns a role, audit #17 | T16 |
| `11_users_and_roles.png` | Created users and their roles (multi-role, disabled account); no hashes shown | users & roles |
| `12_denied_admin_views_grades_403.png` | **Denied:** administrator without an academic role → 403 | 3.2 · T17 |
| `13_audit_log.png` | Audit console: time, actor, event, target, result, details, hash | 3.3 · T14 |
| `14_audit_denied_entries.png` | Only `DENIED` rows: every refused action above was logged | T20 |
| `15_audit_chain_verified.png` | **Verify chain**: the database recomputes the SHA-256 chain, all rows ok | T29 |
| `16_access_policy_matrix.png` | Access-control configuration (read-only for the auditor), from `policy.py` | Task 2 |
| `17_policy_dfd_threat.png` | Interactive DFD: threat TH07 (IDOR) with its control and tests | Task 1 |
| `18_db_password_hashes.png` | `users.password_hash`: only Argon2id hashes; plaintext insert refused by the DB | 3.1 · T05 |
| `19_db_least_privilege.png` | Rights of `urs_app`; UPDATE/DELETE/TRUNCATE on the audit log refused | 3.3 · T30 |
| `20_test_bench_overview.png` | Test Bench: 35/35 cases, 117/117 checks | Task 4 |
| `21_test_bench_case_detail.png` | One case with its 8 fields (T11) | Task 4 |
| `22_test_bench_8_field_table.png` | Table view of all cases with the 8 fields | Task 4 |

`18` and `19` are the two text files below, shown in a terminal-style page so they fit in the report.

## Files

| File | Content |
|---|---|
| `db_password_hashes.txt` | Real `psql` output: password column of `lattice.users`, plaintext check |
| `db_least_privilege.txt` | Real `psql` output: DB accounts, table and column rights of `urs_app`, refused statements, chain check |
| `test-bench.html` | Test Bench page (open in a browser); rebuilt by every full `pytest` run |
| `test-results.md` | 8-field test table for the report appendix |
| `test-results.json` | Machine-readable results: every check, HTTP requests, audit rows, observed values |
