-- Creates the two database roles used by the IPA platform (ADR 0003).
--
--   ipa_owner : owns the schema objects; used ONLY for migrations and maintenance commands.
--   ipa_app   : runtime role for the web application. Not superuser, cannot bypass RLS,
--               does not own tables, cannot create databases or roles.
--
-- Run as a superuser (local/Docker) with psql, passing passwords as variables so they never
-- appear in this file or in shell history:
--
--   psql -v owner_password="$OWNER_PW" -v app_password="$APP_PW" -v dbname=ipa -f db/bootstrap-roles.sql
--
-- For Supabase see docs/operations/supabase-setup.md (slightly different, no superuser).

\set ON_ERROR_STOP on

SELECT format('CREATE ROLE ipa_owner LOGIN CREATEDB NOSUPERUSER NOCREATEROLE PASSWORD %L', :'owner_password')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'ipa_owner') \gexec

SELECT format('CREATE ROLE ipa_app LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE PASSWORD %L', :'app_password')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'ipa_app') \gexec

-- Keep attributes correct even if the roles already existed.
ALTER ROLE ipa_app NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
ALTER ROLE ipa_app SET statement_timeout = '30s';
ALTER ROLE ipa_app SET idle_in_transaction_session_timeout = '60s';

-- The owner may switch to ipa_app (used by the test-suite to run requests under RLS).
GRANT ipa_app TO ipa_owner;

SELECT format('CREATE DATABASE %I OWNER ipa_owner ENCODING ''UTF8''', :'dbname')
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = :'dbname') \gexec

\connect :dbname
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO ipa_app;
