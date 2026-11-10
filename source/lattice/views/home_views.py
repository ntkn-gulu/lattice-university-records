"""Home page (one section per role the user holds) and health check.

Every number on the home page is read only when the user holds the
permission for it; the sections never widen what a role may see.
"""
from flask import Blueprint, g, jsonify, render_template

from ..authz import authenticated, public
from ..db import run_one, run_query
from ..policy import EXPLICIT_DENIALS, PERMISSIONS, ROLE_LABELS, SCOPE_LABELS, Role
from ..ui import can

bp = Blueprint("home", __name__)

ROLE_ORDER = [Role.STUDENT, Role.LECTURER, Role.REGISTRAR, Role.AUDITOR, Role.ADMIN]


def student_section() -> dict:
    row = run_one(
        """SELECT count(*) FILTER (WHERE e.status = 'enrolled') AS courses,
                  count(g.score) AS graded,
                  round(avg(g.score), 2) AS average
           FROM students s
           LEFT JOIN enrollments e ON e.student_id = s.id
           LEFT JOIN grades g      ON g.enrollment_id = e.id
           WHERE s.user_id = %s""", (g.user.id,))
    return row or {"courses": 0, "graded": 0, "average": None}


def lecturer_section() -> list[dict]:
    return run_query(
        """SELECT c.code, c.title,
                  count(e.id) FILTER (WHERE e.status = 'enrolled') AS enrolled,
                  count(gr.score) FILTER (WHERE e.status = 'enrolled') AS graded
           FROM course_assignments ca
           JOIN courses c          ON c.id = ca.course_id
           LEFT JOIN enrollments e ON e.course_id = c.id
           LEFT JOIN grades gr     ON gr.enrollment_id = e.id
           WHERE ca.lecturer_id = %s
           GROUP BY c.id ORDER BY c.code""", (g.user.id,))


def registrar_section() -> dict:
    return run_one(
        """SELECT (SELECT count(*) FROM students) AS students,
                  (SELECT count(*) FROM courses) AS courses,
                  (SELECT count(*) FROM enrollments WHERE status = 'enrolled') AS enrollments,
                  (SELECT count(*) FROM course_assignments) AS assignments""")


def auditor_section() -> dict:
    totals = run_one(
        """SELECT count(*) AS total,
                  count(*) FILTER (WHERE result = 'DENIED'  AND occurred_at > now() - interval '24 hours') AS denied_24h,
                  count(*) FILTER (WHERE result = 'FAILURE' AND occurred_at > now() - interval '24 hours') AS failed_24h
           FROM audit_log""")
    latest = run_query(
        """SELECT id, occurred_at, actor_username, event_type, target
           FROM audit_log WHERE result = 'DENIED' ORDER BY id DESC LIMIT 5""")
    return totals | {"latest_denied": latest}


def admin_section() -> dict:
    return run_one(
        """SELECT count(*) AS users,
                  count(*) FILTER (WHERE is_disabled) AS disabled,
                  count(*) FILTER (WHERE locked_until > now()) AS locked,
                  (SELECT count(*) FROM (SELECT user_id FROM user_roles GROUP BY user_id
                                         HAVING count(*) > 1) multi) AS multi_role
           FROM users""")


def access_summary(roles: list[Role]) -> tuple[list[dict], list[dict]]:
    allowed = []
    for permission, scopes in g.user.grants.items():
        resource, operation = PERMISSIONS[permission]
        allowed.append({"permission": permission, "resource": resource, "operation": operation,
                        "scope": " + ".join(sorted(SCOPE_LABELS[s] for s in scopes))})
    allowed.sort(key=lambda item: list(PERMISSIONS).index(item["permission"]))
    denied = []
    seen = set()
    for role, permission, reason in EXPLICIT_DENIALS:
        if role in roles and permission not in g.user.grants and permission not in seen:
            seen.add(permission)
            resource, operation = PERMISSIONS[permission]
            denied.append({"resource": resource, "operation": operation, "reason": reason})
    return allowed, denied


@bp.get("/")
@authenticated
def index():
    roles = [r for r in ROLE_ORDER if r in g.user.roles]
    sections = {}
    if Role.STUDENT in roles and can("grade.read"):
        sections["student"] = student_section()
    if Role.LECTURER in roles and can("course.read"):
        sections["lecturer"] = lecturer_section()
    if Role.REGISTRAR in roles and can("profile.read"):
        sections["registrar"] = registrar_section()
    if Role.AUDITOR in roles and can("audit.read"):
        sections["auditor"] = auditor_section()
    if Role.ADMIN in roles and can("user.read"):
        sections["admin"] = admin_section()
    allowed, denied = access_summary(roles)
    return render_template("home.html", roles=roles, role_labels_map=ROLE_LABELS, sections=sections,
                           allowed=allowed, denied=denied, total_permissions=len(PERMISSIONS),
                           primary_role=roles[0].value if roles else "student")


@bp.get("/healthz")
@public
def health():
    # Says only "up or down"; never returns versions or settings.
    db_ok = run_one("SELECT 1 AS ok") is not None
    return jsonify(status="ok", database="ok" if db_ok else "down")
