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
For a local demo database only, also set `ALLOW_DEMO_SEED=true`; keep it
`false` in production so the seed cannot create known credentials accidentally.

Local run uses the development profile and SQLite by default:

```env
APP_ENV=development
SECRET_KEY=put-a-random-local-secret-here
DATABASE_URL=sqlite:///clinic.db
SESSION_COOKIE_SECURE=false
ALLOW_RESERVED_TLD_EMAILS=true
ALLOW_DEMO_SEED=true  # local/demo database only
```

`APP_ENV` may be `development`, `testing`, or `production`. Production is fail-closed:
use a secret of at least 32 random bytes, configure a non-SQLite `DATABASE_URL`, keep
CSRF enabled and use secure, HTTP-only cookies. Production startup rejects missing
or unsafe values; do not copy the development example into production. See
[`../docs/architecture_bonus.md`](../docs/architecture_bonus.md) for the full checks.

For MySQL 8, set `DATABASE_URL` instead:

```env
DATABASE_URL=mysql+pymysql://clinic_user:password@localhost:3306/clinic_db
```

## 3. Create tables and demo data

```bash
flask --app src.app:app db upgrade
ALLOW_DEMO_SEED=true python -m deployment.seed  # local/demo database only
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
| Lab technician | `lab-technician@clinic.test` |
| Equipment manager | `equipment-manager@clinic.test` |

All three doctors work 09:00–17:00 every day with 30-minute visits.

## 4. Start the app

```bash
flask --app src.app:app run --debug
```

Open http://127.0.0.1:5000:

1. Log in as `patient@clinic.test` → **Book a visit** → Cardiology → request Dr. Ahmed, optionally attach a PDF/image/document, and submit. Request him again to see the duplicate error (409).
2. Log in as `admin@clinic.test` → **Manage users** to add/edit an account → **Schedule queue** → pick the request → click a free slot → **Confirm appointment**.
   - Same time again → 409 "Time already booked".
   - Before 09:00 or after 17:00 → 422 "outside working hours".
   - Open **Manage appointments** to cancel or reschedule the confirmed visit; both parties are notified.
3. Log in as `doctor1@clinic.test` → **My profile** to edit specialty/profile data → **My schedule** to see the visit and attachment → check **Notifications**. The patient can also check **My appointments**.

## 5. Run tests

```bash
PYTHONPATH=. pytest -q --cov=src --cov-report=term-missing
```

On Windows PowerShell use `$env:PYTHONPATH="."` first.

## 6. Clinical and pharmacy demo

Run from the inner `clinic-portal/` directory with the virtual environment active:

```bash
python -m flask --app src.app:app db upgrade
python -m flask --app src.app:app db check
ALLOW_DEMO_SEED=true python -m deployment.seed  # local/demo database only
python -m pytest -q --tb=short
```

Use the seed only against a local/demo database. In addition to the existing accounts, it inserts two fictitious catalogue items (one with stock, one with zero stock) and one confirmed past practice visit for doctor 1. Re-running seed does not reset stock, passwords, or the status of that visit. If its demo slot is already occupied, it will not add an overlapping visit. Existing data does not have to be reset before upgrading. Back up before a downgrade: this revision's downgrade removes clinical/pharmacy data and does **not** reverse completed appointment states or notifications.

1. Log in as `doctor1@clinic.test` → **My schedule** → **Past & cancelled appointments** → open the demo consultation. Enter fictitious severity, diagnosis and notes. Select follow-up, enter 14 days and save. The appointment becomes `Completed`.
2. **Issue prescription** from the completed consultation. Choose both demo items (use **Add medicine line**), enter a dose, duration and quantity for each, then send.
3. Log in as `pharmacist@clinic.test` → **Pharmacy queue** → open the `New` prescription. Enter the actual quantity dispensed for the first medicine and zero for the second. Confirm; expect `Partially Dispensed`, with stock debited only for the actual quantity. The inventory shows the updated stock.
4. As the admin, check **Schedule queue** for the `Pending` follow-up. As the doctor, check **Patient history** for the report and dispensing status. Published lab results appear in both doctor history and the patient's **My records** page.

See [the integration contract](../docs/integration_contract.md) for migrations and API usage, and the [Arabic Phase 5 guide](../docs/Phase-5-Final-Project.md) for the full demo and TA discussion.
