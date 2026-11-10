"""Database-level security controls (schema.sql).

These tests use the same account as the web app (urs_app), so they prove
what the database itself refuses, even if the application had a bug.
"""
import psycopg
import pytest
from psycopg import errors

from conftest import observe, observe_error


def user_id(conn, username: str) -> int:
    return conn.execute("SELECT id FROM users WHERE username = %s", (username,)).fetchone()["id"]


def enrollment_id(conn, student_number: str, course_code: str) -> int:
    row = conn.execute(
        """SELECT e.id FROM enrollments e
           JOIN students s ON s.id = e.student_id
           JOIN courses  c ON c.id = e.course_id
           WHERE s.student_number = %s AND c.code = %s""",
        (student_number, course_code)).fetchone()
    return row["id"]


# ---------- T05: no plaintext passwords ----------

def test_t05_user_table_holds_only_argon2id_hashes(app_db):
    rows = app_db.execute("SELECT username, password_hash FROM users").fetchall()
    assert len(rows) == 14
    for row in rows:
        assert row["password_hash"].startswith("$argon2id$v=19$")
        assert "Lattice#2026" not in row["password_hash"]
    salts = {row["password_hash"].split("$")[4] for row in rows}
    assert len(salts) == len(rows)                         # every hash has its own salt
    observe(f"{len(rows)} rows, all Argon2id ({rows[0]['password_hash'].split('$')[3]}); "
            f"{len(salts)} different salts; example {rows[0]['username']}: {rows[0]['password_hash'][:42]}…")


def test_database_refuses_a_plaintext_password(app_db):
    with pytest.raises(errors.CheckViolation) as caught:
        app_db.execute("INSERT INTO users (username, display_name, password_hash) VALUES (%s, %s, %s)",
                       ("plain.user", "Plain", "Lattice#2026"))
    observe_error(caught, "INSERT a plaintext password")


# ---------- T29 / T30: append-only, hash-chained audit log ----------

def test_t30_app_account_cannot_update_audit_log(app_db):
    with pytest.raises(errors.InsufficientPrivilege) as caught:
        app_db.execute("UPDATE audit_log SET result = 'SUCCESS'")
    observe_error(caught, "urs_app UPDATE audit_log")


def test_t30_app_account_cannot_delete_audit_log(app_db):
    with pytest.raises(errors.InsufficientPrivilege) as caught:
        app_db.execute("DELETE FROM audit_log")
    observe_error(caught, "urs_app DELETE FROM audit_log")


def test_t30_app_account_cannot_truncate_audit_log(app_db):
    with pytest.raises(errors.InsufficientPrivilege) as caught:
        app_db.execute("TRUNCATE audit_log")
    observe_error(caught, "urs_app TRUNCATE audit_log")


def test_trigger_blocks_audit_changes_even_for_superuser(super_db):
    with pytest.raises(errors.InsufficientPrivilege, match="append-only") as caught:
        super_db.execute("DELETE FROM lattice.audit_log")
    observe_error(caught, "Superuser DELETE FROM audit_log (triggers on)")


def test_audit_insert_gets_server_time_and_chain(app_db):
    row = app_db.execute(
        """INSERT INTO audit_log (actor_user_id, actor_username, event_type, target, result,
                                  occurred_at, id, prev_hash, row_hash)
           VALUES (NULL, 'tester', 'TEST_EVENT', 'none', 'SUCCESS',
                   '2000-01-01', 999999, '\\x00', '\\x00')
           RETURNING id, occurred_at, prev_hash, row_hash""").fetchone()
    assert row["id"] != 999999                             # the app cannot choose the id …
    assert row["occurred_at"].year >= 2026                 # … or back-date the entry …
    assert len(row["prev_hash"]) == 32 and len(row["row_hash"]) == 32   # … or fake the chain
    assert all(r["ok"] for r in app_db.execute("SELECT * FROM audit_verify()").fetchall())


def test_t29_chain_verification_detects_tampering(super_db):
    # A superuser can switch triggers off. The hash chain still shows the change.
    super_db.execute("SET LOCAL session_replication_role = replica")
    super_db.execute("UPDATE lattice.audit_log SET result = 'FAILURE' WHERE id = 1")
    broken = super_db.execute("SELECT * FROM lattice.audit_verify() WHERE NOT ok").fetchall()
    assert [r["id"] for r in broken] == [1]
    assert broken[0]["reason"] == "row content does not match its hash"
    observe(f"Triggers off, row 1 edited → audit_verify() flags only row {broken[0]['id']}: “{broken[0]['reason']}”")


# ---------- Least privilege for urs_app ----------

def test_app_account_cannot_create_tables(app_db):
    with pytest.raises(errors.InsufficientPrivilege):
        app_db.execute("CREATE TABLE lattice.evil (id int)")


def test_app_account_cannot_delete_records(app_db):
    for table in ("students", "grades", "enrollments", "users", "courses"):
        with pytest.raises(errors.InsufficientPrivilege):
            app_db.execute(f"DELETE FROM {table}")         # table names are constants, not input
        app_db.rollback()


def test_app_account_cannot_rename_a_user(app_db):
    with pytest.raises(errors.InsufficientPrivilege):
        app_db.execute("UPDATE users SET username = 'hacker' WHERE username = 'stu.an'")


def test_app_account_cannot_change_courses(app_db):
    with pytest.raises(errors.InsufficientPrivilege):
        app_db.execute("UPDATE courses SET credits = 10")


# ---------- Role rules enforced by the database ----------

def test_t26_database_refuses_self_granted_role(app_db):
    admin = user_id(app_db, "admin.linh")
    with pytest.raises(errors.CheckViolation) as caught:
        app_db.execute("INSERT INTO user_roles (user_id, role_code, granted_by) VALUES (%s, 'registrar', %s)",
                       (admin, admin))
    observe_error(caught, "DB: admin grants a role to self")


def test_t27_database_refuses_admin_plus_auditor(app_db):
    auditor = user_id(app_db, "auditor.minh")
    admin = user_id(app_db, "admin.linh")
    with pytest.raises(errors.CheckViolation, match="separation of duties") as caught:
        app_db.execute("INSERT INTO user_roles (user_id, role_code, granted_by) VALUES (%s, 'admin', %s)",
                       (auditor, admin))
    observe_error(caught, "DB: give admin role to auditor.minh")


# ---------- Grade writer rules enforced by the database ----------

def test_t11_database_refuses_grade_from_unassigned_lecturer(app_db):
    mai = user_id(app_db, "lec.mai")                       # teaches SE301 only
    target = enrollment_id(app_db, "523H0101", "IS101")
    with pytest.raises(errors.InsufficientPrivilege, match="not assigned") as caught:
        app_db.execute("UPDATE grades SET score = 10, updated_by = %s WHERE enrollment_id = %s",
                       (mai, target))
    observe_error(caught, "DB: lec.mai UPDATE grade in IS101")


def test_database_refuses_self_grading(super_db):
    khoa = user_id(super_db, "ta.khoa")                    # student + co-lecturer of IS101
    super_db.execute(
        """INSERT INTO lattice.enrollments (student_id, course_id)
           SELECT s.id, c.id FROM lattice.students s, lattice.courses c
           WHERE s.student_number = '521H0077' AND c.code = 'IS101'""")
    own = enrollment_id(super_db, "521H0077", "IS101")
    with pytest.raises(errors.InsufficientPrivilege, match="self-grading"):
        super_db.execute("INSERT INTO lattice.grades (enrollment_id, score, created_by, updated_by) "
                         "VALUES (%s, 10, %s, %s)", (own, khoa, khoa))


def test_database_refuses_grade_outside_0_to_10(app_db):
    tuan = user_id(app_db, "lec.tuan")
    target = enrollment_id(app_db, "523H0101", "IS101")
    with pytest.raises(errors.CheckViolation) as caught:
        app_db.execute("UPDATE grades SET score = 11, updated_by = %s WHERE enrollment_id = %s",
                       (tuan, target))
    observe_error(caught, "DB: score = 11")


def test_assigned_lecturer_can_update_grade(app_db):
    tuan = user_id(app_db, "lec.tuan")
    target = enrollment_id(app_db, "523H0101", "IS101")
    row = app_db.execute("UPDATE grades SET score = 9.25, updated_by = %s WHERE enrollment_id = %s "
                         "RETURNING score", (tuan, target)).fetchone()
    assert float(row["score"]) == 9.25                     # rolled back after the test
