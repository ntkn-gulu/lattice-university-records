"""Access-control policy: the single source of truth.

The route guards, the Auditor's "Access control" page, the matrix in the
report (tools/gen_matrix.py) and the tests all read this file, so they can
never disagree.

Rules:
  * Default-deny: a (role, permission) pair that is not listed is denied.
  * A grant has a scope that limits WHICH records it covers.
  * A user with several roles gets the union of their grants, but the
    separation-of-duties rules below are checked first.
"""
from enum import Enum


class Role(str, Enum):
    STUDENT   = "student"
    LECTURER  = "lecturer"
    REGISTRAR = "registrar"
    AUDITOR   = "auditor"
    ADMIN     = "admin"


class Scope(str, Enum):
    OWN                  = "own"                   # only the user's own student record
    ASSIGNED_COURSE      = "assigned_course"       # only courses the lecturer is assigned to
    ENROLLED_IN_ASSIGNED = "enrolled_in_assigned"  # students enrolled in one of those courses
    ENROLLED_COURSES     = "enrolled_courses"      # only courses the student is enrolled in
    ANY                  = "any"                   # every record of this type


ROLE_LABELS = {
    Role.STUDENT:   "Student",
    Role.LECTURER:  "Lecturer",
    Role.REGISTRAR: "Registrar",
    Role.AUDITOR:   "Security Auditor",
    Role.ADMIN:     "System Administrator",
}

SCOPE_LABELS = {
    Scope.OWN:                  "Own only",
    Scope.ASSIGNED_COURSE:      "Assigned courses only",
    Scope.ENROLLED_IN_ASSIGNED: "Students in assigned courses",
    Scope.ENROLLED_COURSES:     "Enrolled courses only",
    Scope.ANY:                  "Allow (all)",
}

# Permission name -> (resource, operation) shown in the matrix.
PERMISSIONS = {
    "profile.read":           ("Student profile",  "View"),
    "profile.update_contact": ("Student profile",  "Update contact info (email, phone, address)"),
    "student.create":         ("Student profile",  "Create student record"),
    "student.update":         ("Student profile",  "Update student record (name, programme, status)"),
    "course.read":            ("Course",           "View"),
    "course.assign_lecturer": ("Course",           "Assign / remove lecturer"),
    "enrollment.read":        ("Enrollment",       "View (roster)"),
    "enrollment.manage":      ("Enrollment",       "Create / drop enrollment"),
    "grade.read":             ("Grade",            "View"),
    "grade.write":            ("Grade",            "Create / update"),
    "audit.read":             ("Audit log",        "View and search"),
    "audit.verify":           ("Audit log",        "Verify hash chain"),
    "policy.read":            ("Access policy",    "View roles, permissions, SoD rules"),
    "user.read":              ("User account",     "View accounts and their roles"),
    "user.create":            ("User account",     "Create account"),
    "user.disable":           ("User account",     "Disable / enable account"),
    "role.assign":            ("Role assignment",  "Assign role"),
    "role.revoke":            ("Role assignment",  "Remove role"),
}

# The grants. Anything missing here is denied.
GRANTS: dict[Role, dict[str, Scope]] = {
    Role.STUDENT: {
        "profile.read":           Scope.OWN,
        "profile.update_contact": Scope.OWN,
        "course.read":            Scope.ENROLLED_COURSES,
        "enrollment.read":        Scope.OWN,
        "grade.read":             Scope.OWN,
    },
    Role.LECTURER: {
        "profile.read":    Scope.ENROLLED_IN_ASSIGNED,     # limited columns: no birth date / address
        "course.read":     Scope.ASSIGNED_COURSE,
        "enrollment.read": Scope.ASSIGNED_COURSE,
        "grade.read":      Scope.ASSIGNED_COURSE,
        "grade.write":     Scope.ASSIGNED_COURSE,
    },
    Role.REGISTRAR: {
        "profile.read":           Scope.ANY,
        "student.create":         Scope.ANY,
        "student.update":         Scope.ANY,
        "course.read":            Scope.ANY,
        "course.assign_lecturer": Scope.ANY,
        "enrollment.read":        Scope.ANY,
        "enrollment.manage":      Scope.ANY,
        "grade.read":             Scope.ANY,
    },
    Role.AUDITOR: {
        "audit.read":   Scope.ANY,
        "audit.verify": Scope.ANY,
        "policy.read":  Scope.ANY,
        "user.read":    Scope.ANY,
    },
    Role.ADMIN: {
        "policy.read":  Scope.ANY,
        "user.read":    Scope.ANY,
        "user.create":  Scope.ANY,
        "user.disable": Scope.ANY,
        "role.assign":  Scope.ANY,
        "role.revoke":  Scope.ANY,
    },
}

# Extra conditions checked on top of the scope (enforced in code + tests).
CONDITIONS = {
    "grade.write":            "Lecturer is assigned to the course AND the student is enrolled in it; "
                              "grade is a number from 0 to 10; a lecturer can never grade themselves.",
    "profile.update_contact": "Only email, phone and address can change; other fields in the request are ignored.",
    "enrollment.manage":      "A user who is also a Lecturer cannot change enrollment of a course they teach.",
    "user.disable":           "An administrator cannot disable their own account.",
    "role.assign":            "An administrator cannot change their own roles; separation-of-duties pairs are refused.",
    "role.revoke":            "An administrator cannot change their own roles.",
    "profile.read":           "Lecturers see only student number, name and email.",
}

# Things the brief says must be impossible. Each one is denied by GRANTS
# already; listing them makes the intent explicit and gives tests a target.
EXPLICIT_DENIALS: list[tuple[Role, str, str]] = [
    (Role.STUDENT,   "grade.write",       "Students can never create or change grades."),
    (Role.STUDENT,   "enrollment.manage", "Students cannot enroll or drop themselves."),
    (Role.LECTURER,  "student.update",    "Lecturers cannot edit student records."),
    (Role.LECTURER,  "enrollment.manage", "Lecturers cannot change enrollment."),
    (Role.REGISTRAR, "grade.write",       "Registrars may view but not modify grades."),
    (Role.REGISTRAR, "audit.read",        "Audit data is for the Security Auditor."),
    (Role.AUDITOR,   "student.update",    "Auditors are read-only."),
    (Role.AUDITOR,   "grade.write",       "Auditors are read-only."),
    (Role.AUDITOR,   "role.assign",       "Auditors are read-only."),
    (Role.ADMIN,     "grade.read",        "Administrators get no academic access without another role."),
    (Role.ADMIN,     "grade.write",       "Administrators get no academic access without another role."),
    (Role.ADMIN,     "profile.read",      "Administrators get no academic access without another role."),
    (Role.ADMIN,     "audit.read",        "The people who are audited do not run the audit."),
]

# Static separation of duties: one user may never hold both roles.
SOD_CONFLICTS: list[tuple[Role, Role, str]] = [
    (Role.ADMIN, Role.AUDITOR,
     "The person who manages accounts and roles must not also audit those changes."),
]

# Nobody may change the audit log, whatever their roles. This is enforced in
# the database (no UPDATE/DELETE grant + trigger), not only in the app.
AUDIT_LOG_IMMUTABLE = True


def grants_for(roles: list[Role]) -> dict[str, set[Scope]]:
    """Union of the grants of all roles: permission -> allowed scopes."""
    result: dict[str, set[Scope]] = {}
    for role in roles:
        for permission, scope in GRANTS.get(role, {}).items():
            result.setdefault(permission, set()).add(scope)
    return result


def sod_violation(roles: list[Role]) -> str | None:
    """Return the reason if this set of roles breaks a separation-of-duties rule."""
    role_set = set(roles)
    for first, second, reason in SOD_CONFLICTS:
        if first in role_set and second in role_set:
            return reason
    return None
