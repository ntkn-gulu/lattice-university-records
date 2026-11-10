# Lattice — Access-control policy explained (Task 2)

The full matrix is in `docs/access_matrix.md`. It is generated from
`source/lattice/policy.py`, the same file the application uses to decide every
request, so the document and the code cannot drift apart.
(Target length: at most two pages in the report.)

## 1. Default-deny

Access is denied unless a rule allows it. This works at three levels:

1. **Routes.** Every route must declare the permission it needs with
   `@require("grade.write")`. At start-up the app lists all routes; a route with no
   declared permission (other than the public login page and static files) makes
   the start-up fail, and test T23 checks the same thing.
2. **Grants.** `GRANTS` lists the allowed (role, permission, scope) triples.
   A pair that is not listed is denied. There is no "allow all" or wildcard rule.
3. **Records.** Even with the permission, the query only returns rows inside the
   allowed scope. If the record is outside the scope, the result is empty and the
   request is refused.

A refused request returns **403** (no permission at all) or **404** (permission
exists, but this record is not yours). 404 is used for records so that a student
cannot learn whether another student ID exists. Every refusal is written to the
audit log and the transaction is rolled back, so nothing changes.

## 2. Least privilege

- Each role gets only what its job needs. Lecturers see **only student number,
  name and email** of their own students, not birth date or address.
  Students may change **only** email, phone and address.
- The Security Auditor has only read permissions. The System Administrator has
  account and role permissions, but **no academic permission** at all.
- The same idea applies under the application: the web app connects to
  PostgreSQL as `urs_app`, which has only the table rights it needs, no DDL
  rights and only `INSERT, SELECT` on the audit log. Even a successful SQL
  injection could not drop tables or delete audit rows.

## 3. Separation of duties (SoD)

Some tasks are split so that one person cannot complete a risky action alone
and then hide it:

| Duty | Who does it | Who cannot |
|---|---|---|
| Create accounts, assign roles | Administrator | Auditor |
| Review the audit log | Auditor | Administrator, Registrar |
| Enroll students | Registrar | Lecturer (for courses they teach) |
| Enter grades | Lecturer | Registrar, Administrator |

## 4. Role conflicts

- **Static conflict:** a user can never hold **Administrator + Security Auditor**.
  The person who changes accounts and roles must not also audit those changes.
  `role.assign` refuses this combination (test T27).
- **Dynamic conflicts** (checked on the specific record):
  - A lecturer can never grade **themselves** (for example a PhD student who also
    teaches).
  - A user who is both Registrar and Lecturer cannot change **enrollment of a
    course they teach** (otherwise they could add a student and then grade them).
  - An administrator cannot change **their own** roles or disable **their own**
    account (test T26). Another administrator must do it.

## 5. Users with several roles

Roles are stored in the `user_roles` table and **loaded from the database on
every request**; they are never taken from the cookie or from a form field.
The effective rights are the **union** of all role grants
(`grants_for(roles)`), after the SoD check. For example, a user who is Student +
Lecturer may read their own grades (scope *own*) and write grades in courses they
teach (scope *assigned course*), but still cannot grade their own enrollment.
The interface shows which roles are active, but the server decides every
request independently of what the interface shows.

## 6. How ownership and course assignment are checked

The scope is checked **inside the SQL query**, using the user ID from the
server-side session, never an ID sent by the browser.

Student reads grades (scope *own*):

```sql
SELECT c.code, c.title, g.score
FROM   grades g
JOIN   enrollments e ON e.id = g.enrollment_id
JOIN   students    s ON s.id = e.student_id
JOIN   courses     c ON c.id = e.course_id
WHERE  s.user_id = %s;              -- %s = user id from the session
```

Lecturer updates a grade (scope *assigned course* + conditions):

```sql
UPDATE grades g
SET    score = %s, updated_by = %s, updated_at = now()
FROM   enrollments e
JOIN   course_assignments ca ON ca.course_id = e.course_id
JOIN   students s            ON s.id = e.student_id
WHERE  g.enrollment_id = e.id
  AND  e.id            = %s         -- the enrollment being graded
  AND  ca.lecturer_id  = %s         -- lecturer must teach this course
  AND  s.user_id      <> %s         -- never grade yourself
RETURNING g.score;
```

If the query changes **zero rows**, the lecturer is not assigned, the student is
not enrolled, or it is their own record. The app then refuses the request,
logs `GRADE_UPDATE_DENIED`, and rolls back. The previous score is read in the
same transaction, so the audit entry records both the old and the new value
for a successful change.
