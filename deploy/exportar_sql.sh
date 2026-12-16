#!/usr/bin/env bash
# Exporta la base de datos de SimGest a un archivo .sql con pg_dump.
#
# Uso (desde la raíz del proyecto, donde está el .env):
#   bash deploy/exportar_sql.sh                 # ENTREGA: estructura + datos de referencia (sin usuarios ni solicitudes)
#   bash deploy/exportar_sql.sh --completo      # RESPALDO: estructura + TODOS los datos (incluye usuarios y contraseñas hasheadas)
#   bash deploy/exportar_sql.sh -o otra/ruta.sql
#
# Lee DB_NAME, DB_USER, DB_PASSWORD, DB_HOST y DB_PORT del archivo .env.
# Salida por defecto: SimGest-DB/SimGest_DER_PostgreSQL.sql
#
# Modo entrega: estructura completa + datos de las tablas de referencia
# (rol, categoria, habilidad, escuela, tarifa_modalidad) + django_migrations.
# Para restaurar en una base vacía:
#   psql -U <usuario> -d simgest -f SimGest-DB/SimGest_DER_PostgreSQL.sql
#   python manage.py migrate
set -euo pipefail

COMPLETO=0
SALIDA="SimGest-DB/SimGest_DER_PostgreSQL.sql"
while [ $# -gt 0 ]; do
  case "$1" in
    --completo) COMPLETO=1 ;;
    -o|--salida) SALIDA="${2:?Falta la ruta de salida}"; shift ;;
    -h|--help) sed -n '2,16p' "$0"; exit 0 ;;
    *) echo "Opción desconocida: $1"; exit 1 ;;
  esac
  shift
done

[ -f .env ] || { echo "No se encontró .env. Corra el script desde la raíz del proyecto."; exit 1; }
command -v pg_dump >/dev/null || { echo "pg_dump no está instalado (sudo apt install postgresql-client)."; exit 1; }

leer() { grep -E "^$1=" .env | head -1 | cut -d= -f2- | sed -e 's/^["'\'']//' -e 's/["'\'']$//' | tr -d '\r'; }
export PGPASSWORD="$(leer DB_PASSWORD)"
DB_NAME="$(leer DB_NAME)"; DB_USER="$(leer DB_USER)"
DB_HOST="$(leer DB_HOST)"; DB_HOST="${DB_HOST:-localhost}"
DB_PORT="$(leer DB_PORT)"; DB_PORT="${DB_PORT:-5432}"
CON=(-h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER")
REF=(rol categoria habilidad escuela tarifa_modalidad)

mkdir -p "$(dirname "$SALIDA")"
FECHA="$(date '+%Y-%m-%d %H:%M')"
VERSION="$(pg_dump --version | awk '{print $3}')"

if [ "$COMPLETO" = 1 ]; then
  { echo "-- SimGest - RESPALDO COMPLETO ($FECHA, pg_dump $VERSION). Contiene TODOS los datos."
    echo "-- No lo publique: incluye usuarios y contraseñas (hasheadas)."
    pg_dump "${CON[@]}" -d "$DB_NAME" --no-owner --no-privileges --inserts
  } > "$SALIDA"
else
  { cat <<CAB
-- =========================================================
-- SimGest - Script de base de datos (PostgreSQL)
-- Generado con pg_dump $VERSION el $FECHA a partir de la base actual.
-- Contiene la estructura completa y los datos de referencia (roles, categorías,
-- habilidades, escuelas y tarifas por modalidad).
-- NO incluye usuarios, solicitudes ni pagos.
--
-- Uso en una base vacía:
--   CREATE DATABASE simgest ENCODING 'UTF8';
--   psql -U postgres -d simgest -f SimGest_DER_PostgreSQL.sql
--   python manage.py migrate      -- deja todo al día y crea las cuentas de desarrollo
-- =========================================================
CAB
    pg_dump "${CON[@]}" -d "$DB_NAME" --schema-only --no-owner --no-privileges
    TABLAS=(-t django_migrations)
    for t in "${REF[@]}"; do TABLAS+=(-t "$t"); done
    pg_dump "${CON[@]}" -d "$DB_NAME" --data-only --inserts --no-owner --no-privileges "${TABLAS[@]}"
    LISTA="$(printf "'%s'," "${REF[@]}" django_migrations)"; LISTA="${LISTA%,}"
    echo "-- Ajuste de secuencias"
    psql "${CON[@]}" -d "$DB_NAME" -At -c "
      SELECT format('SELECT setval(pg_get_serial_sequence(%L,%L), COALESCE(MAX(%I),1), MAX(%I) IS NOT NULL) FROM public.%I;',
                    'public.'||table_name, column_name, column_name, column_name, table_name)
      FROM information_schema.columns
      WHERE table_schema='public' AND table_name IN ($LISTA)
        AND (column_default LIKE 'nextval%' OR is_identity='YES');"
  } > "$SALIDA"
fi

echo "Listo: $SALIDA ($(du -h "$SALIDA" | cut -f1))"
[ "$COMPLETO" = 1 ] && echo "AVISO: es un respaldo completo con datos reales; no lo suba a GitHub." || true
