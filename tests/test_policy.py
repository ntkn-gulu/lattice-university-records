"""The policy file must be consistent with itself and with the brief."""
from lattice.policy import (EXPLICIT_DENIALS, GRANTS, PERMISSIONS, Role, Scope,
                            grants_for, sod_violation)


def test_every_granted_permission_is_defined():
    for role, grants in GRANTS.items():
        for permission in grants:
            assert permission in PERMISSIONS, f"{role} uses unknown permission {permission}"


def test_explicit_denials_are_really_denied():
    for role, permission, _reason in EXPLICIT_DENIALS:
        assert permission not in GRANTS.get(role, {}), f"{role} must not have {permission}"


def test_admin_has_no_academic_permission():
    academic = ("profile.", "student.", "course.", "enrollment.", "grade.")
    assert not [p for p in GRANTS[Role.ADMIN] if p.startswith(academic)]


def test_auditor_is_read_only():
    read_only = {"audit.read", "audit.verify", "policy.read", "user.read"}
    assert set(GRANTS[Role.AUDITOR]) <= read_only


def test_only_lecturers_can_write_grades():
    writers = [role for role, grants in GRANTS.items() if "grade.write" in grants]
    assert writers == [Role.LECTURER]
    assert GRANTS[Role.LECTURER]["grade.write"] == Scope.ASSIGNED_COURSE


def test_student_scopes_are_limited_to_own_data():
    for permission, scope in GRANTS[Role.STUDENT].items():
        assert scope in (Scope.OWN, Scope.ENROLLED_COURSES), permission


def test_multiple_roles_give_the_union_of_grants():
    merged = grants_for([Role.STUDENT, Role.LECTURER])
    assert merged["grade.read"] == {Scope.OWN, Scope.ASSIGNED_COURSE}
    assert merged["grade.write"] == {Scope.ASSIGNED_COURSE}


def test_admin_plus_auditor_breaks_separation_of_duties():
    assert sod_violation([Role.ADMIN, Role.AUDITOR]) is not None
    assert sod_violation([Role.ADMIN, Role.LECTURER]) is None
