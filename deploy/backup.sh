#!/usr/bin/env bash
# Backup harian SQLite + file upload, lalu kirim ke Google Drive (rclone) bila tersedia.
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/asisten-data}"
BACKUP_DIR="${BACKUP_DIR:-/var/backups/asisten}"
TANGGAL="$(date +%Y%m%d_%H%M)"

mkdir -p "$BACKUP_DIR"

sqlite3 "$APP_DIR/data/aset_branding.db" ".backup '$BACKUP_DIR/db_$TANGGAL.sqlite'"
tar -czf "$BACKUP_DIR/upload_$TANGGAL.tar.gz" -C "$APP_DIR" data/upload 2>/dev/null || true
cp "$APP_DIR/config.json" "$BACKUP_DIR/config_$TANGGAL.json"

# simpan 14 hari terakhir
find "$BACKUP_DIR" -type f -mtime +14 -delete

if command -v rclone >/dev/null 2>&1; then
  rclone copy "$BACKUP_DIR" gdrive:asisten-backup --include "*_$(date +%Y%m%d)*" || true
fi

echo "Backup selesai: $BACKUP_DIR"
