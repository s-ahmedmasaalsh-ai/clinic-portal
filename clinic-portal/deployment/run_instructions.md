# How to Run Locally

Run all commands from the inner `clinic-portal/` folder.

## 1. Install packages

```bash
python -m venv .venv
```

Activate it first:
- Windows PowerShell: `.venv\Scripts\Activate.ps1`
- Linux / macOS: `source .venv/bin/activate`

Then install:

```bash
pip install -r deployment/requirements.txt
```

## 2. Create `.env`

Copy `deployment/.env.example` to `.env` in the project root and change `SECRET_KEY` to any random string.

Local run uses SQLite by default:

```env
SECRET_KEY=put-any-long-random-string-here
DATABASE_URL=sqlite:///clinic.db
SESSION_COOKIE_SECURE=false
ALLOW_RESERVED_TLD_EMAILS=true
```

For MySQL 8, set `DATABASE_URL` instead:

```env
DATABASE_URL=mysql+pymysql://clinic_user:password@localhost:3306/clinic_db
```

## 3. Create tables and demo data

```bash
flask --app src.app:app db upgrade
python -m deployment.seed
```

You can run `seed.py` more than once. It skips rows that already exist and never deletes data.

Demo accounts (all use password `DemoPassword123!`, local testing only):

| Role | Email |
|---|---|
| Patient | `patient@clinic.test` |
| Admin | `admin@clinic.test` |
| Doctor - Cardiology (A101) | `doctor1@clinic.test` |
| Doctor - Dermatology (A102) | `doctor2@clinic.test` |
| Doctor - Pediatrics (A103) | `doctor3@clinic.test` |
| Pharmacist | `pharmacist@clinic.test` |

All three doctors work 09:00–17:00 every day with 30-minute visits.

## 4. Start the app

```bash
flask --app src.app:app run --debug
```

Open http://127.0.0.1:5000:

1. Log in as `patient@clinic.test` → **Book a visit** → Cardiology → request Dr. Ahmed. Request him again to see the duplicate error (409).
2. Log in as `admin@clinic.test` → **Schedule queue** → pick the request → click a free slot → **Confirm appointment**.
   - Same time again → 409 "Time already booked".
   - Before 09:00 or after 17:00 → 422 "outside working hours".
3. Log in as `doctor1@clinic.test` or back as the patient → check **My appointments** and **Notifications**.

## 5. Run tests

```bash
PYTHONPATH=. pytest -q --cov=src --cov-report=term-missing
```

On Windows PowerShell use `$env:PYTHONPATH="."` first.
