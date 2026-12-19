# Clinic Portal

Doctor Appointment & Patient Portal — Flask MVC application.

## Requirements

- Python 3.11
- pip
- MySQL 8 for the target database, or SQLite for local development and tests

## Setup

Create and activate a virtual environment, then install the project dependencies:

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r deployment/requirements.txt
```

Copy `deployment/.env.example` to `.env` in the project root. Set a strong random `SECRET_KEY`. The factory accepts `create_app("development")`, `create_app("testing")` and `create_app("production")`; configuration classes, mappings and the legacy `config_object=` keyword remain supported. Production requires an explicit strong key, a non-SQLite `DATABASE_URL`, secure cookies and CSRF. See [`docs/architecture_bonus.md`](docs/architecture_bonus.md) for profile validation, repository boundaries, patterns and UML.

## Database migrations

The Alembic migrations are checked in. Apply them with:

```bash
flask --app src.app:app db upgrade
```

Only if the migrations folder is missing, initialize it first with `flask --app src.app:app db init`. After changing models, import them in `create_app`, generate and review a migration, then run `db upgrade`. Do not generate a second initial migration for the checked-in schema.

## Demo data

The seed command requires explicit opt-in, so known demo credentials are not created accidentally. Use only with a disposable local/demo database:

```bash
export ALLOW_DEMO_SEED=true
python -m deployment.seed
```

Leave `ALLOW_DEMO_SEED=false` in production. Demo accounts include:

- `patient@clinic.test`
- `admin@clinic.test`
- `pharmacist@clinic.test`
- `lab-technician@clinic.test`
- `equipment-manager@clinic.test`
- `doctor1@clinic.test` (Cardiology)
- `doctor2@clinic.test` (Dermatology)
- `doctor3@clinic.test` (Pediatrics)

Password for demo accounts: `DemoPassword123!`. These credentials are for local development only. Demo doctors have 09:00–17:00 working hours (all weekdays, 30-minute slots). See `deployment/run_instructions.md` and `docs/traceability_person3.md` for setup and scheduling walkthroughs.

## Run

```bash
flask --app src.app:app run --debug
```

## Tests

```bash
PYTHONPATH=. pytest -q
PYTHONPATH=. pytest --cov=src.controllers --cov-report=term-missing
PYTHONPATH=. pytest --cov=src.models.repositories --cov-report=term-missing
```

GitHub Actions runs the SQLite suite and an isolated MySQL 8 migration/scheduling smoke test. For a local MySQL smoke test, use a newly created, disposable database and explicitly set `TEST_MYSQL=1` and `TEST_DATABASE_URL`; never use a production or shared database.
