#!/bin/sh
set -eu
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" <<-EOSQL
  CREATE USER ztpg_core WITH PASSWORD '${PGPASS_ZTPG_CORE}';
  CREATE DATABASE ztpg_core OWNER ztpg_core;
  CREATE DATABASE ztpg_treasury OWNER ztpg_core;
  CREATE USER ztpg_keycloak WITH PASSWORD '${PGPASS_ZTPG_KEYCLOAK}';
  CREATE DATABASE ztpg_keycloak OWNER ztpg_keycloak;
  CREATE USER ztpg_litellm WITH PASSWORD '${PGPASS_ZTPG_LITELLM}';
  CREATE DATABASE ztpg_litellm OWNER ztpg_litellm;
  CREATE USER ztpg_mlflow WITH PASSWORD '${PGPASS_ZTPG_MLFLOW}';
  CREATE DATABASE ztpg_mlflow OWNER ztpg_mlflow;
  CREATE USER ztpg_infisical WITH PASSWORD '${PGPASS_ZTPG_INFISICAL}';
  CREATE DATABASE ztpg_infisical OWNER ztpg_infisical;
EOSQL
