#!/usr/bin/env bash
# One-time VM setup (Debian). Usage: bash bootstrap.sh <api-hostname> <ui-origin>
# e.g. bash bootstrap.sh api.example.com https://wms.example.com
set -euo pipefail
API_HOST=${1:?api hostname}; UI_ORIGIN=${2:?ui origin}
sudo apt-get update -qq && sudo apt-get install -y -qq rsync python3-venv
sudo install -d -o admin -g admin /srv/wms-api /srv/wms-data
if [ ! -f /etc/wms-api.env ]; then
  sudo install -m 600 -o admin -g admin /dev/null /etc/wms-api.env
  cat >> /etc/wms-api.env <<ENV
DJANGO_SECRET_KEY=$(python3 -c 'import secrets;print(secrets.token_urlsafe(50))')
DJANGO_DEBUG=0
DJANGO_ALLOWED_HOSTS=$API_HOST,127.0.0.1,localhost
CORS_ALLOWED_ORIGINS=$UI_ORIGIN
SQLITE_PATH=/srv/wms-data/db.sqlite3
# Set your own disposable passwords (12-128 chars, no spaces):
EVAL_ADMIN_PASSWORD=
EVAL_AUDITOR_PASSWORD=
EVAL_TECHNICIAN_PASSWORD=
ENV
fi
