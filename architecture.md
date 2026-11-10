# Lattice — Architecture

Lattice is a small University Records System built to show secure access control:
authentication, role-based and record-level authorization, safe database access,
and an append-only audit log.

## Repository layout

The repo root uses the same layout as the required submission folder.

| Path | Role |
|---|---|
| `README.md` | How to install, run and test the app |
| `architecture.md` | This file: the current code map |
| `docker-compose.yml` | Local PostgreSQL 17 container `lattice-db`, bound to `127.0.0.1:5433` only |
| `.env.example` | Template for local secrets; the real `.env` is git-ignored |
| `.gitattributes` | Keeps `*.sh` / `*.sql` with LF endings so they run inside the Linux container |
| `pytest.ini` | Test settings (`source/` on the import path, tests in `tests/`) |
| `source/requirements.txt` | Pinned Python dependencies |
| `source/run.py` | Serves the app with **waitress** on `http://127.0.0.1:5000` (`Server: Lattice`, no version) |
| `source/lattice/__init__.py` | `create_app()` factory: wires DB, headers, current user, CSRF, error pages, blueprints; then runs the route check |
| `source/lattice/config.py` | Reads `.env`; refuses to start when a required secret is missing |
| `source/lattice/db.py` | Connection pool; one transaction per request (commit if status < 400, else rollback); `run_query`, `run_one`, `commit_now`, `rollback_now` |
| `source/lattice/security_headers.py` | Per-request ID and security headers (strict CSP, no framing, `no-store`) |
| `source/lattice/errors.py` | Generic error pages (HTML or JSON via `wants_json()`); `ValidationError` → 400 with field + message; details go only to the server log |
| `source/lattice/validation.py` | Server-side input checks (`clean_*`, `parse_score` allowlist `^\d{1,2}(\.\d{1,2})?$`, `parse_int`, `like_pattern` for safe ILIKE) |
| `source/lattice/security_model.py` | `THREATS`: TH01–TH13 (aspect, STRIDE, risk, control, tests, DFD keys) for the Policy page |
| `source/lattice/policy.py` | **Single source of truth for access control**: `Role`, `Scope`, `PERMISSIONS`, `GRANTS`, `CONDITIONS`, `EXPLICIT_DENIALS`, `SOD_CONFLICTS`, helpers `grants_for()` and `sod_violation()` |
| `source/lattice/auth.py` | Argon2id hashing, `attempt_login()` (generic error, dummy hash, lockout), sessions (`start_session`, `end_session`, `load_current_user`), `CurrentUser` |
| `source/lattice/authz.py` | `@public`, `@authenticated`, `@require(permission, denied_event)`; `scopes_for()`, `has_any_scope()`, `teaches_course()`; `deny()`; `check_all_routes_protected()`; `route_access_table()`; safe `next` check |
| `source/lattice/csrf.py` | CSRF check for POST/PUT/PATCH/DELETE; `csrf_token()` template helper; pre-login double-submit cookie |
| `source/lattice/audit.py` | `write_audit()` (returns the row id) and the event-type constants; removes secret-looking detail keys |
| `source/lattice/views/common.py` | `payload()` (JSON or form), `respond()` (HTML or JSON), `current_student()` |
| `source/lattice/views/auth_views.py` | Blueprint `auth`: login, logout |
| `source/lattice/views/home_views.py` | Blueprint `home`: role-aware home, health check |
| `source/lattice/views/student_views.py` | Blueprint `students`: own record, contact update, profile lookup, grades, search, create/update student |
| `source/lattice/views/course_views.py` | Blueprint `courses`: course list/detail + roster, lecturer assignment, enrollment create/drop (with dynamic SoD) |
| `source/lattice/views/grade_views.py` | Blueprint `grades`: create/update a grade (3 layers: permission, scope, DB trigger) |
| `source/lattice/views/audit_views.py` | Blueprint `audit`: audit log with filters, chain verification, access policy |
| `source/lattice/views/admin_views.py` | Blueprint `admin`: users, create, disable/enable, assign/remove role |
| `source/lattice/ui.py` | Template helpers: `icon()` (inline Lucide SVG from `static/icons`), `can()`, `nav_items()`, `initials()`, `now_label()` (server time, ICT), filter `two_dp` (round half up). Display only; never a security decision |
| `source/lattice/templates/base.html` | Document head (theme.js, CSS, anime.js, lattice.js, CSRF meta tag when logged in); `body[data-page]` picks the page script |
| `source/lattice/templates/layout.html` | App shell: top bar (logo, nav from permissions, role chips, theme, sign out), framed main, footer with request ID, toast stack |
| `source/lattice/templates/_macros.html` | `logo()`, `access_chip()`, `page_head()`, `score()`, `status_pill()`, `theme_toggle()` |
| `source/lattice/templates/login.html` | Login: animated "lattice of locked doors" stage + sign-in card, demo usernames when `DEMO_MODE` |
| `source/lattice/templates/course.html` | Course page / **gradebook**: access strip, stats, roster with inline grade editing |
| `source/lattice/templates/errors/error.html` | Error page with request ID and audit ID |
| `source/lattice/templates/home.html` | Home: greeting, one section per role (student, lecturer, registrar, auditor, admin), "You can" / "Locked for you" lists |
| `source/lattice/templates/me.html` | Student's own record: stats, courses + grades (read-only), profile, contact form |
| `source/lattice/templates/student.html` | One student (fields depend on scope), visible grades, registrar edit form |
| `source/lattice/templates/student_grades.html` | Grades of one student, read-only |
| `source/lattice/templates/students.html` | Search + list; registrar "add a student" form |
| `source/lattice/templates/courses.html` | Course cards |
| `source/lattice/templates/audit.html` | Audit console: stats, hash-chain verification strip, filters, live log |
| `source/lattice/templates/policy.html` | What-if role matrix, interactive DFD + threat list, route table, role assignments; data in a `application/json` script block |
| `source/lattice/templates/users.html` | Accounts with role chips (add / remove), disable / enable, create account |
| `source/lattice/templates/partials/dfd.html` | Inline, themed data-flow diagram; every part has `data-k` |
| `source/lattice/static/css/lattice.css` | Design system: tokens (light default, dark), paper grain + dot-grid background, frame rulers, registration marks, gutter labels, isometric illustration, components, login, gradebook, responsive, reduced motion |
| `source/lattice/static/js/theme.js` | Applies the saved theme before first paint |
| `source/lattice/static/js/lattice.js` | Theme toggle, toasts, `postJson()` with `X-CSRF-Token`, `data-ajax` forms (JSON post, field errors, two-step `data-confirm`, `data-reload` with the success toast carried over the reload in `sessionStorage`), count-up stats, pointer-reactive dot field (canvas), isometric role scenes (`data-iso`), text scramble; login: lattice of doors with glowing keys, sparks, locks that follow the pointer, cycling headline word, fetch sign-in with unlock cascade or red wave; gradebook inline edit; audit: chain verification animation + live polling (`?after=<id>`); policy: what-if matrix and threat highlighting on the DFD |
| `source/lattice/static/img/grain.svg`, `grain-dark.svg` | Paper grain textures (light / dark theme) |
| `source/lattice/static/vendor/` | anime.js v4.4.1 (MIT), fonts: Be Vietnam Pro 400–700 latin/latin-ext/vietnamese (OFL), Geist Mono 400/500; licences |
| `source/lattice/static/icons/` | 43 Lucide icons v1.71.0 (ISC) |
| `source/lattice/static/favicon.svg` | 3×3 logo |
| `tools/dev/cdp_shot.mjs` | Dev helper: headless Edge screenshots from a JSON spec, optional `dpr` to emulate display scaling (not part of the app) |
| `tools/dev/cdp_audit.mjs` | Dev helper: visits every page as each role in light, dark and 390px mobile; reports JS errors, CSP violations, failed resources, horizontal overflow |
| `database/init/00_roles.sh` | Creates DB accounts `urs_owner` and `urs_app` from env passwords |
| `database/schema.sql` | Schema, constraints, triggers, functions, grants (see below) |
| `database/seed-data.sql` | Demo data |
| `database/init/30_test_db.sh` | Creates `lattice_test` with the same schema and seed, used only by pytest |
| `tools/gen_matrix.py` | Builds `docs/access_matrix.md` from `policy.py` |
| `tools/bench/test_bench_template.html` | Self-contained Test Bench page (inline CSS/JS, fonts from `source/.../vendor`); the recorder puts the results JSON in its `application/json` block. It only replays stored results and never runs tests |
| `tests/conftest.py` | Points tests at `lattice_test`; snapshots seed data once and restores it after every test (audit log is never restored); fixtures `app`, `client`, `as_user(username)` (logged-in JSON client), `app_db` (as urs_app), `super_db` (as superuser), autouse `bench_trail`; helpers `login()`, `page_csrf()`, `last_audit()`, `db_value()`, `enrollment_id_of()`, `score_of()`, `observe()`, `observe_error()`; imports the report hooks from `bench_recorder` |
| `tests/catalogue.py` | The 35 report test cases T01–T35: group, title, role, precondition, request, expected result, and the pytest functions that prove each one |
| `tests/bench_recorder.py` | Records each test's trail (HTTP requests via Flask's `request_finished` signal, new audit rows, `observe()` notes; setup inside `quiet()` is left out); after a full run writes `evidence/test-results.json`, `test-results.md` and `test-bench.html`; `python tests/bench_recorder.py` rebuilds the last two from the JSON |
| `tests/test_smoke.py` | App starts, health, security headers, safe 404, T34 (500 page hides details), missing secret |
| `tests/test_policy.py` | Policy file matches the brief |
| `tests/test_database.py` | DB-level controls: T05, T29, T30, least privilege, T26/T27/T11 in the DB, grade-writer trigger |
| `tests/test_auth.py` | T01–T04, T21, T22, T28, T32, HEAD on /login, open redirect, cookie flags |
| `tests/test_routes.py` | T23: every route has an access rule; app refuses to start otherwise |
| `tests/test_authorization.py` | T06–T17, T24, T26, T27, T33, multi-role users |
| `tests/test_injection.py` | T18 (login, search, URL), T19 stored XSS, T25 invalid grades, contact validation |
| `tests/test_audit.py` | T20, all required event types, T31 no secrets in logs, chain verify, auditor-only, filter validation |
| `tests/test_secrets.py` | T35: `.env` ignored; no secret value in any committable file |
| `tests/test_pages.py` | Every designed page renders (or stays closed) for each role; policy JSON block cannot break out of its script tag |
| `evidence/README.md` | Index of the evidence files and what each screenshot proves |
| `evidence/screenshots/` | 22 screenshots from a freshly rebuilt demo DB (login, allowed and denied actions, audit, policy, DB, Test Bench) |
| `evidence/db_password_hashes.txt`, `db_least_privilege.txt` | Real `psql` output: stored hashes, DB account rights, refused statements |
| `evidence/test-bench.html`, `test-results.md`, `test-results.json` | Generated by every full `pytest` run (see `tests/bench_recorder.py`) |
| `contribution/` | Individual contribution statements |
| `docs/threat_model.md` | Task 1: assets, actors, trust boundaries, threats TH01–TH13, planned tests T21–T35 |
| `docs/dfd.svg`, `docs/dfd.png` | Task 1: level-1 data-flow diagram with trust boundaries TB1–TB3 |
| `docs/access_matrix.md` | Task 2: generated matrix, explicit prohibitions, SoD conflicts |
| `docs/access_control.md` | Task 2: explanation (default-deny, least privilege, SoD, conflicts, multi-role, scope checks) |
| `docs/security_analysis.md` | Task 5: 9 remaining limitations and 5 implemented improvements, each with description, likelihood, impact, risk, recommendation, implemented? |
| `demo-video-link.txt` | Link to the demo video |

## Request life cycle

```
Browser ──HTTP──▶ Flask app ──psycopg, as urs_app──▶ PostgreSQL (lattice / lattice_test)

before_request (in this order)
  1. set_request_id         new 12-hex-char ID
  2. load_current_user      session cookie → SHA-256 → sessions row (not expired, not idle,
                            user not disabled) → roles from user_roles → g.user
  3. check_csrf             POST/PUT/PATCH/DELETE need the token; else audit CSRF_REJECTED, 400
view
  @public / @authenticated / @require(permission)
     no user  → /login (HTML GET) or 401
     no grant → deny(): rollback, audit ACCESS_DENIED, commit, 403
  record scope applied inside SQL with g.user.id
after_request
  finish_transaction        commit if status < 400, otherwise rollback
  security headers, X-Request-ID, pre-login cookie, stale session cookie removal
```

## State

| Where | What |
|---|---|
| PostgreSQL volume `lattice-data` | Databases `lattice` (demo) and `lattice_test` (pytest) |
| `app.extensions["lattice_pool"]` | psycopg `ConnectionPool` (1–5 connections, opened on first use) |
| `flask.g.db_conn` | The connection and open transaction for the current request |
| `flask.g.request_id` | 12-hex-char ID shown on error pages, in `X-Request-ID` and in audit rows |
| `flask.g.user` | `CurrentUser` (id, username, display_name, roles, csrf_token, grants) or `None` |
| Cookie `lattice_session` | Raw session token (HttpOnly, SameSite=Strict, Secure when `LATTICE_COOKIE_SECURE=1`) |
| Cookie `lattice_prelogin` | CSRF token for the login form only |

## Authentication rules

| Rule | Value |
|---|---|
| Hash | Argon2id, t=3, m=64 MiB, p=4; rehash on login when parameters change |
| Login error | Always `Wrong username or password.` (unknown user, wrong password, disabled, locked) |
| Unknown username | Checked against `DUMMY_HASH` (same timing); the typed name is not logged |
| Lockout | 5 wrong passwords → locked 15 minutes |
| Session | 256-bit token; DB keeps SHA-256 only; idle 30 min, absolute 8 h; new token at each login, old one deleted; logout deletes the row |
| Background polling | Requests with header `X-Lattice-Poll: 1` (audit live view) do not refresh `last_seen_at`, so an open tab cannot keep an idle session alive; the page stops polling on 401/403 |

## Audit events

`LOGIN_SUCCESS`, `LOGIN_FAILURE`, `ACCOUNT_LOCKED`, `LOGOUT`, `CSRF_REJECTED`, `ACCESS_DENIED`,
`RECORD_ACCESS_DENIED`, `USER_CREATED`, `USER_DISABLED`, `USER_ENABLED`, `ROLE_ASSIGNED`, `ROLE_REMOVED`,
`ROLE_CHANGE_DENIED`, `GRADE_CREATED`, `GRADE_UPDATED`, `GRADE_UPDATE_DENIED`, `PROFILE_UPDATED`,
`STUDENT_CREATED`, `STUDENT_UPDATED`, `ENROLLMENT_CREATED`, `ENROLLMENT_DROPPED`, `LECTURER_ASSIGNED`,
`LECTURER_REMOVED`, `AUDIT_CHAIN_VERIFIED`, plus `SYSTEM_INIT` from the seed.
Every row: time (DB clock), actor id + username, event type, target, result
(`SUCCESS` / `DENIED` / `FAILURE`), details (JSON; adds ip, method, path; secret-looking keys become `[removed]`), request ID.

## Database accounts

| Account | Rights | Used by |
|---|---|---|
| `postgres` | Superuser inside the container only | Container init scripts |
| `urs_owner` | Owns schema `lattice` and its objects; no superuser, no create-db/role | `schema.sql`, `seed-data.sql` |
| `urs_app` | `CONNECT`, `USAGE` on schema `lattice`, and only the table rights listed below; no DDL, no `TRUNCATE` | The web app |

`PUBLIC` has no rights on either database, on schema `public`, or on new functions in `lattice`.

## Database schema (`lattice`)

| Table | Holds | `urs_app` rights |
|---|---|---|
| `users` | Accounts; `password_hash` must start with `$argon2id$`; lockout fields | SELECT, INSERT, UPDATE(display_name, password_hash, is_disabled, failed_logins, locked_until, updated_at) |
| `roles` | The five role codes | SELECT |
| `user_roles` | User ↔ role; `CHECK no_self_grant` | SELECT, INSERT, DELETE |
| `sessions` | SHA-256 of session token, CSRF token, expiry | SELECT, INSERT, DELETE, UPDATE(last_seen_at, expires_at) |
| `students` | Student records, linked to a login by `user_id` | SELECT, INSERT, UPDATE(all fields except id, student_number) |
| `courses` | Course catalogue | SELECT |
| `course_assignments` | Lecturer ↔ course | SELECT, INSERT, DELETE |
| `enrollments` | Student ↔ course, status `enrolled` / `dropped` | SELECT, INSERT, UPDATE(status, updated_at) |
| `grades` | One score (0–10) per enrollment | SELECT, INSERT, UPDATE(score, updated_by, updated_at) |
| `audit_log` | Append-only, hash-chained security log | SELECT, INSERT |

| Trigger / function | Rule |
|---|---|
| `audit_log_chain_trg` → `audit_log_chain()` | Before insert: takes an advisory lock, sets `id`, `occurred_at` (server clock), `prev_hash`, `row_hash` |
| `audit_log_no_update_delete`, `audit_log_no_truncate` | Refuse every UPDATE / DELETE / TRUNCATE, for every account |
| `audit_row_digest()` | SHA-256 of a fixed text form of one audit row |
| `audit_verify()` | Recomputes the chain; returns `(id, ok, reason)` per row |
| `user_roles_sod` | Refuses Administrator + Auditor on one user |
| `grades_writer_check` | Grade writer must be assigned to the course, enrollment must be active, no self-grading |

Seed data (`seed-data.sql`): 14 users (password `Lattice#2026`, demo only), including multi-role `dr.lan` (Lecturer + Registrar) and `ta.khoa` (Student + Lecturer), and disabled `stu.old`; 4 courses, 5 lecturer assignments, 16 enrollments, 7 grades, 1 `SYSTEM_INIT` audit row.

## HTTP interface

Every view answers HTML to browsers and JSON to `fetch()` / tests (`Accept: application/json`, JSON body or `?format=json`).
POST views take a form or a JSON body; the CSRF token comes in `csrf_token` or `X-CSRF-Token`.

| Route | Method | Access | Result / denial |
|---|---|---|---|
| `/login` | GET, POST | public | Form (GET/HEAD); POST always starts a fresh session (old token deleted) |
| `/logout` | POST | authenticated | Deletes session row + cookie; `LOGOUT` |
| `/` | GET | authenticated | Home: one section per held role (each read only with that role's permission), allowed and explicitly denied operations |
| `/healthz` | GET | public | `{"status","database"}` only |
| `/me` | GET | `profile.read` (own) | Own profile, courses, grades |
| `/me/contact` | POST | `profile.update_contact` | Only email/phone/address; `PROFILE_UPDATED` |
| `/students` | GET | `profile.read` | Search `q`; scope: any / students in assigned courses / self |
| `/students` | POST | `student.create` | `STUDENT_CREATED` |
| `/students/<number>` | GET | `profile.read` | Lecturers get 3 fields; out of scope → 404 + `RECORD_ACCESS_DENIED` |
| `/students/<number>` | POST | `student.update` | `STUDENT_UPDATED` |
| `/students/<number>/grades` | GET | `grade.read` | own / assigned courses / any; else 404 + `RECORD_ACCESS_DENIED` |
| `/courses` | GET | `course.read` | any / assigned / enrolled |
| `/courses/<code>` | GET | `course.read` | Course, lecturers; roster if `enrollment.read` covers it; scores if `grade.read` covers it |
| `/courses/<code>/lecturers` | POST | `course.assign_lecturer` | `LECTURER_ASSIGNED` |
| `/courses/<code>/lecturers/<username>/remove` | POST | `course.assign_lecturer` | `LECTURER_REMOVED` |
| `/enrollments` | POST | `enrollment.manage` | `ENROLLMENT_CREATED`; teaching that course → 403 (`sod_teaches_course`) |
| `/enrollments/<id>/drop` | POST | `enrollment.manage` | `ENROLLMENT_DROPPED` (status change, no delete) |
| `/grades/<enrollment_id>` | POST | `grade.write` (denied → `GRADE_UPDATE_DENIED`) | `GRADE_CREATED` / `GRADE_UPDATED` with old/new; not assigned → 404, not enrolled → 409, self → 403 |
| `/audit` | GET | `audit.read` | Filters `event`, `result`, `actor`, `after`, `limit` (validated); with `after` returns only newer rows (live polling), otherwise also stats and event types |
| `/audit/verify` | POST | `audit.verify` | Runs `audit_verify()`; `AUDIT_CHAIN_VERIFIED`; JSON with per-row result, or a redirect to `/audit` for a plain form post |
| `/policy` | GET | `policy.read` | Matrix, explicit denials, SoD, route table, role assignments, threats |
| `/users` | GET | `user.read` | Accounts + roles (never hashes) |
| `/users` | POST | `user.create` | `USER_CREATED` |
| `/users/<username>/disable`, `/enable` | POST | `user.disable` | `USER_DISABLED` (sessions deleted) / `USER_ENABLED`; own account → 403 |
| `/users/<username>/roles` | POST | `role.assign` (denied → `ROLE_CHANGE_DENIED`) | `ROLE_ASSIGNED`; own → 403; SoD → 409 |
| `/users/<username>/roles/<role>/remove` | POST | `role.revoke` (denied → `ROLE_CHANGE_DENIED`) | `ROLE_REMOVED`; own → 403 |

Every error (400/401/403/404/405/409/413/500) renders `errors/error.html` (or JSON) with a short message and the request ID.

## Access-control model

- Default-deny for routes: a route without `@public`, `@authenticated` or `@require` stops the app at start-up.
- Default-deny for grants: a (role, permission) pair missing from `GRANTS` is denied.
- Each grant has a `Scope`: `own`, `assigned_course`, `enrolled_in_assigned`, `enrolled_courses`, `any`.
- Several roles → union of grants (`grants_for`), after the static SoD check (`sod_violation`; Admin + Auditor is forbidden).
- Record scope is enforced inside SQL with the user ID from the server session.

## Conventions

- Python follows PEP 8: `snake_case` functions and variables, `PascalCase` classes, `UPPER_SNAKE_CASE` constants, `snake_case` file names (same choice as the group's PKI repo).
- JavaScript and CSS use Allman braces; JS functions use `camelCase`.
- SQL is written by hand and always called with a separate params tuple; no string formatting in SQL text.
- Code comments are in simple English; adjacent trailing comments are aligned in one column.
- No inline `<script>` or `style=""` in templates (the CSP blocks them); all assets live in `static/`.
- Frontend: no React or build step; vanilla JS + anime.js, self-hosted. Text from the server is inserted with `textContent` only. Every animation has a `prefers-reduced-motion` fallback.
- Error JSON: `{error, message, request_id, field?, audit_id?}`; `authz.deny(..., message=)` can give a specific message.
- Tests: report fields that never change live in `tests/catalogue.py`; values seen during the run are recorded, never typed by hand. Tests call `observe()` for measured values and `quiet()` (inside `page_csrf` / `UserClient`) for setup steps.
- `LATTICE_DEMO_MODE=1` lists demo usernames (never passwords) on the login page; times are shown in `Asia/Ho_Chi_Minh`.
