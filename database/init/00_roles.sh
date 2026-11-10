#!/bin/sh
# Creates the two database accounts used by Lattice.
#   urs_owner : owns the schema, used only to create tables (migrations)
#   urs_app   : the account the web app uses; gets only the rights it needs
# Passwords come from environment variables, so no secret is stored in git.
set -eu

psql -v ON_ERROR_STOP=1 \
     --username "$POSTGRES_USER" \
     --dbname "$POSTGRES_DB" \
     -v owner_pw="$URS_OWNER_PASSWORD" \
     -v app_pw="$URS_APP_PASSWORD" <<'SQL'
CREATE ROLE urs_owner LOGIN PASSWORD :'owner_pw' NOSUPERUSER NOCREATEDB NOCREATEROLE;
CREATE ROLE urs_app   LOGIN PASSWORD :'app_pw'   NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;

-- Nobody gets rights by default; each right is granted on purpose.
REVOKE ALL ON DATABASE :"DBNAME" FROM PUBLIC;
GRANT CONNECT ON DATABASE :"DBNAME" TO urs_owner, urs_app;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
SQL
