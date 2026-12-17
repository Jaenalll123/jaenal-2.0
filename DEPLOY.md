# Deploy Asisten Data ke Cloud (akses 24/7)

Aplikasi ini adalah server Python murni (stdlib) + SQLite + file upload.
Supaya bisa diakses kapan saja tanpa laptop Anda menyala, pindahkan ke mesin
yang selalu hidup: **VPS** (paling mudah) atau **PaaS** (Railway/Render/Fly).

---

## Pilihan 1 — VPS (rekomendasi)

Spesifikasi cukup: **1 vCPU, 1–2 GB RAM, 20 GB disk** (Rp 50–120 ribu/bulan,
mis. Hetzner, Contabo, IDCloudHost, Biznet Gio, DigitalOcean).

### Langkah

1. **Buat VPS** Ubuntu 22.04/24.04, catat IP-nya.
2. **Upload project** dari laptop:
   ```bash
   scp -r asisten-data user@IP_VPS:/opt/asisten-data
   ```
3. **Masuk ke VPS & siapkan Python**:
   ```bash
   ssh user@IP_VPS
   sudo apt update && sudo apt install -y python3 python3-venv nginx sqlite3
   cd /opt/asisten-data
   python3 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   ```
4. **Buat file `.env`** di `/opt/asisten-data`:
   ```
   GEMINI_API_KEY=...
   ACCESS_PASSWORD=sandiPanelAnda
   ```
5. **Jalankan sebagai service** (otomatis hidup lagi setelah reboot):
   ```bash
   sudo cp deploy/asisten.service /etc/systemd/system/
   sudo systemctl daemon-reload
   sudo systemctl enable --now asisten
   systemctl status asisten
   ```
6. **Pasang Nginx + HTTPS**:
   ```bash
   sudo cp deploy/nginx-asisten.conf /etc/nginx/sites-available/asisten
   sudo ln -s /etc/nginx/sites-available/asisten /etc/nginx/sites-enabled/
   sudo nano /etc/nginx/sites-available/asisten   # ganti server_name jadi domain Anda
   sudo nginx -t && sudo systemctl reload nginx
   sudo apt install -y certbot python3-certbot-nginx
   sudo certbot --nginx -d asisten.domainanda.com
   ```
7. Arahkan domain (A record) ke IP VPS. Selesai — akses `https://asisten.domainanda.com`.

> Tanpa domain? Bisa pakai IP langsung, tapi tanpa HTTPS sandi terkirim
> plaintext. Lebih baik pakai domain + certbot (gratis).

### Update aplikasi

```bash
cd /opt/asisten-data
git pull            # atau scp ulang file yang berubah
.venv/bin/pip install -r requirements.txt
sudo systemctl restart asisten
```

### Backup otomatis

```bash
sudo mkdir -p /var/backups/asisten
sudo cp deploy/backup.sh /usr/local/bin/asisten-backup && sudo chmod +x /usr/local/bin/asisten-backup
sudo crontab -e
# tambahkan:
0 2 * * * /usr/local/bin/asisten-backup >> /var/log/asisten-backup.log 2>&1
```
Untuk kirim ke Google Drive: install `rclone`, jalankan `rclone config`
(buat remote bernama `gdrive`), lalu backup.sh otomatis menyalin.

---

## Pilihan 2 — Docker di VPS

```bash
cd /opt/asisten-data
docker compose up -d --build
```
- Port 8000 terbit di host; tetap pasang Nginx + HTTPS di depannya.
- Data (`data/`) dan `config.json` di-mount sebagai volume, jadi aman saat
  container di-rebuild.
- Update: `git pull && docker compose up -d --build`.

---

## Pilihan 3 — PaaS (Railway / Render / Fly.io)

Bisa, tetapi **wajib pakai persistent disk** karena SQLite disimpan sebagai file.

| Platform | Start command | Disk |
|---|---|---|
| Railway | `python app.py --host 0.0.0.0 --port $PORT --no-browser` | Volume → mount `/app/data` |
| Render | sama | Disk → mount `/app/data` |
| Fly.io | sama (port dari `PORT`) | `fly volumes create data -s 10` → mount `/app/data` |

Catatan:
- Tanpa persistent disk, data hilang setiap deploy/restart.
- Free tier biasanya tidur saat idle (cold start lambat) — kurang cocok untuk
  aplikasi yang dipakai harian.
- AI key diset sebagai environment variable di dashboard platform.

---

## Tanpa laptop, tapi tetap privat

Kalau hanya untuk tim kecil dan tidak mau domain publik:
- Pasang **Tailscale** di VPS dan di laptop/HP tim → akses lewat IP Tailscale.
- Atau **Cloudflare Tunnel** permanen (named tunnel) dengan domain Anda:
  ```bash
  cloudflared tunnel create asisten
  cloudflared tunnel route dns asisten asisten.domainanda.com
  cloudflared tunnel run asisten
  ```
  Ini menghilangkan kebutuhan IP publik/port terbuka.

---

## Checklist keamanan

- [ ] Ganti `ACCESS_PASSWORD` dan sandi akun area (`python buat_user.py reset ...`)
- [ ] Wajib HTTPS (certbot/Cloudflare), jangan buka port 8000 ke publik
- [ ] Firewall: hanya 22, 80, 443 (`ufw allow ...`)
- [ ] Backup harian + uji restore sebulan sekali
- [ ] `.env` tidak ikut ter-commit (sudah ada `.gitignore`)
- [ ] Batasi akses admin hanya untuk akun `role=admin`

## Perkiraan biaya

| Komponen | Biaya |
|---|---|
| VPS 1 vCPU/1 GB | Rp 50–120 rb/bulan |
| Domain `.com`/`.id` | Rp 150–250 rb/tahun |
| HTTPS (Let's Encrypt) | gratis |
| AI API (Gemini free tier) | gratis / sesuai pemakaian |
| Backup Google Drive 15 GB | gratis |
