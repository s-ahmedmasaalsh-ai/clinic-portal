# Running Clinic Portal Locally (Phase 4 Prototype)

## 1. Prerequisites

- Python 3.11+
- SQLite (bundled with Python) for local development, or MySQL 8 via `DATABASE_URL`

## 2. Install dependencies

From the inner `clinic-portal/` project root:

```bash
python -m venv .venv
# Linux / macOS
source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1

pip install -r deployment/requirements.txt
```

## 3. Configure environment

```bash
cp deployment/.env.example .env
```

Edit `.env` and set a random `SECRET_KEY`. The default local database is SQLite:

```env
SECRET_KEY=change-me-to-a-long-random-string
DATABASE_URL=sqlite:///clinic.db
SESSION_COOKIE_SECURE=false
```

For MySQL 8:

```env
DATABASE_URL=mysql+pymysql://clinic_user:password@localhost:3306/clinic_db
```

## 4. Apply migrations & load demo data

```bash
flask --app src.app:app db upgrade
python -m deployment.seed
```

`seed.py` is idempotent (safe to re-run; it never deletes data or duplicates rows).

### Demo accounts (local development only)

| Role | Email | Password |
|---|---|---|
| Patient | `patient@clinic.test` | `DemoPassword123!` |
| Admin | `admin@clinic.test` | `DemoPassword123!` |
| Doctor (Cardiology) | `doctor1@clinic.test` | `DemoPassword123!` |
| Doctor (Dermatology) | `doctor2@clinic.test` | `DemoPassword123!` |
| Doctor (Pediatrics) | `doctor3@clinic.test` | `DemoPassword123!` |
| Pharmacist | `pharmacist@clinic.test` | `DemoPassword123!` |

Demo doctors have working hours **09:00–17:00 (all weekdays, 30-minute slots)** so scheduling can be demonstrated on any day.

## 5. Run the application

```bash
flask --app src.app:app run --debug
```

Open http://127.0.0.1:5000 and walk through the scheduling flow:

1. Log in as **Patient** → *Book a visit* → choose specialty/doctor → submit request (`Requested`).
2. Log in as **Admin** → *Schedule queue* → select the pending request → pick a free slot on the calendar (or enter date/time) → *Confirm appointment* (`Confirmed`).
   - Try booking the same slot again: rejected with **409 SlotConflict**.
   - Try a time outside 09:00–17:00: rejected with **422 ValidationError**.
3. Log in as **Doctor** / **Patient** → view confirmed appointments and notifications.

## 6. Run tests and coverage

```bash
PYTHONPATH=. pytest -q --cov=src --cov-report=term-missing
```
