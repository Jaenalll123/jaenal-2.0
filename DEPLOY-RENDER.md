# Deploy Gratis Tanpa Kartu — Render

Render free tidak meminta kartu kredit untuk Web Service. Kode di-deploy dari
GitHub **private repo** (penting: jangan public — database berisi data toko).

## Konsekuensi free tier (harus dipahami)

| Hal | Free tier |
|---|---|
| Tidur saat idle | Web service tidur setelah 15 menit tanpa akses |
| Bangun | ±30–60 detik pada akses pertama |
| Disk | **Ephemeral** — file/hasil upload bisa hilang saat restart/deploy |
| Database | SQLite ikut image; perubahan test hilang saat redeploy |
| Jam gratis | 750 jam/bulan (cukup untuk 1 service 24/7 = 730 jam) |
| Kartu | Tidak perlu untuk free plan |

Karena data bisa kembali ke kondisi awal, ini **cocok untuk uji bug**, bukan
untuk operasional produksi. Untuk produksi, pakai VM (Oracle/GCP) atau disk
persisten berbayar.

## Langkah

1. **Buat akun GitHub** (gratis, tanpa kartu) lalu **repository private**.
2. Upload isi folder `asisten-data` (kecuali `.venv`, `data/_tmp`, `data/upload`).
   - Sertakan `data/aset_branding.db` sebagai data awal.
3. Buka **render.com** → daftar dengan GitHub → **New Web Service**.
4. Pilih repository private tadi.
   - Runtime: **Docker**
   - Plan: **Free**
   - Health check: `/login`
5. Tambahkan **Environment Variables**:
   - `GEMINI_API_KEY` = kunci Gemini Anda
   - `ACCESS_PASSWORD` = sandi panel
6. **Deploy** → tunggu 3–5 menit → dapat URL `https://xxxx.onrender.com`.
7. Buka URL, login `admin`, ganti sandi, buat akun `tester`.
8. **Cegah tidur:** daftar **uptimerobot.com** (gratis) → monitor HTTP(S)
   ke `https://xxxx.onrender.com/login` setiap **5 menit**.

## Update aplikasi

Push perubahan ke GitHub → Render otomatis deploy ulang (data kembali ke
kondisi image).

## Catatan keamanan

- Repository **wajib private** — database berisi data toko/promotor/harga.
- Ganti `ACCESS_PASSWORD` dan sandi admin sebelum link dibagikan.
- Jangan menaruh `.env` asli di repo; gunakan Environment Variables Render.
