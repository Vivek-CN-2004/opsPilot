-- Enable pgvector extension for vector similarity search (Phase 5+)
CREATE EXTENSION IF NOT EXISTS vector;

-- Create restricted read-only schema and role placeholder for SQL Assistant (Phase 8+)
CREATE SCHEMA IF NOT EXISTS analytics;

DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'opspilot_readonly') THEN
        CREATE ROLE opspilot_readonly WITH LOGIN PASSWORD 'change_me_readonly' NOSUPERUSER NOCREATEDB NOCREATEROLE;
    END IF;
END
$$;

REVOKE ALL ON SCHEMA public FROM opspilot_readonly;
GRANT USAGE ON SCHEMA analytics TO opspilot_readonly;
ALTER DEFAULT PRIVILEGES IN SCHEMA analytics GRANT SELECT ON TABLES TO opspilot_readonly;
