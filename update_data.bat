@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1

set "PY=%USERPROFILE%\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
if not exist "%PY%" set "PY=python"

echo === 1/14 Data pengajuan aset ===
"%PY%" import_aset.py
if errorlevel 1 goto gagal

echo.
echo === 2/14 Master toko ===
"%PY%" import_toko.py
if errorlevel 1 goto gagal

echo.
echo === 3/14 Erablue wallbay ^& table ===
"%PY%" import_erablue.py
if errorlevel 1 goto gagal

echo.
echo === 4/14 Sensus showcase ===
"%PY%" import_showcase.py
if errorlevel 1 goto gagal

echo.
echo === 5/14 Log pembelian aset ===
"%PY%" import_pembelian.py
if errorlevel 1 goto gagal

echo.
echo === 6/14 Harga material ===
"%PY%" import_harga.py
if errorlevel 1 goto gagal

echo.
echo === 7/14 Harga vendor ^& riwayat PO ===
"%PY%" import_biaya.py
if errorlevel 1 goto gagal

echo.
echo === 8/14 Data toko berpromotor ===
"%PY%" import_promotor.py
if errorlevel 1 goto gagal

echo.
echo === 9/14 Master KV billboard ^& lightbox ===
"%PY%" import_kv.py
if errorlevel 1 goto gagal

echo.
echo === 10/14 Gudang inti ^& stok ===
"%PY%" import_warehouse.py
if errorlevel 1 goto gagal

echo.
echo === 11/14 Pencapaian instalasi POSM ===
"%PY%" import_posm.py
if errorlevel 1 goto gagal

echo.
echo === 12/14 Data penjualan (SO) ===
"%PY%" import_penjualan.py
if errorlevel 1 goto gagal

echo.
echo === 13/14 Analisis toko gabungan ===
"%PY%" analisis_toko.py
if errorlevel 1 goto gagal

echo.
echo === 14/14 Rapikan wilayah ===
"%PY%" rapikan_wilayah.py
if errorlevel 1 goto gagal

echo.
echo Selesai. Restart aplikasi (start.bat) atau klik ikon reload di sidebar.
pause
exit /b 0

:gagal
echo.
echo Gagal memperbarui data. Periksa pesan di atas.
pause
exit /b 1
