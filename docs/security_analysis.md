# Lattice — Security Analysis (Task 5)

This file lists what Lattice still does **not** protect well, and the improvements we
already built on top of the brief. Each item has the six fields the brief asks for.

Scale (same as the threat model): **Likelihood (L)** and **Impact (I)** go from 1 (low) to 3 (high).
**Risk = L × I**, where 1–2 is Low, 3–4 is Medium and 6–9 is High.
The risk is rated for a **real deployment** of the current code, not for the local demo.

## 1. Summary

| ID | Limitation / improvement | L | I | Risk | Implemented? |
|---|---|---|---|---|---|
| LIM-01 | No multi-factor authentication | 2 | 3 | **6 High** | No |
| LIM-02 | Demo runs over plain HTTP (no TLS, no HSTS) | 3 | 3 | **9 High** | Partly (switch only) |
| LIM-03 | Lockout can be used to block other users | 2 | 2 | **4 Medium** | No |
| LIM-04 | No self-service password change or reset | 2 | 2 | **4 Medium** | No |
| LIM-05 | A DB superuser can rebuild the whole audit chain | 1 | 3 | **3 Medium** | Partly |
| LIM-06 | No encryption at rest and no backup process | 1 | 3 | **3 Medium** | No |
| LIM-07 | No break-glass (emergency) access | 1 | 3 | **3 Medium** | No |
| LIM-08 | No alerts on suspicious audit events | 2 | 2 | **4 Medium** | No |
| LIM-09 | Role model can grow into "role explosion" | 2 | 1 | **2 Low** | No |
| IMP-01 | CSRF protection on every state-changing request | — | — | *was 6 High* | **Yes** (T22) |
| IMP-02 | Brute-force protection: lockout + same-time check for unknown users | — | — | *was 9 High* | **Yes** (T28, T32) |
| IMP-03 | Tamper-evident audit log (hash chain + verify) | — | — | *was 6 High* | **Yes** (T29, T30) |
| IMP-04 | Database rules as a second layer (grades, roles) | — | — | *was 6 High* | **Yes** (T11, T26, T27) |
| IMP-05 | Live audit view kept idle sessions alive (found in our own review) | — | — | *was 4 Medium* | **Yes** (fixed + test) |

## 2. Remaining limitations

### LIM-01 · No multi-factor authentication
- **Description:** Login needs only a username and a password. If a lecturer's or the
  administrator's password is phished or reused from another leaked site, the attacker gets
  the full account. Lockout (IMP-02) slows guessing but does not help when the password is already known.
- **Likelihood:** 2 — phishing and password reuse are common in universities.
- **Impact:** 3 — a lecturer account can change grades, an administrator account can change roles.
- **Risk:** 6 High.
- **Recommendation:** Add TOTP (authenticator app) or WebAuthn / passkeys, required at least
  for Lecturer, Registrar, Security Auditor and System Administrator. Ask for the second factor
  again before role changes (step-up authentication).
- **Implemented?** No.

### LIM-02 · Demo runs over plain HTTP
- **Description:** `source/run.py` serves on `http://127.0.0.1:5000`. Cookies are `HttpOnly` and
  `SameSite=Strict`, but the `Secure` flag is only set when `LATTICE_COOKIE_SECURE=1`, and there is no
  HSTS header. On a real network, passwords and session cookies could be read or changed on the way.
- **Likelihood:** 3 if the app is put on a network as it is (the demo itself listens on localhost only).
- **Impact:** 3 — stolen passwords and sessions.
- **Risk:** 9 High (for deployment).
- **Recommendation:** Put a TLS reverse proxy (Caddy or nginx) in front of waitress, set
  `LATTICE_COOKIE_SECURE=1`, add `Strict-Transport-Security`, and redirect HTTP to HTTPS.
- **Implemented?** Partly — the `Secure` cookie switch exists; TLS and HSTS do not.

### LIM-03 · Lockout can be used to block other users
- **Description:** Five wrong passwords lock an account for 15 minutes. Usernames follow a pattern
  (`stu.an`, `lec.tuan`), so anyone can lock a known user on purpose, for example a lecturer just
  before the grade deadline. The lock is per account, not per source address.
- **Likelihood:** 2 — easy to do, but it needs a motive.
- **Impact:** 2 — the user is blocked for 15 minutes; no data is lost.
- **Risk:** 4 Medium.
- **Recommendation:** Count failures per account **and** per IP address, add growing delays or a
  CAPTCHA instead of a hard lock, let a user with MFA unlock themselves, and alert the user and the
  auditor when an account is locked.
- **Implemented?** No (lockout itself is implemented, see IMP-02).

### LIM-04 · No self-service password change or reset
- **Description:** The administrator types the first password when creating an account
  (12–256 characters, stored as Argon2id). The user cannot change it later and there is no
  "forgot password" flow, so the administrator knows every new user's password, and an old password
  can stay in use for years. Passwords are not checked against lists of leaked passwords.
- **Likelihood:** 2.
- **Impact:** 2 — mainly an insider risk and weak passwords over time.
- **Risk:** 4 Medium.
- **Recommendation:** Force a password change at first login; add a "change password" page that
  asks for the current password and ends all other sessions; add a reset flow with a one-time,
  short-lived token sent by e-mail; reject passwords found in breach lists (k-anonymity check).
- **Implemented?** No.

### LIM-05 · A DB superuser can rebuild the whole audit chain
- **Description:** The app account cannot change the log (T30), a trigger blocks every UPDATE/DELETE
  even for the superuser, and the hash chain shows any single edited row (T29). But a person with full
  superuser access can turn the triggers off, edit a row **and recompute every later hash**. The chain
  would then look valid, because nothing outside the database remembers the last hash.
- **Likelihood:** 1 — needs the superuser password and knowledge of the chain.
- **Impact:** 3 — evidence of an attack could be erased.
- **Risk:** 3 Medium.
- **Recommendation:** Anchor the chain outside the database: copy the latest `row_hash` on a schedule
  to write-once storage (or sign it with a key that only the auditor holds), and stream audit rows to a
  separate log server / SIEM. Keep the superuser password away from application staff.
- **Implemented?** Partly — append-only rights, blocking triggers and the hash chain are implemented;
  external anchoring is not.

### LIM-06 · No encryption at rest and no backup process
- **Description:** PostgreSQL data lives in a normal Docker volume. Dates of birth, addresses and
  grades are stored as plain values, and there is no backup or restore procedure. A copied disk or a
  lost laptop exposes the data; a broken disk loses it.
- **Likelihood:** 1 in the demo setting.
- **Impact:** 3 — personal data leak or loss of all grades.
- **Risk:** 3 Medium.
- **Recommendation:** Use full-disk or volume encryption on the server; consider column encryption
  (pgcrypto) for the most private fields; schedule encrypted `pg_dump` backups to another place, keep
  the backup keys apart, and test a restore every term.
- **Implemented?** No.

### LIM-07 · No break-glass (emergency) access
- **Description:** Every rule is strict on purpose: an administrator cannot change their own roles,
  and Administrator + Auditor cannot be combined. If the only administrator is locked out, disabled or
  away, nobody can manage accounts, and there is no controlled way to fix an urgent grade problem.
- **Likelihood:** 1.
- **Impact:** 3 — the system cannot be managed during an incident.
- **Risk:** 3 Medium.
- **Recommendation:** Keep at least two administrator accounts; create a sealed break-glass account
  (password split between two people, MFA) whose every use sends an alert and is reviewed by the auditor
  afterwards.
- **Implemented?** No.

### LIM-08 · No alerts on suspicious audit events
- **Description:** Every denial and every lockout is logged, but someone must open the Audit console to
  see it. A burst of `ACCESS_DENIED`, `RECORD_ACCESS_DENIED` or `ACCOUNT_LOCKED` rows (for example
  someone trying many student IDs) does not warn anyone.
- **Likelihood:** 2.
- **Impact:** 2 — attacks are found late.
- **Risk:** 4 Medium.
- **Recommendation:** Add simple rules (for example "more than 10 denials from one user in 5 minutes")
  that notify the auditor; set a retention period for the log.
- **Implemented?** No.

### LIM-09 · Role model can grow into "role explosion"
- **Description:** Access is RBAC with five roles plus scopes (`own`, `assigned_course`, …) defined in
  `policy.py`. New needs such as "teaching assistant for one section only" or "registrar for one faculty"
  would need new roles or new code, and a policy change needs a new release.
- **Likelihood:** 2 as the university grows.
- **Impact:** 1 — not a direct attack; a risk of mistakes when rules become many.
- **Risk:** 2 Low.
- **Recommendation:** Move toward attribute-based rules (faculty, section, term) kept in a reviewed
  policy table, with a two-person approval for policy changes. Keep the generated matrix
  (`tools/gen_matrix.py`) so the policy can still be read by people.
- **Implemented?** No.

## 3. Improvements we implemented

### IMP-01 · CSRF protection
- **Description:** Without it, another website could make a logged-in lecturer's browser send a grade change (TH11).
- **Likelihood / impact / risk before:** 2 / 3 / 6 High.
- **What we did:** Every POST/PUT/PATCH/DELETE needs a CSRF token tied to the session (a double-submit
  cookie before login); cookies are `SameSite=Strict`; changes happen only through POST.
  A missing token gives 400 and a `CSRF_REJECTED` audit row (`source/lattice/csrf.py`).
- **Implemented?** **Yes** — test T22.

### IMP-02 · Brute-force and username-guessing protection
- **Description:** Unlimited guessing and different answers for unknown users (TH01).
- **Likelihood / impact / risk before:** 3 / 3 / 9 High.
- **What we did:** Argon2id hashing; one generic message for every failure; unknown usernames are
  checked against a dummy hash so the response time is the same; 5 failures lock the account for 15 minutes
  (`source/lattice/auth.py`).
- **Implemented?** **Yes** — tests T02, T03, T28, T32. Remaining weakness: LIM-03.

### IMP-03 · Tamper-evident audit log
- **Description:** A log that can be edited proves nothing (TH12).
- **Likelihood / impact / risk before:** 2 / 3 / 6 High.
- **What we did:** `urs_app` has only `INSERT, SELECT` on `audit_log`; triggers refuse UPDATE, DELETE
  and TRUNCATE for every account; the database sets the time and a SHA-256 hash chain; the auditor can run
  **Verify chain** in the Audit console (`audit_verify()` in `database/schema.sql`).
- **Implemented?** **Yes** — tests T29, T30, chain check. Remaining weakness: LIM-05.

### IMP-04 · Database rules as a second layer
- **Description:** If a bug ever skipped an app check, the database alone would accept anything (TH04, TH08).
- **Likelihood / impact / risk before:** 2 / 3 / 6 High.
- **What we did:** Triggers and checks in PostgreSQL refuse a grade from a lecturer who is not assigned
  to the course, self-grading, scores outside 0–10, self-granted roles and Administrator + Auditor.
- **Implemented?** **Yes** — tests T11 (DB), T25 (DB), T26 (DB), T27 (DB), self-grading.

### IMP-05 · Live audit view kept idle sessions alive
- **Description:** Found in our final review: the Audit console refreshes every few seconds, and each
  refresh counted as user activity. A forgotten auditor tab therefore never reached the 30-minute idle
  timeout, so anyone at that computer later could use the session.
- **Likelihood / impact / risk before:** 2 / 2 / 4 Medium.
- **What we did:** Automatic refreshes send the header `X-Lattice-Poll: 1`, and the server does not extend
  the session for them; when the session ends the page stops refreshing and says so.
- **Implemented?** **Yes** — test `test_background_polling_does_not_keep_an_idle_session_alive`.
