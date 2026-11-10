-- =====================================================================
-- Lattice — University Records System: database schema (PostgreSQL 17)
-- =====================================================================
-- Runs once as the container superuser. The superuser only creates the
-- schema and hands it to urs_owner; every object below is created AS
-- urs_owner, so urs_owner never needs the right to create schemas.
--
-- Defence in depth: the most important rules are enforced here as well as
-- in the application, so a bug in the app cannot break them:
--   * password_hash must be an Argon2id hash        (no plaintext, T05)
--   * nobody can grant a role to themselves         (T26)
--   * Administrator + Auditor on one user is refused (SoD, T27)
--   * only an assigned lecturer can write a grade, never for themselves (T11, T24)
--   * the audit log is append-only and hash-chained (T29, T30)
--   * urs_app gets only the rights it needs, column by column (least privilege)
-- =====================================================================

CREATE SCHEMA IF NOT EXISTS lattice AUTHORIZATION urs_owner;

SET ROLE urs_owner;
SET search_path = lattice;

-- Functions are private unless granted on purpose.
ALTER DEFAULT PRIVILEGES IN SCHEMA lattice REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;

-- ---------------------------------------------------------------------
-- Identity: users, roles, user_roles, sessions
-- ---------------------------------------------------------------------
CREATE TABLE users (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    username       text        NOT NULL UNIQUE
                   CHECK (username ~ '^[a-z0-9._-]{3,32}$'),
    display_name   text        NOT NULL CHECK (length(display_name) BETWEEN 1 AND 100),
    password_hash  text        NOT NULL
                   CHECK (password_hash LIKE '$argon2id$%'),   -- plaintext can never be stored
    is_disabled    boolean     NOT NULL DEFAULT false,
    failed_logins  integer     NOT NULL DEFAULT 0 CHECK (failed_logins >= 0),
    locked_until   timestamptz,
    created_at     timestamptz NOT NULL DEFAULT now(),
    created_by     bigint      REFERENCES users(id),
    updated_at     timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE roles (
    code         text PRIMARY KEY
                 CHECK (code IN ('student', 'lecturer', 'registrar', 'auditor', 'admin')),
    label        text NOT NULL,
    description  text NOT NULL
);

CREATE TABLE user_roles (
    user_id     bigint      NOT NULL REFERENCES users(id),
    role_code   text        NOT NULL REFERENCES roles(code),
    granted_by  bigint      REFERENCES users(id),               -- NULL = created by the seed script
    granted_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, role_code),
    CONSTRAINT no_self_grant CHECK (granted_by IS NULL OR granted_by <> user_id)
);

CREATE TABLE sessions (
    token_hash    bytea       PRIMARY KEY CHECK (length(token_hash) = 32),  -- SHA-256 of the cookie value
    user_id       bigint      NOT NULL REFERENCES users(id),
    csrf_token    text        NOT NULL CHECK (length(csrf_token) >= 32),
    created_at    timestamptz NOT NULL DEFAULT now(),
    last_seen_at  timestamptz NOT NULL DEFAULT now(),
    expires_at    timestamptz NOT NULL
);
CREATE INDEX sessions_user_idx ON sessions(user_id);

-- ---------------------------------------------------------------------
-- Academic records
-- ---------------------------------------------------------------------
CREATE TABLE students (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id         bigint      UNIQUE REFERENCES users(id),    -- the login that owns this record
    student_number  text        NOT NULL UNIQUE CHECK (student_number ~ '^[0-9]{3}H[0-9]{4}$'),
    full_name       text        NOT NULL CHECK (length(full_name) BETWEEN 1 AND 100),
    date_of_birth   date        CHECK (date_of_birth BETWEEN DATE '1950-01-01' AND DATE '2015-12-31'),
    programme       text        NOT NULL CHECK (length(programme) BETWEEN 1 AND 100),
    status          text        NOT NULL DEFAULT 'active'
                    CHECK (status IN ('active', 'suspended', 'graduated')),
    email           text        CHECK (email ~ '^[^@\s]{1,64}@[^@\s]{1,190}\.[a-z]{2,}$'),
    phone           text        CHECK (phone ~ '^[0-9+() -]{6,20}$'),
    address         text        CHECK (length(address) <= 200),
    updated_at      timestamptz NOT NULL DEFAULT now(),
    updated_by      bigint      REFERENCES users(id)
);

CREATE TABLE courses (
    id       bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code     text    NOT NULL UNIQUE CHECK (code ~ '^[A-Z]{2,5}[0-9]{3}$'),
    title    text    NOT NULL CHECK (length(title) BETWEEN 1 AND 120),
    credits  integer NOT NULL CHECK (credits BETWEEN 1 AND 10),
    term     text    NOT NULL CHECK (length(term) BETWEEN 1 AND 30)
);

CREATE TABLE course_assignments (
    course_id    bigint      NOT NULL REFERENCES courses(id),
    lecturer_id  bigint      NOT NULL REFERENCES users(id),
    assigned_by  bigint      REFERENCES users(id),
    assigned_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (course_id, lecturer_id)
);
CREATE INDEX course_assignments_lecturer_idx ON course_assignments(lecturer_id);

CREATE TABLE enrollments (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    student_id  bigint      NOT NULL REFERENCES students(id),
    course_id   bigint      NOT NULL REFERENCES courses(id),
    status      text        NOT NULL DEFAULT 'enrolled' CHECK (status IN ('enrolled', 'dropped')),
    created_by  bigint      REFERENCES users(id),
    created_at  timestamptz NOT NULL DEFAULT now(),
    updated_at  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (student_id, course_id)
);
CREATE INDEX enrollments_course_idx ON enrollments(course_id);

CREATE TABLE grades (
    enrollment_id  bigint        PRIMARY KEY REFERENCES enrollments(id),
    score          numeric(4, 2) NOT NULL CHECK (score BETWEEN 0 AND 10),
    created_by     bigint        NOT NULL REFERENCES users(id),
    created_at     timestamptz   NOT NULL DEFAULT now(),
    updated_by     bigint        NOT NULL REFERENCES users(id),
    updated_at     timestamptz   NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------
-- Security audit log (append-only, hash-chained)
-- ---------------------------------------------------------------------
CREATE TABLE audit_log (
    id              bigint      PRIMARY KEY,                     -- set by the trigger, in chain order
    occurred_at     timestamptz NOT NULL,                        -- set by the trigger (server clock)
    actor_user_id   bigint,                                      -- NULL for anonymous (failed login)
    actor_username  text        CHECK (length(actor_username) <= 64),
    event_type      text        NOT NULL CHECK (event_type ~ '^[A-Z_]{3,40}$'),
    target          text        CHECK (length(target) <= 200),
    result          text        NOT NULL CHECK (result IN ('SUCCESS', 'DENIED', 'FAILURE')),
    details         jsonb       NOT NULL DEFAULT '{}'::jsonb,
    request_id      text        CHECK (length(request_id) <= 32),
    prev_hash       bytea       NOT NULL CHECK (length(prev_hash) = 32),
    row_hash        bytea       NOT NULL CHECK (length(row_hash) = 32)
);
CREATE SEQUENCE audit_log_id_seq OWNED BY audit_log.id;
CREATE INDEX audit_log_time_idx  ON audit_log(occurred_at);
CREATE INDEX audit_log_event_idx ON audit_log(event_type);

-- ---------------------------------------------------------------------
-- Functions and triggers
-- ---------------------------------------------------------------------

-- SHA-256 over a fixed text form of one audit row.
CREATE FUNCTION audit_row_digest(p_id bigint, p_at timestamptz, p_actor_id bigint, p_actor text,
                                 p_event text, p_target text, p_result text, p_details jsonb,
                                 p_request text, p_prev bytea)
RETURNS bytea
LANGUAGE sql STABLE
AS $$
    SELECT sha256(convert_to(concat_ws('|',
        p_id::text,
        to_char(p_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
        coalesce(p_actor_id::text, '-'),
        coalesce(p_actor, '-'),
        p_event,
        coalesce(p_target, '-'),
        p_result,
        p_details::text,
        coalesce(p_request, '-'),
        encode(p_prev, 'hex')), 'UTF8'));
$$;

-- Before each insert: take the chain lock, then set id, time and hashes.
-- The app cannot choose the time or fake the chain.
CREATE FUNCTION audit_log_chain() RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    v_prev bytea;
BEGIN
    PERFORM pg_advisory_xact_lock(hashtext('lattice.audit_log'));   -- one writer at a time
    SELECT row_hash INTO v_prev FROM lattice.audit_log ORDER BY id DESC LIMIT 1;

    NEW.id          := nextval('lattice.audit_log_id_seq');
    NEW.occurred_at := clock_timestamp();
    NEW.prev_hash   := coalesce(v_prev, decode(repeat('00', 32), 'hex'));
    NEW.row_hash    := lattice.audit_row_digest(NEW.id, NEW.occurred_at, NEW.actor_user_id,
                                                NEW.actor_username, NEW.event_type, NEW.target,
                                                NEW.result, NEW.details, NEW.request_id,
                                                NEW.prev_hash);
    RETURN NEW;
END;
$$;

CREATE TRIGGER audit_log_chain_trg
    BEFORE INSERT ON audit_log
    FOR EACH ROW EXECUTE FUNCTION audit_log_chain();

-- Any UPDATE, DELETE or TRUNCATE on the audit log is refused.
CREATE FUNCTION audit_log_block_change() RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'audit_log is append-only (% refused)', TG_OP
        USING ERRCODE = 'insufficient_privilege';
END;
$$;

CREATE TRIGGER audit_log_no_update_delete
    BEFORE UPDATE OR DELETE ON audit_log
    FOR EACH ROW EXECUTE FUNCTION audit_log_block_change();

CREATE TRIGGER audit_log_no_truncate
    BEFORE TRUNCATE ON audit_log
    FOR EACH STATEMENT EXECUTE FUNCTION audit_log_block_change();

-- Recompute the whole chain. Returns one row per log entry; ok = false marks
-- a row that was changed, removed or inserted out of order.
CREATE FUNCTION audit_verify()
RETURNS TABLE (id bigint, ok boolean, reason text)
LANGUAGE plpgsql STABLE
AS $$
DECLARE
    r          record;
    v_expected bytea := decode(repeat('00', 32), 'hex');
BEGIN
    FOR r IN SELECT * FROM lattice.audit_log a ORDER BY a.id LOOP
        id := r.id;
        IF r.prev_hash <> v_expected THEN
            ok := false; reason := 'link to previous row is broken';
        ELSIF r.row_hash <> lattice.audit_row_digest(r.id, r.occurred_at, r.actor_user_id,
                                                     r.actor_username, r.event_type, r.target,
                                                     r.result, r.details, r.request_id,
                                                     r.prev_hash) THEN
            ok := false; reason := 'row content does not match its hash';
        ELSE
            ok := true; reason := NULL;
        END IF;
        v_expected := r.row_hash;
        RETURN NEXT;
    END LOOP;
END;
$$;

-- Separation of duties: one user can never hold both Administrator and Auditor.
CREATE FUNCTION user_roles_check_sod() RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM lattice.user_roles ur
        WHERE ur.user_id = NEW.user_id
          AND ((NEW.role_code = 'admin'   AND ur.role_code = 'auditor')
            OR (NEW.role_code = 'auditor' AND ur.role_code = 'admin'))
    ) THEN
        RAISE EXCEPTION 'separation of duties: admin and auditor cannot be combined'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER user_roles_sod
    BEFORE INSERT OR UPDATE ON user_roles
    FOR EACH ROW EXECUTE FUNCTION user_roles_check_sod();

-- Grade writers: must be an assigned lecturer of the course, the enrollment
-- must be active, and nobody can grade their own enrollment.
CREATE FUNCTION grades_check_writer() RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    v_course_id       bigint;
    v_student_user_id bigint;
    v_status          text;
BEGIN
    SELECT e.course_id, s.user_id, e.status
      INTO v_course_id, v_student_user_id, v_status
      FROM lattice.enrollments e
      JOIN lattice.students s ON s.id = e.student_id
     WHERE e.id = NEW.enrollment_id;

    IF v_status IS DISTINCT FROM 'enrolled' THEN
        RAISE EXCEPTION 'grade refused: enrollment is not active' USING ERRCODE = 'check_violation';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM lattice.course_assignments ca
                    WHERE ca.course_id = v_course_id AND ca.lecturer_id = NEW.updated_by) THEN
        RAISE EXCEPTION 'grade refused: writer is not assigned to this course' USING ERRCODE = 'insufficient_privilege';
    END IF;
    IF v_student_user_id = NEW.updated_by THEN
        RAISE EXCEPTION 'grade refused: self-grading is not allowed' USING ERRCODE = 'insufficient_privilege';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER grades_writer_check
    BEFORE INSERT OR UPDATE ON grades
    FOR EACH ROW EXECUTE FUNCTION grades_check_writer();

-- ---------------------------------------------------------------------
-- Least privilege for the application account urs_app
-- (no DDL, no TRUNCATE, no DELETE on records, column-level UPDATE)
-- ---------------------------------------------------------------------
GRANT USAGE ON SCHEMA lattice TO urs_app;

GRANT SELECT, INSERT ON users TO urs_app;
GRANT UPDATE (display_name, password_hash, is_disabled, failed_logins, locked_until, updated_at)
      ON users TO urs_app;                                    -- username and id never change

GRANT SELECT ON roles TO urs_app;
GRANT SELECT, INSERT, DELETE ON user_roles TO urs_app;        -- DELETE = remove a role

GRANT SELECT, INSERT, DELETE ON sessions TO urs_app;          -- DELETE = logout / expiry
GRANT UPDATE (last_seen_at, expires_at) ON sessions TO urs_app;

GRANT SELECT, INSERT ON students TO urs_app;
GRANT UPDATE (user_id, full_name, date_of_birth, programme, status, email, phone, address,
              updated_at, updated_by) ON students TO urs_app;

GRANT SELECT ON courses TO urs_app;                           -- course catalogue is read-only for the app
GRANT SELECT, INSERT, DELETE ON course_assignments TO urs_app;

GRANT SELECT, INSERT ON enrollments TO urs_app;
GRANT UPDATE (status, updated_at) ON enrollments TO urs_app;  -- "drop" is a status change, not a delete

GRANT SELECT, INSERT ON grades TO urs_app;
GRANT UPDATE (score, updated_by, updated_at) ON grades TO urs_app;

GRANT SELECT, INSERT ON audit_log TO urs_app;                 -- never UPDATE / DELETE / TRUNCATE
GRANT USAGE ON SEQUENCE audit_log_id_seq TO urs_app;

GRANT EXECUTE ON FUNCTION audit_verify() TO urs_app;
GRANT EXECUTE ON FUNCTION audit_row_digest(bigint, timestamptz, bigint, text, text, text, text,
                                           jsonb, text, bytea) TO urs_app;

RESET search_path;
RESET ROLE;
