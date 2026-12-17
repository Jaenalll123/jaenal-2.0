#!/bin/sh
set -e
cp data/demo/aset_branding.db data/aset_branding.db
cp data/demo/brandstore.db data/brandstore.db
cp data/demo/belanja_supplier.db data/belanja_supplier.db
cp config.demo.json config.json
exec python app.py --host 0.0.0.0 --port "${PORT:-8000}" --no-browser
