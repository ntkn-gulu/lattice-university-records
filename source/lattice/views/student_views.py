"""Student records: own profile, profile lookup, search, create and update.

Record-level rule: the scope from the policy decides WHICH students a user
may see. A student outside the scope gets the same 404 as a student that
does not exist, so IDs cannot be probed; the attempt is audited.
"""
from flask import Blueprint, g, redirect, request, url_for

from .. import audit
from ..authz import deny, require, scopes_for
from ..db import run_one, run_query
from ..policy import Scope
from ..validation import (STUDENT_NUMBER_RE, ValidationError, clean_date, clean_email,
                          clean_phone, clean_status, clean_student_number, clean_text,
                          clean_username, like_pattern)
from .common import current_student, payload, respond

bp = Blueprint("students", __name__)

LECTURER_FIELDS = ("student_number", "full_name", "email")      # least privilege for lecturers
FULL_FIELDS = ("student_number", "full_name", "date_of_birth", "programme", "status",
               "email", "phone", "address", "username")
CONTACT_FIELDS = ("email", "phone", "address")

ENROLLMENT_GRADES_SQL = """
    SELECT e.id AS enrollment_id, c.code, c.title, c.credits, e.status, g.score
    FROM enrollments e
    JOIN courses c     ON c.id = e.course_id
    LEFT JOIN grades g ON g.enrollment_id = e.id
    WHERE e.student_id = %s
    ORDER BY c.code"""

ASSIGNED_GRADES_SQL = """
    SELECT e.id AS enrollment_id, c.code, c.title, c.credits, e.status, g.score
    FROM enrollments e
    JOIN courses c            ON c.id = e.course_id
    JOIN course_assignments ca ON ca.course_id = e.course_id AND ca.lecturer_id = %s
    LEFT JOIN grades g        ON g.enrollment_id = e.id
    WHERE e.student_id = %s
    ORDER BY c.code"""


def find_student(student_number: str) -> dict | None:
    if not STUDENT_NUMBER_RE.match(student_number or ""):
        return None
    return run_one(
        """SELECT s.*, u.username
           FROM students s LEFT JOIN users u ON u.id = s.user_id
           WHERE s.student_number = %s""",
        (student_number,))


def lecturer_teaches_student(lecturer_id: int, student_id: int) -> bool:
    return run_one(
        """SELECT 1 AS yes FROM enrollments e
           JOIN course_assignments ca ON ca.course_id = e.course_id
           WHERE ca.lecturer_id = %s AND e.student_id = %s AND e.status = 'enrolled'""",
        (lecturer_id, student_id)) is not None


def profile_scope(student: dict) -> Scope | None:
    """The widest scope under which the current user may see this student."""
    scopes = scopes_for("profile.read")
    if Scope.ANY in scopes:
        return Scope.ANY
    if Scope.OWN in scopes and student["user_id"] == g.user.id:
        return Scope.OWN
    if Scope.ENROLLED_IN_ASSIGNED in scopes and lecturer_teaches_student(g.user.id, student["id"]):
        return Scope.ENROLLED_IN_ASSIGNED
    return None


def visible_profile(student: dict, scope: Scope) -> dict:
    fields = LECTURER_FIELDS if scope == Scope.ENROLLED_IN_ASSIGNED else FULL_FIELDS
    return {f: student.get(f) for f in fields}


def deny_record(student_number: str, permission: str):
    deny(audit.RECORD_ACCESS_DENIED, target=f"student:{student_number[:20]}", status=404,
         details={"permission": permission, "reason": "outside_scope_or_missing"})


# ---------------------------------------------------------------------------
# Own record (Student)
# ---------------------------------------------------------------------------

@bp.get("/me")
@require("profile.read")
def my_record():
    student = current_student()
    if student is None or Scope.OWN not in scopes_for("profile.read"):
        deny_record("me", "profile.read")
    courses = run_query(ENROLLMENT_GRADES_SQL, (student["id"],))
    return respond("me.html", profile=visible_profile(student | {"username": g.user.username}, Scope.OWN),
                   courses=courses)


@bp.post("/me/contact")
@require("profile.update_contact")
def update_my_contact():
    student = current_student()
    if student is None:
        deny_record("me", "profile.update_contact")
    data = payload()
    # Only these three fields are read; anything else in the request is ignored (T33).
    values = {
        "email":   clean_email(data.get("email")),
        "phone":   clean_phone(data.get("phone")),
        "address": clean_text(data.get("address"), "address", 200, required=False),
    }
    changed = [f for f in CONTACT_FIELDS if values[f] != student[f]]
    run_query(
        """UPDATE students SET email = %s, phone = %s, address = %s,
                                updated_at = now(), updated_by = %s
           WHERE id = %s AND user_id = %s""",
        (values["email"], values["phone"], values["address"], g.user.id, student["id"], g.user.id))
    audit_id = audit.write_audit(audit.PROFILE_UPDATED, audit.SUCCESS,
                                 target=f"student:{student['student_number']}",
                                 details={"fields": changed})
    if request.is_json:
        return respond("me.html", ok=True, changed=changed, audit_id=audit_id)
    return redirect(url_for("students.my_record"))


# ---------------------------------------------------------------------------
# Look up one student
# ---------------------------------------------------------------------------

def visible_grades(student: dict) -> list[dict] | None:
    """Grades of this student that the current user may read, or None."""
    scopes = scopes_for("grade.read")
    if Scope.ANY in scopes or (Scope.OWN in scopes and student["user_id"] == g.user.id):
        return run_query(ENROLLMENT_GRADES_SQL, (student["id"],))
    if Scope.ASSIGNED_COURSE in scopes:
        rows = run_query(ASSIGNED_GRADES_SQL, (g.user.id, student["id"]))
        return rows or None
    return None


@bp.get("/students/<student_number>")
@require("profile.read")
def show_student(student_number: str):
    student = find_student(student_number)
    scope = profile_scope(student) if student else None
    if scope is None:
        deny_record(student_number, "profile.read")
    can_edit = "student.update" in g.user.grants
    return respond("student.html", profile=visible_profile(student, scope), scope=scope.value,
                   courses=visible_grades(student), can_edit=can_edit,
                   edit_values={f: student.get(f) for f in FULL_FIELDS} if can_edit else None)


@bp.get("/students/<student_number>/grades")
@require("grade.read")
def student_grades(student_number: str):
    student = find_student(student_number)
    rows = visible_grades(student) if student else None
    if rows is None:
        deny_record(student_number, "grade.read")
    return respond("student_grades.html", student_number=student["student_number"],
                   full_name=student["full_name"], courses=rows)


# ---------------------------------------------------------------------------
# Search (Registrar: everyone; Lecturer: own students; Student: self)
# ---------------------------------------------------------------------------

@bp.get("/students")
@require("profile.read")
def list_students():
    query = clean_text(request.args.get("q"), "q", 50, required=False)
    pattern = like_pattern(query) if query else "%"
    scopes = scopes_for("profile.read")
    rows = run_query(
        """SELECT DISTINCT s.student_number, s.full_name, s.programme, s.status, s.email
           FROM students s
           WHERE (s.full_name ILIKE %s OR s.student_number ILIKE %s)
             AND (    %s
                  OR (%s AND s.user_id = %s)
                  OR (%s AND EXISTS (SELECT 1 FROM enrollments e
                                     JOIN course_assignments ca ON ca.course_id = e.course_id
                                     WHERE e.student_id = s.id AND e.status = 'enrolled'
                                       AND ca.lecturer_id = %s)))
           ORDER BY s.student_number
           LIMIT 100""",
        (pattern, pattern,
         Scope.ANY in scopes,
         Scope.OWN in scopes, g.user.id,
         Scope.ENROLLED_IN_ASSIGNED in scopes, g.user.id))
    if Scope.ANY not in scopes:
        rows = [{f: r[f] for f in LECTURER_FIELDS} for r in rows]
    return respond("students.html", students=rows, q=query or "")


# ---------------------------------------------------------------------------
# Create / update (Registrar)
# ---------------------------------------------------------------------------

def read_student_form(data: dict) -> dict:
    return {
        "full_name":     clean_text(data.get("full_name"), "full_name", 100),
        "date_of_birth": clean_date(data.get("date_of_birth")),
        "programme":     clean_text(data.get("programme"), "programme", 100),
        "email":         clean_email(data.get("email")),
        "phone":         clean_phone(data.get("phone")),
        "address":       clean_text(data.get("address"), "address", 200, required=False),
    }


@bp.post("/students")
@require("student.create")
def create_student():
    data = payload()
    number = clean_student_number(data.get("student_number"))
    values = read_student_form(data)
    user_id = None
    if data.get("username"):
        account = run_one("SELECT id FROM users WHERE username = %s", (clean_username(data["username"]),))
        if account is None:
            raise ValidationError("username", "No account with this username.")
        user_id = account["id"]
    if run_one("SELECT 1 AS yes FROM students WHERE student_number = %s", (number,)):
        raise ValidationError("student_number", "This student number already exists.")
    run_query(
        """INSERT INTO students (user_id, student_number, full_name, date_of_birth, programme,
                                 email, phone, address, updated_by)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)""",
        (user_id, number, values["full_name"], values["date_of_birth"], values["programme"],
         values["email"], values["phone"], values["address"], g.user.id))
    audit_id = audit.write_audit(audit.STUDENT_CREATED, audit.SUCCESS, target=f"student:{number}")
    if request.is_json:
        return respond("student.html", 201, ok=True, student_number=number, audit_id=audit_id)
    return redirect(url_for("students.show_student", student_number=number))


@bp.post("/students/<student_number>")
@require("student.update")
def update_student(student_number: str):
    student = find_student(student_number)
    if student is None:
        deny_record(student_number, "student.update")
    data = payload()
    values = read_student_form(data) | {"status": clean_status(data.get("status"))}
    changed = [f for f, v in values.items() if v != student[f]]
    run_query(
        """UPDATE students
           SET full_name = %s, date_of_birth = %s, programme = %s, status = %s,
               email = %s, phone = %s, address = %s, updated_at = now(), updated_by = %s
           WHERE id = %s""",
        (values["full_name"], values["date_of_birth"], values["programme"], values["status"],
         values["email"], values["phone"], values["address"], g.user.id, student["id"]))
    audit_id = audit.write_audit(audit.STUDENT_UPDATED, audit.SUCCESS,
                                 target=f"student:{student_number}", details={"fields": changed})
    if request.is_json:
        return respond("student.html", ok=True, changed=changed, audit_id=audit_id)
    return redirect(url_for("students.show_student", student_number=student_number))
