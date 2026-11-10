# Lattice — University Records

*Every door is locked. Only the right key opens it.*

Lattice is a small University Records System built for the group assignment
**"Design, Implement, and Audit Secure Access Control"**
(course *Introduction to Information Security*, class N05, group 16).

It keeps users, student profiles, courses, enrollment, grades and a security audit log.
It has five roles (Student, Lecturer, Registrar, Security Auditor, System Administrator). Every
request is checked **on the server**, with **default-deny**, record-level scope checks
and a second layer of rules inside PostgreSQL.

| | |
|---|---|
| Members | Tạ Dưỡng (523H0131) · Nguyễn Thái Khánh Nam (523H0159) |
| Stack | Python 3.13 · Flask 3.1 · PostgreSQL 17 (Docker) · psycopg 3 (hand-written, parameterized SQL) · Argon2id · waitress |
| Frontend | Server-rendered Jinja templates, vanilla JS + anime.js (self-hosted), strict CSP, no build step |
| Tests | 35 test cases (T01–T35), 117 automated pytest checks against the real database |

---

## 1. Quick start

**You need:** Windows 10/11 (or macOS/Linux), **Python 3.13**, **Docker Desktop** (running), Git.
The commands are for **Git Bash**. PowerShell versions are given where they differ.

```bash
# 1. Secrets: copy the template, then replace every "change-me" value in .env
cp .env.example .env
#    Make a random secret key and paste it as LATTICE_SECRET_KEY:
python -c "import secrets; print(secrets.token_hex(32))"

# 2. Database: creates the DB accounts, schema, demo data and the test database
docker compose up -d
docker compose ps            # wait until lattice-db is "healthy" (about 10 s)

# 3. Python environment
py -3.13 -m venv .venv
./.venv/Scripts/python -m pip install -r source/requirements.txt
#    PowerShell:  .\.venv\Scripts\python -m pip install -r source\requirements.txt
#    macOS/Linux: python3.13 -m venv .venv && .venv/bin/python -m pip install -r source/requirements.txt

# 4. Run the app, then open http://127.0.0.1:5000
./.venv/Scripts/python source/run.py

# 5. Run all tests (this also rebuilds the test report in evidence/)
./.venv/Scripts/python -m pytest
```

To start again from a clean database (this deletes all demo changes and audit rows):

```bash
docker compose down -v && docker compose up -d
```

## 2. Demo accounts

Every demo account uses the password **`Lattice#2026`**. This is demo data only, and it is stored as Argon2id hashes.

| Username | Roles | What to try |
|---|---|---|
| `stu.an` | Student | Own record and grades; change contact info; open another student's URL → 404 |
| `stu.binh`, `stu.chi`, `stu.dung`, `stu.ha`, `stu.giang` | Student | Other students (for IDOR and lockout tests) |
| `stu.old` | Student, **disabled** | Login is refused with the generic message |
| `lec.tuan` | Lecturer (IS101, DB201) | Gradebook: edit grades inline in IS101 |
| `lec.mai` | Lecturer (SE301) | Cannot see or grade IS101 |
| `dr.lan` | Lecturer (WEB202) **+ Registrar** | Multi-role; cannot change enrollment in a course they teach (SoD) |
| `ta.khoa` | Student **+ Lecturer** (IS101) | Gets the rights of both roles together, but can never grade their own enrollment |
| `registrar.hoa` | Registrar | Student records, enrollment, lecturer assignment; grades are read-only |
| `auditor.minh` | Security Auditor | Audit console, **Verify chain**, access policy, interactive DFD |
| `admin.linh` | System Administrator | Users and roles; **no** access to grades or student records |

When `LATTICE_DEMO_MODE=1` (the default in `.env.example`), the login page lists these usernames,
never the passwords. Set it to `0` for anything real.

## 3. Tests and the test report

```bash
./.venv/Scripts/python -m pytest
```

- The tests run against a **separate database, `lattice_test`**, so the demo database stays clean.
- Seed data is put back after every test. The audit log is never reset, because it is append-only by design.
- A full run (no `-k` or file filters) writes the report from the **real results**:

| File | Content |
|---|---|
| `evidence/test-bench.html` | **Test Bench**: open it in a browser and it replays the run cell by cell. Click a cell to see its 8 fields, or switch to *Table · 8 fields* |
| `evidence/test-results.md` | The same 8-field table (ID, precondition, role, request, expected, actual, pass/fail, evidence) for the report appendix |
| `evidence/test-results.json` | Every check: outcome, time, HTTP requests sent, audit rows created, observed values |

`tests/catalogue.py` holds the fixed fields of each case. `tests/bench_recorder.py` records the
*actual result* and *evidence* during the run. To rebuild the HTML and Markdown from the stored
JSON without running the tests again: `./.venv/Scripts/python tests/bench_recorder.py`.

| Group | Cases |
|---|---|
| Mandatory (brief) | T01–T20: 5 authentication, 12 authorization, 2 injection, 1 audit |
| Our own | T21 session fixation · T22 CSRF · T23 default-deny route scan · T24 grading a student who is not enrolled · T25 invalid grades · T26 admin changes own roles · T27 SoD · T28 username enumeration (timing) · T29 audit tampering · T30 append-only DB rights · T31 no secrets in logs · T32 lockout · T33 mass assignment · T34 safe error page · T35 secret scan |

## 4. Where each requirement is

| Requirement (brief) | Code | Proof |
|---|---|---|
| **3.1** Login, modern hash, generic errors | `source/lattice/auth.py` (Argon2id t=3 m=64 MiB p=4, dummy hash, lockout) | T01–T03, T28, T32 |
| **3.1** Logout ends the session; disabled accounts are blocked | `auth.py` (`end_session`, `load_current_user`), `views/admin_views.py` | T03, T04, T21 |
| **3.2** Server-side checks, default-deny | `source/lattice/authz.py` (`@require`, start-up route check), `policy.py` | T08, T13, T15, T23 |
| **3.2** A student sees only their own data; a lecturer only assigned courses | Scopes in `policy.py`, applied in SQL in `views/*.py` | T06, T07, T09–T11, T24, T33 |
| **3.2** Registrar reads but cannot change grades; auditor is read-only; admin has no academic access | `policy.py` (`GRANTS`, `EXPLICIT_DENIALS`) | T12–T17 |
| **3.2** Denial → right status code, no data change | `authz.deny()` (rollback → audit → 403/404), `db.py` (commit only when status < 400) | every denial test checks the DB |
| **3.3** Parameterized queries, input validation, output encoding | `db.py`, `validation.py`, Jinja autoescape + CSP in `security_headers.py` | T18, T19, T25 |
| **3.3** Append-only audit log | `database/schema.sql` (grants, triggers, hash chain, `audit_verify()`), `audit.py` | T20, T29–T31 |
| **3.3** Least-privilege DB account | `database/init/00_roles.sh`, grants in `schema.sql`; the app connects only as `urs_app` | `tests/test_database.py` |
| **3.3** No secrets in git; safe error pages | `.env` is git-ignored, `config.py` fail-fast, `errors.py` | T34, T35 |
| **Task 1** Threat model + DFD | `docs/threat_model.md`, `docs/dfd.svg` / `.png` (also interactive on the Policy page) | — |
| **Task 2** Access-control matrix + explanation | `docs/access_matrix.md` (generated from `policy.py` by `tools/gen_matrix.py`), `docs/access_control.md` | `tests/test_policy.py` |
| **Task 3** Controls, 8 audit event types × 6 fields | `architecture.md` → *Audit events* | T20 + `test_every_required_event_type_is_written` |
| **Task 4** ≥ 20 tests with 8 fields | `tests/`, `tests/catalogue.py` | `evidence/test-bench.html` |
| **Task 5** Limitations and improvements | `docs/security_analysis.md` | — |

## 5. Security controls at a glance

| Layer | Control |
|---|---|
| Browser | Strict CSP (`script-src 'self'`, no inline script or style), `X-Frame-Options: DENY`, `nosniff`, `Cache-Control: no-store`; cookies `HttpOnly`, `SameSite=Strict` (+ `Secure` with `LATTICE_COOKIE_SECURE=1`) |
| Session | 256-bit random token, only its SHA-256 is stored; new token at every login; idle 30 min, absolute 8 h; logout deletes the row; background refresh does not extend the session |
| Requests | CSRF token on every POST; one DB transaction per request, committed only when the response is < 400 |
| Authorization | `@public` / `@authenticated` / `@require(permission)` on every route (the app will not start otherwise); scopes `own`, `assigned_course`, `enrolled_in_assigned`, `enrolled_courses`, `any`, applied **inside SQL**; IDOR answers 404; static SoD (Admin ⊥ Auditor) and dynamic SoD (no self-grading, no enrollment changes in a course you teach, no changes to your own roles) |
| Database | App account `urs_app` with column-level grants, no DELETE on academic tables, no DDL; CHECKs and triggers re-check grades, roles and passwords; audit log append-only for every account, hash-chained, verifiable |
| Audit | 24 event types; each row has time (DB clock), actor, event, target, result and details (+ IP, method, path, request ID); secret-looking fields are removed |

Known limits and what we would add next (MFA, TLS, backups, …) are in
[`docs/security_analysis.md`](docs/security_analysis.md).

## 6. Folder layout

```
README.md                 this file
architecture.md           current code map (files, request flow, DB schema, HTTP interface)
docker-compose.yml        PostgreSQL 17 on 127.0.0.1:5433 (localhost only)
.env.example              template for secrets (.env itself is git-ignored)
source/                   the web app (Flask package "lattice", run.py, requirements.txt)
database/schema.sql       tables, constraints, triggers, grants
database/seed-data.sql    demo data
database/init/            DB account creation, test database
tests/                    pytest suite, test catalogue, report recorder
evidence/                 screenshots and generated test results
docs/                     threat model, DFD, access matrix, access-control notes, security analysis
tools/                    matrix generator, Test Bench template, dev screenshot helpers
contribution/             individual contribution statements
demo-video-link.txt       link to the demo video
```

See [architecture.md](architecture.md) for every file and what it does.

## 7. Troubleshooting

| Problem | Fix |
|---|---|
| `ConfigError: ... is missing` when starting | `.env` is missing or a value is empty; copy `.env.example` and fill it in |
| `connection refused` on port 5433 | Docker Desktop is not running, or the container is still starting: `docker compose ps` |
| Port 5433 is already in use | Change `DB_PORT` in `.env`, then `docker compose down -v && docker compose up -d` |
| You changed a DB password in `.env` and the app can no longer connect | The accounts are created only on the first start: `docker compose down -v && docker compose up -d` |
| `/bin/sh^M: bad interpreter` in the DB logs | The `.sh` files lost their LF line endings. `.gitattributes` keeps them LF, so check them out again: `git checkout -- database/` |
| An account is locked after testing | Wait 15 minutes or rebuild the database |

### Without Docker (plan B)

Install PostgreSQL 17, keep `DB_HOST=127.0.0.1` and set `DB_PORT` (usually 5432) in `.env`. Then run
these commands as the `postgres` superuser, replacing the two passwords with the values from your `.env`:

```bash
psql -U postgres -c "CREATE DATABASE lattice"
psql -U postgres -d lattice -v owner_pw='OWNER_PASSWORD' -v app_pw='APP_PASSWORD' <<'SQL'
CREATE ROLE urs_owner LOGIN PASSWORD :'owner_pw' NOSUPERUSER NOCREATEDB NOCREATEROLE;
CREATE ROLE urs_app   LOGIN PASSWORD :'app_pw'   NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;
REVOKE ALL ON DATABASE lattice FROM PUBLIC;
GRANT CONNECT ON DATABASE lattice TO urs_owner, urs_app;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
SQL
psql -U postgres -d lattice -v ON_ERROR_STOP=1 -f database/schema.sql
psql -U postgres -d lattice -v ON_ERROR_STOP=1 -f database/seed-data.sql
```

For the tests, run the same steps for a database named `lattice_test`, without creating the roles a
second time (see `database/init/30_test_db.sh`).
