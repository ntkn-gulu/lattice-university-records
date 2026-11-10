"""Grade creation and update (Lecturer, assigned courses only).

Three layers protect a grade:
  1. @require("grade.write")  — only the Lecturer role has the permission
  2. scope check below         — lecturer teaches the course, student is enrolled,
                                 and it is not the lecturer's own enrollment
  3. database trigger          — grades_writer_check repeats rule 2
Every refusal is logged as GRADE_UPDATE_DENIED and changes nothing.
"""
from flask import Blueprint, g, redirect, request, url_for
from psycopg import errors as pg_errors

from .. import audit
from ..authz import deny, require
from ..db import run_one, run_query
from ..validation import parse_score
from .common import payload, respond

bp = Blueprint("grades", __name__)


@bp.post("/grades/<int:enrollment_id>")
@require("grade.write", denied_event=audit.GRADE_UPDATE_DENIED)
def write_grade(enrollment_id: int):
    score = parse_score(payload().get("score"))
    target = f"enrollment:{enrollment_id}"

    row = run_one(
        """SELECT e.id, e.status, c.code, s.student_number, s.user_id AS student_user_id,
                  g.score AS old_score,
                  EXISTS (SELECT 1 FROM course_assignments ca
                          WHERE ca.course_id = e.course_id AND ca.lecturer_id = %s) AS teaches
           FROM enrollments e
           JOIN courses c     ON c.id = e.course_id
           JOIN students s    ON s.id = e.student_id
           LEFT JOIN grades g ON g.enrollment_id = e.id
           WHERE e.id = %s
           FOR UPDATE OF e""",
        (g.user.id, enrollment_id))

    if row is None or not row["teaches"]:
        deny(audit.GRADE_UPDATE_DENIED, target, status=404,
             details={"reason": "course_not_assigned_or_missing", "attempted_score": str(score)},
             message="You do not teach this course, or this record does not exist. Nothing was changed.")
    details = {"course": row["code"], "student_number": row["student_number"]}
    if row["status"] != "enrolled":
        deny(audit.GRADE_UPDATE_DENIED, target, status=409,
             details=details | {"reason": "student_not_enrolled"},
             message="This student is not enrolled in the course now. Nothing was changed.")
    if row["student_user_id"] == g.user.id:
        deny(audit.GRADE_UPDATE_DENIED, target, status=403,
             details=details | {"reason": "self_grading"},
             message="You cannot grade your own enrollment. Nothing was changed.")

    try:
        if row["old_score"] is None:
            run_query("""INSERT INTO grades (enrollment_id, score, created_by, updated_by)
                         VALUES (%s, %s, %s, %s)""", (enrollment_id, score, g.user.id, g.user.id))
            event = audit.GRADE_CREATED
        else:
            run_query("""UPDATE grades SET score = %s, updated_by = %s, updated_at = now()
                         WHERE enrollment_id = %s""", (score, g.user.id, enrollment_id))
            event = audit.GRADE_UPDATED
    except (pg_errors.InsufficientPrivilege, pg_errors.CheckViolation):
        # The database trigger refused it (layer 3).
        deny(audit.GRADE_UPDATE_DENIED, target, status=403,
             details=details | {"reason": "database_rule"},
             message="The database refused this change. Nothing was changed.")

    old = None if row["old_score"] is None else str(row["old_score"])
    audit_id = audit.write_audit(event, audit.SUCCESS, target,
                                 details=details | {"old_score": old, "new_score": str(score)})
    if request.is_json:
        return respond("course.html", ok=True, score=str(score), old_score=old,
                       event=event, audit_id=audit_id)
    return redirect(url_for("courses.show_course", code=row["code"]))
