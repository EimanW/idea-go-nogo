#!/bin/sh
set -eu
psql -X -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
\getenv reader_password KB_READER_PASSWORD
\getenv writer_password KB_WRITER_PASSWORD
\getenv database_name POSTGRES_DB
CREATE ROLE kb_reader LOGIN PASSWORD :'reader_password';
CREATE ROLE kb_writer LOGIN PASSWORD :'writer_password';
CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;
CREATE SCHEMA kb AUTHORIZATION kb_writer;
GRANT CREATE ON DATABASE :"database_name" TO kb_writer;
GRANT USAGE ON SCHEMA kb TO kb_reader;
ALTER DEFAULT PRIVILEGES FOR ROLE kb_writer IN SCHEMA kb GRANT SELECT ON TABLES TO kb_reader;
SQL
