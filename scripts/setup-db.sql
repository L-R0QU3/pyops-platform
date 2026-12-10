-- Crea el usuario y las bases de datos de PyOps en PostgreSQL.
-- Antes de ejecutarlo, cambia 'cambia_esta_clave' por una contraseña propia
-- y usa la MISMA contraseña en DATABASE_URL (backend/.env).
--
-- Ejecutar:  psql -U postgres -f scripts/setup-db.sql
CREATE ROLE pyops LOGIN PASSWORD 'cambia_esta_clave';
CREATE DATABASE pyops OWNER pyops;
CREATE DATABASE pyops_test OWNER pyops;
