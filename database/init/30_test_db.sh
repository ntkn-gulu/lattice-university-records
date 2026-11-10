#!/bin/sh
# Creates a second database, lattice_test, with the same schema and seed data.
# The pytest suite runs against it, so the demo database stays clean
# (audit rows cannot be deleted, by design).
set -eu

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
CREATE DATABASE lattice_test;
REVOKE ALL ON DATABASE lattice_test FROM PUBLIC;
GRANT CONNECT ON DATABASE lattice_test TO urs_owner, urs_app;
SQL

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname lattice_test <<'SQL'
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
SQL

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname lattice_test \
     -f /docker-entrypoint-initdb.d/10_schema.sql
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname lattice_test \
     -f /docker-entrypoint-initdb.d/20_seed.sql
