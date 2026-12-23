#!/bin/bash
# VETA · arranque de la base (ADR-025). Corre una sola vez, al crear el volumen pgdata,
# después del script de la imagen de PostGIS (10_postgis.sh).
#
# - Extensiones postgis y pgcrypto en template1: así la base de pruebas que crea pytest las hereda.
# - Roles: veta_owner (dueño de esquemas y tablas; corre las migraciones)
#          veta_app   (la aplicación; sin BYPASSRLS, sin ser dueño de nada: la seguridad por fila le aplica)
# - Los seis esquemas, sus permisos y los privilegios por defecto para veta_app los crea la migración
#   inicial de plataforma, para que existan igual en la base veta y en la base de pruebas.
# - El permiso de modificar o borrar operacion.bitacora se le quita a veta_app en su migración.
set -euo pipefail

: "${VETA_OWNER_PASSWORD:?Falta VETA_OWNER_PASSWORD en el .env}"
: "${VETA_APP_PASSWORD:?Falta VETA_APP_PASSWORD en el .env}"

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname template1 <<'SQL'
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS pgcrypto;
SQL

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres \
     -v owner_pw="$VETA_OWNER_PASSWORD" -v app_pw="$VETA_APP_PASSWORD" <<'SQL'
CREATE ROLE veta_owner LOGIN CREATEDB NOSUPERUSER NOCREATEROLE NOBYPASSRLS PASSWORD :'owner_pw';
CREATE ROLE veta_app   LOGIN NOCREATEDB NOSUPERUSER NOCREATEROLE NOBYPASSRLS PASSWORD :'app_pw';
ALTER DATABASE veta OWNER TO veta_owner;
-- veta_app se conecta pero no crea objetos.
GRANT CONNECT ON DATABASE veta TO veta_app;
SQL

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname veta <<'SQL'
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS pgcrypto;
-- La imagen de PostGIS instala también el geocodificador TIGER (direcciones de EUA), topología y
-- fuzzystrmatch. VETA no los usa: se retiran (decisión del 2 nov 2026).
DROP EXTENSION IF EXISTS postgis_tiger_geocoder CASCADE;
DROP EXTENSION IF EXISTS postgis_topology CASCADE;
DROP EXTENSION IF EXISTS fuzzystrmatch CASCADE;
DROP SCHEMA IF EXISTS tiger, tiger_data, topology CASCADE;
ALTER SCHEMA public OWNER TO veta_owner;
GRANT USAGE ON SCHEMA public TO veta_app;
SQL
