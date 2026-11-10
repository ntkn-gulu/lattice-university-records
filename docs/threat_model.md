# Lattice — Threat Model (Task 1)

Method: list the assets, the people who use the system and the trust boundaries,
then walk through each data flow with **STRIDE**
(Spoofing, Tampering, Repudiation, Information disclosure, Denial of service, Elevation of privilege).
Every threat gets a control and at least one test that proves the control works.

## 1. Assets

| ID | Asset | Why it matters | CIA focus |
|---|---|---|---|
| A1 | User credentials (password hashes) | Lets someone act as another user | Confidentiality |
| A2 | Session tokens | A stolen token = a logged-in user, no password needed | Confidentiality |
| A3 | Grades | Core academic record; changes affect graduation and scholarships | Integrity |
| A4 | Student profiles (name, date of birth, contact) | Personal data | Confidentiality |
| A5 | Courses, lecturer assignments, enrollment | Decide *who* may see or grade *whom* | Integrity |
| A6 | Roles and role assignments | Decide what every user may do | Integrity |
| A7 | Security audit log | Only proof of who did what | Integrity, availability |
| A8 | Access-control policy (configuration) | A wrong rule opens every door at once | Integrity |
| A9 | Secrets (DB passwords, app secret key) | Give direct access to the database | Confidentiality |

## 2. Actors and trust levels

| Actor | Trust | Normal access |
|---|---|---|
| Anonymous visitor | None | Login page only |
| Student | Low | Own profile, own enrollment, own grades; edit own contact info |
| Lecturer | Medium | Roster and grades of **assigned** courses only |
| Registrar | Medium | Student records and enrollment; **read-only** grades |
| Security Auditor | Medium | Audit log and policy, **read-only** |
| System Administrator | High, but **no academic access** | User accounts and role assignment |
| Database / host operator | Highest (outside the app) | Container superuser, `.env` file |

A user may hold several roles; the trust of the user is the union of the roles,
limited by separation-of-duties rules (see Task 2).

## 3. Trust boundaries

| ID | Boundary | What crosses it | Main rule |
|---|---|---|---|
| TB1 | Browser ↔ Web app | Login form, session cookie, every request | Never trust the browser: validate input, check permission on the server for every request |
| TB2 | Web app ↔ Database | SQL queries as account `urs_app` | Parameterized SQL only; `urs_app` has only the table rights it needs; no DDL; audit log is insert-only |
| TB3 | Operator / host ↔ System | `.env` secrets, superuser, source repository | Secrets stay out of git; superuser is used only to initialise the database |

The data-flow diagram is in `docs/dfd.svg`.

## 4. Rating scale

- **Likelihood (L)** and **Impact (I)**: 1 = Low, 2 = Medium, 3 = High.
- **Risk = L × I** → 1–2 Low, 3–4 Medium, 6–9 High.
- L and I are rated **before** the control (inherent risk). Residual risk after the control is discussed in Task 5.

## 5. Threats

| ID | Required aspect | STRIDE | Threat (what can go wrong) | Asset | L | I | Risk | Control in Lattice | Tests |
|---|---|---|---|---|---|---|---|---|---|
| TH01 | Account compromise | S | Attacker guesses passwords or reuses leaked ones (brute force, credential stuffing); login messages or response time show which usernames exist | A1, all | 3 | 3 | **9 High** | Argon2id hashes; one generic message for every failure; dummy hash check for unknown users (same timing); temporary lockout after repeated failures; disabled accounts rejected | T01, T02, T03, T28, T32 |
| TH02 | Account compromise | S | Session hijacking: token stolen, fixed before login, or reused after logout | A2 | 2 | 3 | **6 High** | 256-bit random token; cookie `HttpOnly`, `SameSite=Strict`, `Secure` on HTTPS; DB stores only SHA-256 of the token; new token at login; idle + absolute timeout; logout deletes the session row | T04, T21 |
| TH03 | Credential leakage | I | Database dump, backup or log file exposes passwords or tokens | A1, A2, A9 | 2 | 3 | **6 High** | No plaintext passwords (Argon2id); token hashes only; log writer drops secret fields; error pages show no details | T05, T31 |
| TH04 | Privilege escalation | E | A user gives themselves a stronger role (edits a form field, calls the role API, or an admin self-assigns) | A6 | 2 | 3 | **6 High** | Roles read from the DB on every request, never from the cookie or form; only `role.assign` permission may change roles; admins cannot change their own roles; separation-of-duties conflicts rejected; all changes logged | T16, T26, T27 |
| TH05 | Privilege escalation | E | Forced browsing: a user calls a URL whose button is hidden (e.g., student posts directly to the grade API) | A3–A8 | 3 | 3 | **9 High** | Every route declares a permission; a route without one is denied (default-deny); checks run on the server, the UI only mirrors them | T08, T13, T15, T23 |
| TH06 | Privilege escalation | E | Over-privileged administrator (or stolen admin account) reads or changes grades | A3, A4 | 2 | 3 | **6 High** | Admin role has no academic permissions; academic access needs a separate role; Admin + Auditor conflict | T17, T27 |
| TH07 | Insecure direct object reference | I, T | Student changes `/students/1001/grades` to `/students/1002/grades` (or a form id) to see or edit another record | A3, A4 | 3 | 2 | **6 High** | Record-level check: the owner id comes from the session, and SQL filters by it (`WHERE student_id = %s`); not-owned records return 404; rejection logged | T06, T07, T33 |
| TH08 | Unauthorized grade modification | T | Lecturer edits a course they do not teach, grades a student not enrolled, or a Registrar/Student edits grades | A3 | 3 | 3 | **9 High** | Permission `grade.write` + scope check: lecturer assigned to the course **and** student enrolled in it; grade range 0–10 validated; one transaction; old/new value logged; rejected attempts logged | T10, T11, T13, T24, T25 |
| TH09 | SQL injection | T, I, E | Input like `' OR 1=1 --` changes the SQL in login or search | A1–A7 | 2 | 3 | **6 High** | Only parameterized SQL (psycopg `%s`); input validation; `urs_app` cannot run DDL, cannot delete audit rows | T18, T30 |
| TH10 | Cross-site scripting | T, E | Script saved in a profile field (e.g., address) runs in a lecturer's or registrar's browser | A2, A3 | 2 | 3 | **6 High** | Jinja2 auto-escaping for all output; strict CSP (no inline script); `HttpOnly` cookie so a script cannot read the session | T19 |
| TH11 | Unauthorized grade modification | T | Cross-site request forgery: another website makes a logged-in lecturer's browser submit a grade change | A3, A6 | 2 | 3 | **6 High** | CSRF token on every state-changing request; `SameSite=Strict` cookie; changes only through POST | T22 |
| TH12 | Audit-log tampering | T, R | Someone edits or deletes log rows to hide an action, or denies having done it | A7 | 2 | 3 | **6 High** | App account has only `INSERT, SELECT` on the log; DB trigger blocks `UPDATE/DELETE/TRUNCATE`; each row stores the hash of the previous row (hash chain) and the Auditor can verify the chain; server-side timestamps | T14, T20, T29, T30 |
| TH13 | Leakage of credentials or sensitive records | I | Secrets committed to git; stack traces or SQL shown on error pages; private pages kept in browser cache | A4, A9 | 2 | 3 | **6 High** | `.env` git-ignored, `.env.example` only; secret scan of the repo; generic error pages with request id; `Cache-Control: no-store`; least-privilege DB account | T31, T34, T35 |

### Coverage of the required aspects

| Required aspect | Threats |
|---|---|
| Account compromise | TH01, TH02 |
| Privilege escalation | TH04, TH05, TH06 |
| Insecure direct object references | TH07 |
| SQL injection | TH09 |
| Cross-site scripting | TH10 |
| Unauthorized grade modification | TH08, TH11 |
| Audit-log tampering | TH12 |
| Leakage of credentials or sensitive records | TH03, TH13 |

Out of scope (noted in Task 5): denial of service at network level, physical access to the host,
compromise of the operator's own machine.

## 6. Planned tests referenced above

T01–T20 are the mandatory tests from the assignment brief. T21–T35 are our own.

| ID | Test | Expected |
|---|---|---|
| T21 | Session token changes after login (session fixation) | Old token is not valid |
| T22 | State-changing POST without CSRF token | Rejected (400), nothing changed |
| T23 | Scan of all routes: every route has a permission rule | No route is open by mistake |
| T24 | Lecturer grades a student who is not enrolled in the assigned course | Rejected and unchanged |
| T25 | Grade outside 0–10 or not a number | Rejected (400) and unchanged |
| T26 | Administrator assigns a role to themselves | Rejected and logged |
| T27 | Role combination that breaks separation of duties (Admin + Auditor) | Rejected |
| T28 | Login with unknown username vs. wrong password | Same message, similar response time |
| T29 | Audit row changed directly in the DB by the superuser | Chain verification reports the broken row |
| T30 | `urs_app` tries `UPDATE`/`DELETE` on the audit log | Database refuses |
| T31 | Search logs for passwords, tokens, DB credentials | None found |
| T32 | Repeated failed logins | Account temporarily locked; message stays generic |
| T33 | Student updates own contact info and also sends `student_id`/`name` fields | Only contact fields change |
| T34 | Server error page | No stack trace, SQL or settings |
| T35 | Secret scan of the git repository | No secrets found |
