#!/usr/bin/env bash
# Actualiza SimGest en el VPS: pull, dependencias, migraciones, estáticos y reinicio.
# Uso (como root):  sudo bash /var/www/simgest/app/deploy/actualizar.sh
#   --sin-pip      omite pip install
#   --sin-reinicio no reinicia gunicorn
set -euo pipefail

APP=/var/www/simgest/app
VENV=/var/www/simgest/venv
USUARIO=simgest
SERVICIO=gunicorn-simgest
PY="$VENV/bin/python"

PIP=1; REINICIO=1
for arg in "$@"; do
  case "$arg" in
    --sin-pip) PIP=0 ;;
    --sin-reinicio) REINICIO=0 ;;
    *) echo "Opción desconocida: $arg"; exit 1 ;;
  esac
done

if [ "$(id -u)" -ne 0 ]; then
  echo "Corre este script con sudo."; exit 1
fi

como() { sudo -u "$USUARIO" "$@"; }
paso() { echo; echo "==> $*"; }

cd "$APP"
ANTES=$(como git rev-parse --short HEAD)

paso "1/8 Revisando cambios locales en el servidor"
if [ -n "$(como git status --porcelain)" ]; then
  echo "Hay cambios locales; se guardan en un stash para que el pull no falle:"
  como git status --short
  como git stash push -u -m "antes-de-actualizar-$(date +%Y%m%d-%H%M%S)"
else
  echo "Árbol limpio."
fi

paso "2/8 git pull"
como git pull --ff-only
DESPUES=$(como git rev-parse --short HEAD)
if grep -rIl --include=*.py --include=*.html --include=*.css -e '^<<<<<<<' -e '^>>>>>>>' simulactores simgest >/dev/null 2>&1; then
  echo "ERROR: hay marcadores de conflicto (<<<<<<<) en el código. Revisa el merge."; exit 1
fi
echo "Versión: $ANTES -> $DESPUES"

paso "3/8 Dependencias"
if [ "$PIP" -eq 1 ]; then
  como "$VENV/bin/pip" install -q -r requirements.txt
else
  echo "Omitido (--sin-pip)."
fi

paso "4/8 Verificación de configuración"
como "$PY" manage.py check

paso "5/8 Migraciones"
como "$PY" manage.py migrate --noinput

paso "6/8 Archivos estáticos y carpeta media"
como "$PY" manage.py collectstatic --noinput | tail -1
mkdir -p "$APP/media"
chown -R "$USUARIO":"$USUARIO" "$APP/media"
chmod -R u+rwX,go+rX "$APP/media"

paso "7/8 Timer de solicitudes vencidas (cada 15 minutos)"
for u in simgest-vencimientos.service simgest-vencimientos.timer; do
  if ! cmp -s "$APP/deploy/$u" "/etc/systemd/system/$u"; then
    cp "$APP/deploy/$u" "/etc/systemd/system/$u"
    CAMBIO_UNIDADES=1
  fi
done
if [ "${CAMBIO_UNIDADES:-0}" -eq 1 ]; then systemctl daemon-reload; fi
systemctl enable --now simgest-vencimientos.timer
systemctl list-timers simgest-vencimientos.timer --no-pager | head -3

paso "8/8 Reinicio"
if [ "$REINICIO" -eq 1 ]; then
  systemctl restart "$SERVICIO"
  sleep 2
  if systemctl is-active --quiet "$SERVICIO"; then
    echo "$SERVICIO activo."
  else
    echo "ERROR: $SERVICIO no arrancó. Detalle:"; journalctl -u "$SERVICIO" -n 30 --no-pager; exit 1
  fi
else
  echo "Omitido (--sin-reinicio)."
fi

echo
echo "Listo. Si no ves los cambios de diseño, refresca con Ctrl+F5 (caché del navegador)."
