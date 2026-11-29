#!/bin/bash
# dec — DEC Rebuilt catalogue: Flask + waitress on 127.0.0.1:$PORT, launchd KeepAlive. Data: data/dec.db (SQLite, read-only).
cd /opt/services/dec/app || exit 1
export PATH="/opt/homebrew/bin:/usr/bin:/bin"
export DEC_DB="/opt/services/dec/data/dec.db"
export DEC_DATA="/Volumes/8tb-ext/data/dec"   # mirror, text.db, thumbs (launchd starts this through extdrive-gate)
exec /opt/services/dec/venv/bin/waitress-serve --host=127.0.0.1 --port="${PORT:-8397}" --threads=8 app:app
