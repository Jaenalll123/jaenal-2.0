#!/usr/bin/env bash
# Setup Asisten Data di Ubuntu 22.04/24.04 (cloud gratis: Oracle Always Free / GCP e2-micro).
# Pakai: sudo DOMAIN=asisten.duckdns.org bash cloud-setup.sh
set -euo pipefail

DOMAIN="${DOMAIN:-}"
EMAIL="${EMAIL:-}"
APP_DIR="/opt/asisten-data"
ZIP="/tmp/asisten-data.zip"

echo "==> 1/8 paket dasar"
export DEBIAN_FRONTEND=noninteractive
apt-get update -y
apt-get install -y python3 python3-venv unzip sqlite3 ufw curl nginx

MEM_MB="$(awk '/MemTotal/ {printf "%d", $2/1024}' /proc/meminfo)"
if [ "$MEM_MB" -lt 1500 ] && [ ! -f /swapfile ]; then
  echo "==> membuat swap 2G (RAM kecil)"
  fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile >/dev/null && swapon /swapfile
  echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

echo "==> 2/8 user & folder"
id asisten >/dev/null 2>&1 || useradd -m -s /bin/bash asisten
mkdir -p "$APP_DIR"
chown -R asisten:asisten "$APP_DIR"

echo "==> 3/8 ekstrak aplikasi"
[ -f "$ZIP" ] || { echo "Zip tidak ditemukan di $ZIP"; exit 1; }
unzip -o "$ZIP" -d "$APP_DIR" >/dev/null
chown -R asisten:asisten "$APP_DIR"

echo "==> 4/8 virtualenv & dependensi"
sudo -u asisten python3 -m venv "$APP_DIR/.venv"
sudo -u asisten "$APP_DIR/.venv/bin/pip" install -q -r "$APP_DIR/requirements.txt"

echo "==> 5/8 service systemd"
sed "s|/opt/asisten-data|$APP_DIR|g" "$APP_DIR/deploy/asisten.service" > /etc/systemd/system/asisten.service
systemctl daemon-reload
systemctl enable --now asisten

echo "==> 6/8 nginx reverse proxy"
cat > /etc/nginx/sites-available/asisten <<EOF
server {
    listen 80;
    server_name ${DOMAIN:-_};
    client_max_body_size 60m;
    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_read_timeout 300s;
    }
}
EOF
ln -sf /etc/nginx/sites-available/asisten /etc/nginx/sites-enabled/asisten
rm -f /etc/nginx/sites-enabled/default
nginx -t && systemctl reload nginx

echo "==> 7/8 firewall"
ufw allow OpenSSH >/dev/null
ufw allow 80 >/dev/null
ufw allow 443 >/dev/null
ufw --force enable >/dev/null

echo "==> 8/8 HTTPS"
if [ -n "$DOMAIN" ]; then
  apt-get install -y certbot python3-certbot-nginx
  if [ -n "$EMAIL" ]; then
    certbot --nginx -d "$DOMAIN" --non-interactive --agree-tos -m "$EMAIL" --redirect || true
  else
    certbot --nginx -d "$DOMAIN" --non-interactive --agree-tos --register-unsafely-without-email --redirect || true
  fi
  echo "Akses: https://$DOMAIN"
else
  echo "Tanpa domain: http://IP_VPS:80 (belum HTTPS)"
fi

echo "==> Selesai. Cek: systemctl status asisten"
