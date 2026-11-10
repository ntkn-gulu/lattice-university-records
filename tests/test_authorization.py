"""Authorization tests: role checks, record-level scope, separation of duties.

Mandatory: T06–T17. Own: T24, T26, T27, T33 and extra multi-role checks.
Every "rejected" test also checks that the data did NOT change and that the
refusal was written to the audit log.
"""
from conftest import db_value, enrollment_id_of, last_audit, observe, score_of, super_connect

AN, BINH, CHI, HA, KHOA = "523H0101", "523H0102", "523H0103", "523H0105", "521H0077"


# ---------- Student ----------

def test_t06_student_views_own_grade(as_user):
    an = as_user("stu.an")
    response = an.get(f"/students/{AN}/grades")
    assert response.status_code == 200
    grades = {c["code"]: c["score"] for c in response.get_json()["courses"]}
    assert grades["IS101"] == "8.50" and grades["DB201"] == "9.00"
    assert an.get("/me").status_code == 200
    observe(f"Own grades returned: {grades}")


def test_t07_student_cannot_open_another_students_record(as_user):
    an = as_user("stu.an")
    for path in (f"/students/{BINH}/grades", f"/students/{BINH}"):
        response = an.get(path)
        assert response.status_code == 404                 # same answer as "does not exist"
        entry = last_audit("RECORD_ACCESS_DENIED")
        assert entry["actor_username"] == "stu.an" and entry["target"] == f"student:{BINH}"
    assert an.get("/students/999H9999").status_code == 404  # unknown ID looks the same
    observe("Another student's record → 404, exactly like an unknown ID 999H9999; "
            f"RECORD_ACCESS_DENIED target student:{BINH}")


def test_t08_student_cannot_submit_a_grade_change(as_user):
    an = as_user("stu.an")
    response = an.post(f"/grades/{enrollment_id_of(AN, 'IS101')}", {"score": "10"})
    assert response.status_code == 403
    assert score_of(AN, "IS101") == "8.50"
    entry = last_audit("GRADE_UPDATE_DENIED")
    assert entry["actor_username"] == "stu.an" and entry["details"]["permission"] == "grade.write"
    observe(f"403; score in DB still {score_of(AN, 'IS101')}; denied permission grade.write logged")


def test_student_search_only_finds_self(as_user):
    rows = as_user("stu.an").get("/students").get_json()["students"]
    assert [r["student_number"] for r in rows] == [AN]


# ---------- Lecturer ----------

def test_t09_lecturer_views_assigned_course_roster(as_user):
    tuan = as_user("lec.tuan")
    response = tuan.get("/courses/IS101")
    assert response.status_code == 200
    roster = {r["student_number"]: r["score"] for r in response.get_json()["roster"]}
    assert roster[AN] == "8.50" and BINH in roster and CHI in roster
    assert tuan.get("/courses/SE301").status_code == 404   # not assigned to this course
    observe(f"IS101 roster: {len(roster)} students with scores; SE301 (not assigned) → 404")


def test_lecturer_sees_only_limited_student_fields(as_user):
    profile = as_user("lec.tuan").get(f"/students/{AN}").get_json()["profile"]
    assert set(profile) == {"student_number", "full_name", "email"}   # no birth date or address


def test_t10_lecturer_updates_grade_in_assigned_course(as_user):
    tuan = as_user("lec.tuan")
    response = tuan.post(f"/grades/{enrollment_id_of(AN, 'IS101')}", {"score": "9.5"})
    assert response.status_code == 200
    assert response.get_json()["event"] == "GRADE_UPDATED"
    assert score_of(AN, "IS101") == "9.50"
    entry = last_audit("GRADE_UPDATED")
    assert entry["actor_username"] == "lec.tuan"
    assert entry["details"]["old_score"] == "8.50" and entry["details"]["new_score"] == "9.50"
    observe("Score in DB 8.50 → 9.50; audit details old_score 8.50, new_score 9.50")


def test_t10_lecturer_creates_a_new_grade(as_user):
    tuan = as_user("lec.tuan")
    response = tuan.post(f"/grades/{enrollment_id_of(CHI, 'IS101')}", {"score": "7.25"})
    assert response.status_code == 200 and response.get_json()["event"] == "GRADE_CREATED"
    assert score_of(CHI, "IS101") == "7.25"
    assert last_audit("GRADE_CREATED")["details"]["old_score"] is None
    observe("New grade 7.25 saved for stu.chi; GRADE_CREATED with old_score = null")


def test_t11_lecturer_cannot_modify_grade_in_unassigned_course(as_user):
    mai = as_user("lec.mai")                               # teaches SE301 only
    response = mai.post(f"/grades/{enrollment_id_of(AN, 'IS101')}", {"score": "0"})
    assert response.status_code == 404
    assert score_of(AN, "IS101") == "8.50"
    entry = last_audit("GRADE_UPDATE_DENIED")
    assert entry["actor_username"] == "lec.mai"
    assert entry["details"]["reason"] == "course_not_assigned_or_missing"
    observe(f"404 (course not assigned); score in DB still {score_of(AN, 'IS101')}; "
            "reason course_not_assigned_or_missing")


def test_t24_lecturer_cannot_grade_a_student_who_is_not_enrolled(as_user):
    target = enrollment_id_of(BINH, "IS101")
    with super_connect() as conn:                          # Binh dropped IS101
        conn.execute("UPDATE lattice.enrollments SET status = 'dropped' WHERE id = %s", (target,))
    tuan = as_user("lec.tuan")
    response = tuan.post(f"/grades/{target}", {"score": "10"})
    assert response.status_code == 409
    assert score_of(BINH, "IS101") == "7.00"
    assert last_audit("GRADE_UPDATE_DENIED")["details"]["reason"] == "student_not_enrolled"
    assert tuan.post("/grades/99999999", {"score": "10"}).status_code == 404
    observe("Dropped student → 409, score still 7.00 (reason student_not_enrolled); unknown enrollment → 404")


# ---------- Registrar ----------

def test_t12_registrar_creates_enrollment(as_user):
    hoa = as_user("registrar.hoa")
    response = hoa.post("/enrollments", {"student_number": HA, "course_code": "IS101"})
    assert response.status_code == 201
    assert enrollment_id_of(HA, "IS101") is not None
    entry = last_audit("ENROLLMENT_CREATED")
    assert entry["actor_username"] == "registrar.hoa" and entry["details"]["course"] == "IS101"
    observe(f"201; enrollment id {enrollment_id_of(HA, 'IS101')} now exists for {HA} in IS101")


def test_t13_registrar_views_but_cannot_modify_grades(as_user):
    hoa = as_user("registrar.hoa")
    assert hoa.get(f"/students/{AN}/grades").status_code == 200
    response = hoa.post(f"/grades/{enrollment_id_of(AN, 'IS101')}", {"score": "10"})
    assert response.status_code == 403
    assert score_of(AN, "IS101") == "8.50"
    assert last_audit("GRADE_UPDATE_DENIED")["actor_username"] == "registrar.hoa"
    observe("Read grades → 200; change → 403; score in DB still 8.50")


def test_registrar_updates_student_record(as_user):
    hoa = as_user("registrar.hoa")
    response = hoa.post(f"/students/{AN}", {
        "full_name": "Nguyễn Văn An", "date_of_birth": "2005-03-14", "programme": "Data Science",
        "status": "active", "email": "an.nguyen@student.lattice.edu", "phone": "0901 234 101",
        "address": "12 Nguyen Hue, District 1, HCMC"})
    assert response.status_code == 200
    assert db_value("SELECT programme FROM lattice.students WHERE student_number = %s", (AN,)) == "Data Science"
    assert last_audit("STUDENT_UPDATED")["details"]["fields"] == ["programme"]


# ---------- Security Auditor ----------

def test_t14_auditor_reads_logs(as_user):
    response = as_user("auditor.minh").get("/audit")
    assert response.status_code == 200
    entries = response.get_json()["entries"]
    assert entries and {"occurred_at", "actor_username", "event_type", "target", "result",
                        "details"} <= set(entries[0])
    observe(f"{len(entries)} entries returned; each has occurred_at, actor_username, event_type, "
            "target, result, details")


def test_t15_auditor_cannot_modify_a_student_record(as_user):
    minh = as_user("auditor.minh")
    response = minh.post(f"/students/{AN}", {"full_name": "Changed", "programme": "X", "status": "active"})
    assert response.status_code == 403
    assert db_value("SELECT full_name FROM lattice.students WHERE student_number = %s", (AN,)) == "Nguyễn Văn An"
    entry = last_audit("ACCESS_DENIED")
    assert entry["actor_username"] == "auditor.minh" and entry["details"]["permission"] == "student.update"
    observe("403; full_name in DB still Nguyễn Văn An; ACCESS_DENIED for student.update")


def test_auditor_reads_access_policy_and_role_assignments(as_user):
    data = as_user("auditor.minh").get("/policy").get_json()
    assert {row["permission"] for row in data["matrix"]} >= {"grade.write", "role.assign"}
    assert any(r["path"] == "/grades/<int:enrollment_id>" for r in data["routes"])
    assert any(a["username"] == "dr.lan" and set(a["roles"]) == {"lecturer", "registrar"}
               for a in data["assignments"])


# ---------- System Administrator ----------

def test_t16_administrator_assigns_a_role(as_user):
    linh = as_user("admin.linh")
    response = linh.post("/users/stu.ha/roles", {"role": "lecturer"})
    assert response.status_code == 200
    assert db_value("""SELECT count(*) FROM lattice.user_roles ur JOIN lattice.users u ON u.id = ur.user_id
                       WHERE u.username = 'stu.ha' AND ur.role_code = 'lecturer'""") == 1
    entry = last_audit("ROLE_ASSIGNED")
    assert entry["actor_username"] == "admin.linh" and entry["target"] == "user:stu.ha"
    observe("user_roles now holds (stu.ha, lecturer); ROLE_ASSIGNED target user:stu.ha")


def test_t17_administrator_cannot_view_grades_without_another_role(as_user):
    linh = as_user("admin.linh")
    for path in (f"/students/{AN}/grades", f"/students/{AN}", "/courses/IS101", "/students"):
        assert linh.get(path).status_code == 403, path
    assert last_audit("ACCESS_DENIED")["actor_username"] == "admin.linh"
    observe("All 4 academic pages → 403 for an Administrator without another role")


def test_administrator_user_list_has_no_password_hashes(as_user):
    data = as_user("admin.linh").get("/users").get_json()
    assert len(data["users"]) == 14
    assert "password_hash" not in str(data) and "$argon2id$" not in str(data)


def test_administrator_creates_and_disables_a_user(as_user, app):
    linh = as_user("admin.linh")
    created = linh.post("/users", {"username": "new.staff", "display_name": "New Staff",
                                   "password": "a-long-demo-password"})
    assert created.status_code == 201
    assert last_audit("USER_CREATED")["target"] == "user:new.staff"
    assert db_value("SELECT password_hash FROM lattice.users WHERE username = 'new.staff'").startswith("$argon2id$")

    victim = as_user("stu.binh")                           # Binh is logged in …
    assert linh.post("/users/stu.binh/disable").status_code == 200
    assert last_audit("USER_DISABLED")["target"] == "user:stu.binh"
    assert victim.get("/me").status_code == 401            # … and is logged out at once


def test_t26_administrator_cannot_change_own_roles(as_user):
    linh = as_user("admin.linh")
    response = linh.post("/users/admin.linh/roles", {"role": "registrar"})
    assert response.status_code == 403
    assert db_value("SELECT count(*) FROM lattice.user_roles WHERE role_code = 'registrar'") == 2
    assert last_audit("ROLE_CHANGE_DENIED")["details"]["reason"] == "own_account"
    assert linh.post("/users/admin.linh/disable").status_code == 403
    observe("Own role change → 403, own disable → 403; registrar holders still 2; reason own_account")


def test_t27_separation_of_duties_admin_plus_auditor_is_refused(as_user):
    linh = as_user("admin.linh")
    response = linh.post("/users/auditor.minh/roles", {"role": "admin"})
    assert response.status_code == 409
    assert db_value("""SELECT count(*) FROM lattice.user_roles ur JOIN lattice.users u ON u.id = ur.user_id
                       WHERE u.username = 'auditor.minh'""") == 1
    assert last_audit("ROLE_CHANGE_DENIED")["details"]["reason"] == "separation_of_duties"
    observe("409; auditor.minh still has 1 role; reason separation_of_duties")


def test_non_admin_cannot_assign_roles(as_user):
    response = as_user("registrar.hoa").post("/users/stu.an/roles", {"role": "registrar"})
    assert response.status_code == 403
    assert last_audit("ROLE_CHANGE_DENIED")["actor_username"] == "registrar.hoa"


# ---------- T33: mass assignment ----------

def test_t33_student_can_change_only_contact_fields(as_user):
    an = as_user("stu.an")
    response = an.post("/me/contact", {
        "email": "an.new@student.lattice.edu", "phone": "0909 000 111", "address": "1 New Street",
        "student_number": "999H9999", "full_name": "Hacker", "status": "graduated", "user_id": 1})
    assert response.status_code == 200
    row = db_value("SELECT row_to_json(s) FROM lattice.students s WHERE student_number = %s", (AN,))
    assert row["email"] == "an.new@student.lattice.edu" and row["address"] == "1 New Street"
    assert row["full_name"] == "Nguyễn Văn An" and row["status"] == "active"
    assert last_audit("PROFILE_UPDATED")["details"]["fields"] == ["email", "phone", "address"]
    observe("Saved: email, phone, address. Ignored: student_number, full_name, status, user_id "
            "(name still Nguyễn Văn An, status active)")


# ---------- Users with several roles ----------

def test_registrar_lecturer_cannot_change_enrollment_of_own_course(as_user):
    lan = as_user("dr.lan")                                # Lecturer (WEB202) + Registrar
    refused = lan.post("/enrollments", {"student_number": CHI, "course_code": "WEB202"})
    assert refused.status_code == 403
    assert enrollment_id_of(CHI, "WEB202") is None
    assert last_audit("ACCESS_DENIED")["details"]["reason"] == "sod_teaches_course"
    allowed = lan.post("/enrollments", {"student_number": CHI, "course_code": "SE301"})
    assert allowed.status_code == 201


def test_student_lecturer_gets_union_of_rights_but_cannot_self_grade(as_user):
    khoa = as_user("ta.khoa")                              # Student + co-lecturer of IS101
    assert khoa.get(f"/students/{KHOA}/grades").status_code == 200       # own grades
    assert khoa.get("/courses/IS101").get_json()["roster"]               # roster of course he teaches
    assert khoa.get(f"/students/{BINH}/grades").status_code == 200       # Binh is in IS101
    assert khoa.get(f"/students/{HA}/grades").status_code == 404         # Ha is not

    with super_connect() as conn:                          # Khoa also enrolls in IS101
        conn.execute("""INSERT INTO lattice.enrollments (student_id, course_id)
                        SELECT s.id, c.id FROM lattice.students s, lattice.courses c
                        WHERE s.student_number = %s AND c.code = 'IS101'""", (KHOA,))
    response = khoa.post(f"/grades/{enrollment_id_of(KHOA, 'IS101')}", {"score": "10"})
    assert response.status_code == 403
    assert score_of(KHOA, "IS101") is None
    assert last_audit("GRADE_UPDATE_DENIED")["details"]["reason"] == "self_grading"
