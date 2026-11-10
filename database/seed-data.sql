-- =====================================================================
-- Lattice — demo seed data
-- =====================================================================
-- Every demo account uses the password  Lattice#2026  (demo only).
-- Only Argon2id hashes are stored; each hash has its own random salt,
-- so equal passwords still give different hashes.
--
-- Accounts
--   admin.linh     System Administrator
--   auditor.minh   Security Auditor
--   registrar.hoa  Registrar
--   lec.tuan       Lecturer   (IS101, DB201)
--   lec.mai        Lecturer   (SE301)
--   dr.lan         Lecturer + Registrar        (multi-role; teaches WEB202)
--   ta.khoa        Student  + Lecturer         (multi-role; co-teaches IS101, studies DB201, SE301)
--   stu.an … stu.giang   Students
--   stu.old        Student, account DISABLED   (for test T03)
-- =====================================================================

SET ROLE urs_owner;
SET search_path = lattice;

BEGIN;

-- ---------- Roles ----------
INSERT INTO roles (code, label, description) VALUES
  ('student',   'Student',              'Views own profile, enrollment and grades; updates own contact info'),
  ('lecturer',  'Lecturer',             'Views students in assigned courses; creates and updates their grades'),
  ('registrar', 'Registrar',            'Creates and updates student records; manages enrollment; views grades'),
  ('auditor',   'Security Auditor',     'Reads audit logs and access-control configuration; read-only'),
  ('admin',     'System Administrator', 'Manages accounts and role assignment; no academic access');

-- ---------- Users ----------
INSERT INTO users (username, display_name, password_hash, is_disabled) VALUES
  ('admin.linh',    'Phạm Thùy Linh',    '$argon2id$v=19$m=65536,t=3,p=4$HCYr0l9MNPQzV11zGCsczw$C2h9VApuuaHr71gbjjcfGVZRZ4ODCJ8xTItcT7fgI4Q', false),
  ('auditor.minh',  'Võ Quang Minh',     '$argon2id$v=19$m=65536,t=3,p=4$nWhVC1yQf3MMNN+VqzbSew$OX3+TyVstIaVOJA/NT/KuJRsru30bKq3b/rYWH5sXpI', false),
  ('registrar.hoa', 'Lê Thị Hoa',        '$argon2id$v=19$m=65536,t=3,p=4$WJ09Oow/Cw5C9V1j7OKyIQ$u6dXAZdmo8j+Nv/rBYDMloRSwyY8e/p16nAc6EQK2nE', false),
  ('lec.tuan',      'Dr. Trần Minh Tuấn', '$argon2id$v=19$m=65536,t=3,p=4$i/+/hj5Z5qkI6cWJ5nR+8g$pJYFsH49hJ7ZkdpN/6CZoceKIp6zqWB+m1Q+r7Lc66M', false),
  ('lec.mai',       'Dr. Nguyễn Ngọc Mai', '$argon2id$v=19$m=65536,t=3,p=4$8TpqQuok1AH7vvkbz94K6A$luO/qvgFGqEnzHnQgapHKmy3Z5xyciuoAl6jNNxUgS4', false),
  ('dr.lan',        'Dr. Đặng Thu Lan',  '$argon2id$v=19$m=65536,t=3,p=4$SEIP+/869HboKLQgHXU+WQ$ngi9FFOiEXyIDS6Jm9T3Ys6ZSB4/4GG7K26orEVvAEA', false),
  ('ta.khoa',       'Hồ Đăng Khoa',      '$argon2id$v=19$m=65536,t=3,p=4$Vo7lwwMywEdjvDeds8fkNw$DAj7LoBLdjpmlWhyAM82dpWk4ORVidoDFv29GE1Xnns', false),
  ('stu.an',        'Nguyễn Văn An',     '$argon2id$v=19$m=65536,t=3,p=4$+TsUGFf25t08lUs6XJ/8ww$u3wKCnbpgmHsjy/9LesVBobw/TABdn1T5Snu453Y0RM', false),
  ('stu.binh',      'Trần Thị Bình',     '$argon2id$v=19$m=65536,t=3,p=4$Q/l2D+728M4qqPdcLE11Zg$/Ay5HIwVEq+IQa7I9UtJzyLjxhg2BETZKKMNKzfQ1U0', false),
  ('stu.chi',       'Lê Minh Chi',       '$argon2id$v=19$m=65536,t=3,p=4$8H73tewB7WfjdUm7tZUB/w$7CCUYpZBCLMuK1Q8berkXY0KvAfRAtjQ1AB00T5rNAs', false),
  ('stu.dung',      'Phạm Quốc Dũng',    '$argon2id$v=19$m=65536,t=3,p=4$r2JD+N/8O56CweXagABjSw$XXzEZvzFQrGIN0O+RTo2lnSUMYz1Kwgia/bVwLOvYco', false),
  ('stu.ha',        'Đỗ Thu Hà',         '$argon2id$v=19$m=65536,t=3,p=4$BGtMtF1t0g3M2V/P13uQbQ$JFha8ZY9I3/rK+bsL7AFrn0kr/VX+Ps42gvPjtarnDI', false),
  ('stu.giang',     'Bùi Hương Giang',   '$argon2id$v=19$m=65536,t=3,p=4$7ccS8+/61fABsTQ/7RqGrQ$20u8A4RIrVwrkbD9Kvzp+IeFDFfJOvfxS6cy8ay/NnY', false),
  ('stu.old',       'Ngô Văn Cường',     '$argon2id$v=19$m=65536,t=3,p=4$hn84vBZ4IpmjSf9yRLUFEg$1elM9O0UJowwZcPyrq4hixIidavcAOf2aN4iEj6OTRw', true);

-- ---------- Role assignments ----------
INSERT INTO user_roles (user_id, role_code)
SELECT u.id, r.role_code
FROM (VALUES
  ('admin.linh',    'admin'),
  ('auditor.minh',  'auditor'),
  ('registrar.hoa', 'registrar'),
  ('lec.tuan',      'lecturer'),
  ('lec.mai',       'lecturer'),
  ('dr.lan',        'lecturer'),
  ('dr.lan',        'registrar'),
  ('ta.khoa',       'student'),
  ('ta.khoa',       'lecturer'),
  ('stu.an',        'student'),
  ('stu.binh',      'student'),
  ('stu.chi',       'student'),
  ('stu.dung',      'student'),
  ('stu.ha',        'student'),
  ('stu.giang',     'student'),
  ('stu.old',       'student')
) AS r(username, role_code)
JOIN users u ON u.username = r.username;

-- ---------- Student records ----------
INSERT INTO students (user_id, student_number, full_name, date_of_birth, programme, status, email, phone, address)
SELECT u.id, s.student_number, u.display_name, s.dob::date, s.programme, s.status, s.email, s.phone, s.address
FROM (VALUES
  ('stu.an',    '523H0101', '2005-03-14', 'Computer Science',     'active',    'an.nguyen@student.lattice.edu',   '0901 234 101', '12 Nguyen Hue, District 1, HCMC'),
  ('stu.binh',  '523H0102', '2005-07-02', 'Software Engineering', 'active',    'binh.tran@student.lattice.edu',   '0901 234 102', '45 Le Loi, District 3, HCMC'),
  ('stu.chi',   '523H0103', '2005-11-21', 'Information Security', 'active',    'chi.le@student.lattice.edu',      '0901 234 103', '8 Tran Hung Dao, District 5, HCMC'),
  ('stu.dung',  '523H0104', '2004-12-30', 'Computer Science',     'active',    'dung.pham@student.lattice.edu',   '0901 234 104', '77 Nguyen Trai, District 1, HCMC'),
  ('stu.ha',    '523H0105', '2005-05-09', 'Software Engineering', 'active',    'ha.do@student.lattice.edu',       '0901 234 105', '3 Vo Van Tan, District 3, HCMC'),
  ('stu.giang', '523H0106', '2005-09-17', 'Information Security', 'active',    'giang.bui@student.lattice.edu',   '0901 234 106', '20 Pasteur, District 1, HCMC'),
  ('ta.khoa',   '521H0077', '2003-02-11', 'Information Security', 'active',    'khoa.ho@student.lattice.edu',     '0901 234 077', '15 Hai Ba Trung, District 1, HCMC'),
  ('stu.old',   '519H0042', '2001-06-25', 'Computer Science',     'graduated', 'cuong.ngo@student.lattice.edu',   '0901 234 042', '9 Ly Tu Trong, District 1, HCMC')
) AS s(username, student_number, dob, programme, status, email, phone, address)
JOIN users u ON u.username = s.username;

-- ---------- Courses ----------
INSERT INTO courses (code, title, credits, term) VALUES
  ('IS101',  'Information Security', 3, 'Semester 1, 2026–2027'),
  ('DB201',  'Database Systems',     3, 'Semester 1, 2026–2027'),
  ('WEB202', 'Web Programming',      3, 'Semester 1, 2026–2027'),
  ('SE301',  'Software Engineering', 4, 'Semester 1, 2026–2027');

-- ---------- Lecturer assignments ----------
INSERT INTO course_assignments (course_id, lecturer_id)
SELECT c.id, u.id
FROM (VALUES
  ('IS101',  'lec.tuan'),
  ('IS101',  'ta.khoa'),
  ('DB201',  'lec.tuan'),
  ('WEB202', 'dr.lan'),
  ('SE301',  'lec.mai')
) AS a(course_code, username)
JOIN courses c ON c.code = a.course_code
JOIN users   u ON u.username = a.username;

-- ---------- Enrollment ----------
INSERT INTO enrollments (student_id, course_id)
SELECT s.id, c.id
FROM (VALUES
  ('523H0101', 'IS101'), ('523H0101', 'DB201'), ('523H0101', 'WEB202'),
  ('523H0102', 'IS101'), ('523H0102', 'SE301'),
  ('523H0103', 'IS101'), ('523H0103', 'DB201'),
  ('523H0104', 'DB201'), ('523H0104', 'WEB202'), ('523H0104', 'SE301'),
  ('523H0105', 'WEB202'), ('523H0105', 'SE301'),
  ('523H0106', 'IS101'), ('523H0106', 'SE301'),
  ('521H0077', 'DB201'), ('521H0077', 'SE301')
) AS e(student_number, course_code)
JOIN students s ON s.student_number = e.student_number
JOIN courses  c ON c.code = e.course_code;

-- ---------- Grades (written by the assigned lecturer; the trigger checks it) ----------
INSERT INTO grades (enrollment_id, score, created_by, updated_by)
SELECT e.id, g.score, u.id, u.id
FROM (VALUES
  ('523H0101', 'IS101',  8.50, 'lec.tuan'),
  ('523H0102', 'IS101',  7.00, 'lec.tuan'),
  ('523H0101', 'DB201',  9.00, 'lec.tuan'),
  ('523H0103', 'DB201',  6.50, 'lec.tuan'),
  ('523H0104', 'WEB202', 8.00, 'dr.lan'),
  ('523H0102', 'SE301',  7.50, 'lec.mai'),
  ('521H0077', 'SE301',  8.75, 'lec.mai')
) AS g(student_number, course_code, score, lecturer)
JOIN students    s ON s.student_number = g.student_number
JOIN courses     c ON c.code = g.course_code
JOIN enrollments e ON e.student_id = s.id AND e.course_id = c.id
JOIN users       u ON u.username = g.lecturer;

-- ---------- First audit entry (starts the hash chain) ----------
INSERT INTO audit_log (actor_user_id, actor_username, event_type, target, result, details)
VALUES (NULL, 'system', 'SYSTEM_INIT', 'database', 'SUCCESS',
        jsonb_build_object('users', (SELECT count(*) FROM users),
                           'courses', (SELECT count(*) FROM courses),
                           'enrollments', (SELECT count(*) FROM enrollments)));

COMMIT;

RESET search_path;
RESET ROLE;
