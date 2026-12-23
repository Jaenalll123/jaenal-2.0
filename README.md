# JAENAL 2.0 — Retail Branding Operations Platform

Asisten data dan operasional branding retail berbasis web untuk PT. Aris Keep Going (AKG).
Aplikasi menggabungkan chat analitik, monitoring aset, POSM, launch produk, brand store,
pengadaan supplier, dan pembuatan surat perjanjian dalam satu dashboard.

## Fitur utama

- **Tanya Data** — chat AI yang mengubah pertanyaan bahasa Indonesia menjadi SQLite dan
  menjelaskan hasilnya; memahami istilah seperti RSM/ABM/DM, demo table, lightbox, dan
  istilah toko.
- **Dashboard audit** — ringkasan skor audit foto, temuan, coverage, dan tren.
- **Brand Store Intelligence** — analisis penjualan, produktivitas personel, planogram,
  riwayat pemeriksaan, dan pembaruan data toko.
- **POSM Submit Checking** — pemeriksaan foto display terhadap standar per tipe toko,
  validasi master toko, koreksi manual, riwayat, dan pembelajaran contoh.
- **Planogram POSM** — admin mengelola standar material, gambar referensi, dan slide
  guideline.
- **Aset** — Sebaran Aset per toko (RSM/ABM/DM) dan Rangkuman Aset (toko, brand store,
  gudang inti, master stok).
- **Gudang Inti** — stok, distribusi, dan mutasi.
- **POSM Launch Monitor** — target, pencapaian, ranking ABM, dan laporan.
- **Launch Planner** — upload master toko, promotor, dan penjualan untuk target launch.
- **Komersial** — rekap biaya, budget branding, quotation, dan **Pembelian Supplier**
  (database terpisah dari master).
- **Surat Agreement** — generate surat perjanjian per toko dari master, nomor otomatis,
  filter RSM/ABM/DM, pencegahan duplikat, dan reset riwayat.
- **Insight** — dampak/time-study, evaluasi AI, kesiapan kompetisi.
- **Multi-bahasa** — Indonesia, English, 中文.
- **Portal Tim Area** — cek toko, pengajuan investment/perbaikan, dan akses pemeriksaan
  POSM.

## Teknologi

- Python 3.12+, server HTTP standar (`ThreadingHTTPServer`) tanpa framework web berat
- SQLite
- HTML/CSS/JavaScript vanilla
- Gemini / OpenAI-compatible API untuk chat dan vision
- Python libraries: `openpyxl`, `python-pptx`, `python-docx`, `Pillow`, `pandas`

## Demo online

GitHub tidak menjalankan server Python secara langsung. Repository ini sudah disiapkan
untuk deploy gratis ke **Render** (file `render.yaml` dan `start-demo.sh`).

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/Jaenalll123/jaenal-2.0)

Setelah deploy, buka URL Render yang diberikan. Login demo:

- Admin: `demo` / `demo2026`
- Area: `demo_area` / `demo2026`

`start-demo.sh` otomatis memakai snapshot database **penuh** di `data/demo/full/`
dan foto di `data/demo/assets.zip`, sehingga seluruh riwayat pemeriksaan dan
gambar yang ada di laptop tersedia di demo online. Untuk mengaktifkan chat/vision
AI, isi environment variable `GEMINI_API_KEY` di dashboard Render. Tanpa API key,
aplikasi tetap berjalan dalam mode offline.

> Data demo adalah snapshot data operasional untuk presentasi. Jangan
> menganggapnya sebagai data produksi.

## Menjalankan lokal

```bash
cd asisten-data
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # isi API key
python app.py --port 8000 --no-browser
```

Buka `http://127.0.0.1:8000`.

Atur API key melalui `.env`:

```env
GEMINI_API_KEY=...
# atau provider lain yang didukung di config.json
```

## Database

Database aplikasi berada di `data/` dan **tidak disertakan di repository publik** karena
berisi data operasional toko. File utama:

- `data/aset_branding.db` — master toko, aset, penjualan, POSM, users, dll.
- `data/brandstore.db` — pemeriksaan brand store dan POSM check.
- `data/belanja_supplier.db` — pembelian supplier (terpisah dari master).

Untuk menjalankan demo, letakkan database di folder `data/` sesuai `config.json`.
File template surat ada di `data/templates/agreement_template.docx`.

## Struktur

```
asisten-data/
├── app.py                  # server dan route
├── agent.py                # chat → SQL → narasi
├── agreement.py            # generator surat perjanjian
├── brandstore.py           # data brand store & analisis
├── posm_check.py           # pemeriksaan POSM
├── aset_ringkas.py         # rangkuman aset
├── aset_sebaran.py         # sebaran aset per toko
├── belanja_banding.py      # perbandingan supplier vs master
├── dashboard.py            # data dashboard audit
├── vision.py               # analisis foto
├── web/                    # halaman HTML/CSS/JS + i18n
├── data/templates/         # template dokumen
└── deploy/                 # contoh deployment (systemd, nginx, docker)
```

## Deployment

Lihat [DEPLOY.md](DEPLOY.md) untuk VPS/systemd, atau gunakan `Dockerfile` dan
`docker-compose.yml` yang tersedia.

## Catatan keamanan

- Jangan commit `.env`, database, foto toko, API key, atau file hasil generate.
- Akun dan password default harus diganti sebelum dipakai di lingkungan produksi.
- Repositori publik hanya berisi kode dan template; data operasional diberikan terpisah
  dengan izin pemilik data.
