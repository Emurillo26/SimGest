#!/usr/bin/env bash
# Resetea la aplicación del servidor (como lo pide la profesora): respaldo + reset.
#
# Uso (desde la raíz del proyecto en el servidor):
#   sudo bash deploy/resetear.sh limpio     # sistema vacío (solo administradores)
#   sudo bash deploy/resetear.sh demo       # vacío + datos de la demo con fechas de hoy
#
# Antes de borrar guarda un respaldo completo en /var/backups/simgest/.
set -euo pipefail
MODO="${1:-}"
[ "$MODO" = "limpio" ] || [ "$MODO" = "demo" ] || { echo "Uso: sudo bash deploy/resetear.sh limpio|demo"; exit 1; }
[ "$(id -u)" -eq 0 ] || { echo "Corra este script con sudo."; exit 1; }

APP="$(cd "$(dirname "$0")/.." && pwd)"
USUARIO="${SIMGEST_USUARIO:-simgest}"
PY="${SIMGEST_VENV:-/var/www/simgest/venv}/bin/python"
cd "$APP"

mkdir -p /var/backups/simgest
RESPALDO="/var/backups/simgest/antes_de_resetear_$(date +%Y%m%d_%H%M%S).sql"
echo "==> Respaldo completo en $RESPALDO"
bash deploy/exportar_sql.sh --completo -o "$RESPALDO"
chmod 600 "$RESPALDO"

echo "==> Reseteando (modo $MODO)"
sudo -u "$USUARIO" "$PY" manage.py resetear_aplicacion --modo "$MODO"

systemctl restart gunicorn-simgest 2>/dev/null || true
echo "Listo. Si algo salió mal, el respaldo está en $RESPALDO (se restaura con psql -f)."
