#!/usr/bin/env bash
# Update aplikasi di VPS (dijalankan DI SERVER).
#
# Pemakaian:
#   cd /opt/asisten-data && ./deploy/deploy.sh
#
# Asumsi: kode disimpan di git dan remote sudah diset.
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/asisten-data}"
SERVICE="${SERVICE:-asisten}"

cd "$APP_DIR"

echo "==> Menarik perubahan terbaru..."
git pull --ff-only

echo "==> Install dependensi (jika ada perubahan)..."
if [ -d .venv ]; then
  .venv/bin/pip install -q -r requirements.txt
fi

echo "==> Restart service..."
sudo systemctl restart "$SERVICE"
sleep 1
sudo systemctl --no-pager --lines=5 status "$SERVICE" || true

echo "==> Selesai."
