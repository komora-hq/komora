#!/bin/bash
# Runs once, when PostgreSQL first starts. Komora and Keycloak cannot read each other's data.
set -eu
psql -v ON_ERROR_STOP=1 -v komora="$KOMORA_DB_PASSWORD" -v keycloak="$KEYCLOAK_DB_PASSWORD" <<'SQL'
CREATE ROLE komora LOGIN PASSWORD :'komora';
CREATE DATABASE komora OWNER komora;
REVOKE CONNECT ON DATABASE komora FROM PUBLIC;
CREATE ROLE keycloak LOGIN PASSWORD :'keycloak';
CREATE DATABASE keycloak OWNER keycloak;
REVOKE CONNECT ON DATABASE keycloak FROM PUBLIC;
\connect komora
-- For search by meaning. Only a superuser can add it, so it cannot wait for a migration.
CREATE EXTENSION vector;
SQL
