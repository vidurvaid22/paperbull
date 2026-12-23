#!/usr/bin/env bash
# Local development: use your existing DSN if one is set.
set -euo pipefail
cd "$(dirname "$0")/.."
source .venv/bin/activate
export STOCKLENS_DATABASE_URL="${STOCKLENS_DATABASE_URL:-dbname=stocklens host=127.0.0.1 port=5432}"
# Repeatable initialization. Will migrate an existing SQLite paper ledger once.
python -m backend.app.database
exec python -m uvicorn backend.app.main:app --reload --port 8001
