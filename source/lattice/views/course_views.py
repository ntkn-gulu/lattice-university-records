"""Courses, rosters, lecturer assignment and enrollment."""
from flask import Blueprint, g, redirect, request, url_for

from .. import audit
from ..authz import deny, require, scopes_for, teaches_course
from ..db import run_one, run_query
from ..policy import Role, Scope
from ..validation import (COURSE_CODE_RE, ValidationError, clean_course_code,
                          clean_student_number, clean_username)
from .common import payload, respond

bp = Blueprint("courses", __name__)

COURSE_SCOPE_SQL = """
    (    %s
     OR (%s AND EXISTS (SELECT 1 FROM course_assignments ca
                        WHERE ca.course_id = c.id AND ca.lecturer_id = %s))
     OR (%s AND EXISTS (SELECT 1 FROM enrollments e JOIN students s ON s.id = e.student_id
                        WHERE e.course_id = c.id AND e.status = 'enrolled' AND s.user_id = %s)))"""

# Complete statements built once from constant parts (no user input inside).
LIST_COURSES_SQL = """
    SELECT c.code, c.title, c.credits, c.term,
           EXISTS (SELECT 1 FROM course_assignments ca
                   WHERE ca.course_id = c.id AND ca.lecturer_id = %s) AS teaching,
           (SELECT count(*) FROM enrollments e
            WHERE e.course_id = c.id AND e.status = 'enrolled') AS enrolled
    FROM courses c
    WHERE """ + COURSE_SCOPE_SQL + """
    ORDER BY c.code"""

COURSE_IN_SCOPE_SQL = "SELECT 1 AS yes FROM courses c WHERE c.id = %s AND " + COURSE_SCOPE_SQL


def course_scope_params() -> tuple:
    scopes = scopes_for("course.read")
    return (Scope.ANY in scopes,
            Scope.ASSIGNED_COURSE in scopes, g.user.id,
            Scope.ENROLLED_COURSES in scopes, g.user.id)


def find_course(code: str) -> dict | None:
    if not COURSE_CODE_RE.match(code or ""):
        return None
    return run_one("SELECT * FROM courses WHERE code = %s", (code,))


def deny_course(code: str, permission: str):
    deny(audit.RECORD_ACCESS_DENIED, target=f"course:{code[:20]}", status=404,
         details={"permission": permission, "reason": "outside_scope_or_missing"})


def scope_covers_course(permission: str, course_id: int) -> bool:
    scopes = scopes_for(permission)
    return Scope.ANY in scopes or (Scope.ASSIGNED_COURSE in scopes and teaches_course(g.user.id, course_id))


# ---------------------------------------------------------------------------
# Read
# ---------------------------------------------------------------------------

@bp.get("/courses")
@require("course.read")
def list_courses():
    rows = run_query(LIST_COURSES_SQL, (g.user.id, *course_scope_params()))
    return respond("courses.html", courses=rows)


@bp.get("/courses/<code>")
@require("course.read")
def show_course(code: str):
    course = find_course(code)
    if course is None or run_one(COURSE_IN_SCOPE_SQL, (course["id"], *course_scope_params())) is None:
        deny_course(code, "course.read")

    lecturers = run_query(
        """SELECT u.username, u.display_name FROM course_assignments ca
           JOIN users u ON u.id = ca.lecturer_id
           WHERE ca.course_id = %s ORDER BY u.display_name""", (course["id"],))

    roster = None
    if scope_covers_course("enrollment.read", course["id"]):
        show_grades = scope_covers_course("grade.read", course["id"])
        roster = run_query(
            """SELECT e.id AS enrollment_id, s.student_number, s.full_name, s.email, e.status,
                      CASE WHEN %s THEN g.score END AS score,
                      CASE WHEN %s THEN g.updated_at END AS updated_at
               FROM enrollments e
               JOIN students s    ON s.id = e.student_id
               LEFT JOIN grades g ON g.enrollment_id = e.id
               WHERE e.course_id = %s
               ORDER BY e.status, s.student_number""",
            (show_grades, show_grades, course["id"]))

    teaching = teaches_course(g.user.id, course["id"])
    can_grade = "grade.write" in g.user.grants and teaching
    sod_blocked = g.user.has_role(Role.LECTURER) and teaching   # display only; the POST checks again
    can_assign = "course.assign_lecturer" in g.user.grants
    lecturer_options = []
    if can_assign:
        lecturer_options = run_query(
            """SELECT u.username, u.display_name FROM users u
               JOIN user_roles ur ON ur.user_id = u.id AND ur.role_code = 'lecturer'
               WHERE NOT u.is_disabled AND u.id NOT IN
                     (SELECT lecturer_id FROM course_assignments WHERE course_id = %s)
               ORDER BY u.display_name""", (course["id"],))
    return respond("course.html", course={k: course[k] for k in ("code", "title", "credits", "term")},
                   lecturers=lecturers, roster=roster, can_grade=can_grade,
                   can_manage="enrollment.manage" in g.user.grants, can_assign=can_assign,
                   sod_blocked=sod_blocked,
                   lecturer_options=lecturer_options)


# ---------------------------------------------------------------------------
# Lecturer assignment (Registrar)
# ---------------------------------------------------------------------------

@bp.post("/courses/<code>/lecturers")
@require("course.assign_lecturer")
def assign_lecturer(code: str):
    course = find_course(code)
    if course is None:
        deny_course(code, "course.assign_lecturer")
    username = clean_username(payload().get("username"))
    lecturer = run_one(
        """SELECT u.id FROM users u JOIN user_roles ur ON ur.user_id = u.id
           WHERE u.username = %s AND ur.role_code = %s AND NOT u.is_disabled""",
        (username, Role.LECTURER.value))
    if lecturer is None:
        raise ValidationError("username", "This user is not an active lecturer.")
    run_query("""INSERT INTO course_assignments (course_id, lecturer_id, assigned_by)
                 VALUES (%s, %s, %s) ON CONFLICT DO NOTHING""",
              (course["id"], lecturer["id"], g.user.id))
    audit_id = audit.write_audit(audit.LECTURER_ASSIGNED, audit.SUCCESS, target=f"course:{code}",
                                 details={"lecturer": username})
    if request.is_json:
        return respond("course.html", ok=True, audit_id=audit_id)
    return redirect(url_for("courses.show_course", code=code))


@bp.post("/courses/<code>/lecturers/<username>/remove")
@require("course.assign_lecturer")
def remove_lecturer(code: str, username: str):
    course = find_course(code)
    if course is None:
        deny_course(code, "course.assign_lecturer")
    username = clean_username(username)
    removed = run_query(
        """DELETE FROM course_assignments ca USING users u
           WHERE ca.lecturer_id = u.id AND ca.course_id = %s AND u.username = %s
           RETURNING ca.lecturer_id""", (course["id"], username))
    if not removed:
        raise ValidationError("username", "This lecturer is not assigned to the course.")
    audit_id = audit.write_audit(audit.LECTURER_REMOVED, audit.SUCCESS, target=f"course:{code}",
                                 details={"lecturer": username})
    if request.is_json:
        return respond("course.html", ok=True, audit_id=audit_id)
    return redirect(url_for("courses.show_course", code=code))


# ---------------------------------------------------------------------------
# Enrollment (Registrar)
# ---------------------------------------------------------------------------

def deny_if_teaching(course: dict) -> None:
    """Dynamic separation of duties: no enrollment changes in a course you teach."""
    if g.user.has_role(Role.LECTURER) and teaches_course(g.user.id, course["id"]):
        deny(audit.ACCESS_DENIED, target=f"course:{course['code']}", status=403,
             details={"permission": "enrollment.manage", "reason": "sod_teaches_course"},
             message="Separation of duties: you teach this course, so another registrar must change its enrollment.")


@bp.post("/enrollments")
@require("enrollment.manage")
def create_enrollment():
    data = payload()
    number = clean_student_number(data.get("student_number"))
    code = clean_course_code(data.get("course_code"))
    student = run_one("SELECT id FROM students WHERE student_number = %s", (number,))
    course = find_course(code)
    if student is None:
        raise ValidationError("student_number", "No student with this number.")
    if course is None:
        raise ValidationError("course_code", "No course with this code.")
    deny_if_teaching(course)

    existing = run_one("SELECT id, status FROM enrollments WHERE student_id = %s AND course_id = %s",
                       (student["id"], course["id"]))
    if existing and existing["status"] == "enrolled":
        raise ValidationError("student_number", "This student is already enrolled.")
    if existing:
        run_query("UPDATE enrollments SET status = 'enrolled', updated_at = now() WHERE id = %s",
                  (existing["id"],))
        enrollment_id = existing["id"]
    else:
        enrollment_id = run_one(
            """INSERT INTO enrollments (student_id, course_id, created_by)
               VALUES (%s, %s, %s) RETURNING id""",
            (student["id"], course["id"], g.user.id))["id"]
    audit_id = audit.write_audit(audit.ENROLLMENT_CREATED, audit.SUCCESS,
                                 target=f"enrollment:{enrollment_id}",
                                 details={"student_number": number, "course": code})
    if request.is_json:
        return respond("course.html", 201, ok=True, enrollment_id=enrollment_id, audit_id=audit_id)
    return redirect(url_for("courses.show_course", code=code))


@bp.post("/enrollments/<int:enrollment_id>/drop")
@require("enrollment.manage")
def drop_enrollment(enrollment_id: int):
    row = run_one(
        """SELECT e.id, e.status, c.id AS course_id, c.code, s.student_number
           FROM enrollments e JOIN courses c ON c.id = e.course_id
           JOIN students s ON s.id = e.student_id
           WHERE e.id = %s""", (enrollment_id,))
    if row is None:
        deny(audit.RECORD_ACCESS_DENIED, target=f"enrollment:{enrollment_id}", status=404,
             details={"permission": "enrollment.manage", "reason": "missing"})
    deny_if_teaching({"id": row["course_id"], "code": row["code"]})
    if row["status"] == "dropped":
        raise ValidationError("enrollment", "This enrollment is already dropped.")
    run_query("UPDATE enrollments SET status = 'dropped', updated_at = now() WHERE id = %s",
              (enrollment_id,))
    audit_id = audit.write_audit(audit.ENROLLMENT_DROPPED, audit.SUCCESS,
                                 target=f"enrollment:{enrollment_id}",
                                 details={"student_number": row["student_number"], "course": row["code"]})
    if request.is_json:
        return respond("course.html", ok=True, audit_id=audit_id)
    return redirect(url_for("courses.show_course", code=row["code"]))
