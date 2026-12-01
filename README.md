# Warehouse Management System: API

Django REST Framework backend for the 5x5 warehouse (`A1` = transfer point, 24 storage cells).
Developed on Python 3.14 / Django 6.0; Django >=5.2 and Python 3.12+ should also work (verified locally on Python 3.13.5).

- **UI repository:** https://github.com/Arghyann/wns-web
- **Hosted API:** https://s6.aryanmane.xyz · **Hosted UI:** https://wms-ui.aryanmane2016.workers.dev

## Overview
Provides token-authenticated endpoints and role-based access control (`admin`, `auditor`, `technician`) for warehouse map state, atomic pallet load/unload moves (`select_for_update` + partial unique constraints), shuttle telemetry, 7-day occupancy history, and user administration.

## Local setup
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export SQLITE_PATH=./db.sqlite3            # optional; defaults to ./db.sqlite3
export EVAL_ADMIN_PASSWORD=...  EVAL_AUDITOR_PASSWORD=...  EVAL_TECHNICIAN_PASSWORD=...   # disposable
# optional: EVAL_{ADMIN,AUDITOR,TECHNICIAN}_USERNAME (defaults demo_admin / demo_auditor / demo_technician)
python manage.py migrate --noinput
python manage.py seed_demo                 # idempotent
python manage.py runserver 127.0.0.1:8000 --noreload
python manage.py test                      # API tests
```
`seed_demo` creates/updates the three demo users from the `EVAL_*` variables, one shuttle, four
sample pallets (only if the pallet table is empty) and 7 days of occupancy history. It never deletes data.

## Environment
| Variable | Purpose |
|---|---|
| `SQLITE_PATH` | SQLite file (local). Ignored if `DATABASE_URL` is set. |
| `DATABASE_URL` | Hosted relational DB (e.g. Postgres). |
| `DJANGO_SECRET_KEY`, `DJANGO_DEBUG` | Set a real secret when hosted. |
| `DJANGO_ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS` | Comma-separated. |
| `EVAL_*` | Demo account credentials (see above). Never commit real values. |

## Hosted deployment & verification
- **VM + Cloudflare Tunnel:** Provisioned with `deploy/bootstrap.sh` and `deploy/wms-api.service` (Gunicorn bound to `127.0.0.1:8000`, persistent SQLite at `/srv/wms-data/db.sqlite3`, secrets/passwords in `/etc/wms-api.env`, exposed over HTTPS via `cloudflared`). Postgres is also supported via `DATABASE_URL` (partial unique constraints work on both).
- **CI/CD:** `.github/workflows/deploy-api.yml` runs `python manage.py test` on push and, on the deployment repo, syncs over Cloudflare Tunnel SSH, migrates, runs `seed_demo`, restarts `wms-api`, and checks `/health/`.
- **Verification:** All 14 Django tests pass (`python manage.py test`), and live endpoints (`/health/`, auth for `demo_admin`/`demo_auditor`/`demo_technician`, role enforcement, dashboard, shuttle, and load/unload) were verified against `https://s6.aryanmane.xyz`.

## API (token auth: `Authorization: Token <key>`)
| Method | Route | Roles |
|---|---|---|
| GET | `/health/` | public |
| POST | `/api/auth/login/` | public |
| POST | `/api/auth/logout/`, GET `/api/auth/me/` | any |
| GET | `/api/warehouse/map/` | any |
| POST | `/api/warehouse/load/`, `/api/warehouse/unload/` | technician, admin |
| GET | `/api/pallets/?status=stored\|removed\|all&search=` , `/api/pallets/<id>/` | any |
| GET | `/api/shuttle/` | any |
| GET | `/api/dashboard/` | auditor, admin |
| GET/POST | `/api/users/` | admin |
| GET/PATCH/DELETE | `/api/users/<id>/` (DELETE deactivates) | admin |
| POST | `/api/users/<id>/password/` | admin |

Errors: `{"detail": "...", "errors": {field: [msgs]}}`. 400 = invalid input, 401/403 = auth/role,
409 = state conflict (occupied cell, duplicate stored pallet number/barcode, empty cell on unload).

## Key decisions
- Pallets are never deleted: unload sets `status=removed`, clears `location`, keeps `last_location`.
- One-pallet-per-cell, unique stored pallet number and unique stored barcode are enforced by
  **partial unique DB constraints** as well as service checks (`select_for_update`), so races fail cleanly.
- Pallet numbers/barcodes may be reused after the earlier pallet is unloaded.
- History: one `OccupancySnapshot` per UTC day = occupied storage cells at the end of that day.
  Today's row is updated on each load/unload and when the dashboard is read. Past days in the demo are
  synthetic (seeded deterministically) and not derived from pallet records.
- Admins cannot demote/deactivate themselves or the last active admin. Deactivation and password
  reset delete the user's tokens.
