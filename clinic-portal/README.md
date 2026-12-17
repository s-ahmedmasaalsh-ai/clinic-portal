# Clinic Portal

Doctor Appointment & Patient Portal — Flask MVC application.

## Requirements

- Python 3.11
- pip
- MySQL 8 for the target database, or SQLite for local development

## Setup

Create and activate a virtual environment.

Install dependencies:

    pip install -r deployment/requirements.txt

Copy `deployment/.env.example` to `.env` in the project root.
Set a random `SECRET_KEY`; the factory requires it in every environment. Set
`APP_ENV=development`, `testing`, or `production` to select a profile. Production
requires a strong key, a non-SQLite `DATABASE_URL`, secure cookies and CSRF.
See [`docs/architecture_bonus.md`](docs/architecture_bonus.md) for configuration
validation, patterns, repository boundaries, and UML sources.

## Database migrations

First time only, if the migrations folder does not already exist:

    flask --app src.app:app db init

Create and apply the initial migration:

    flask --app src.app:app db migrate -m "initial schema"
    flask --app src.app:app db upgrade

After merging other members' models, import them in `create_app`,
create a new migration, review it, and run `db upgrade`.

## Demo data

    python -m deployment.seed

Demo accounts:

- patient@clinic.test
- admin@clinic.test
- pharmacist@clinic.test
- doctor1@clinic.test (Cardiology)
- doctor2@clinic.test (Dermatology)
- doctor3@clinic.test (Pediatrics)

Password for demo accounts:

    DemoPassword123!

These credentials are for local development only.

Demo doctors have working hours 09:00–17:00 (all weekdays, 30-minute slots).
See `deployment/run_instructions.md` for the full walkthrough and
`docs/traceability_person3.md` for the Phase 4 scheduling traceability report.

## Run

    flask --app src.app:app run --debug

## Tests

    PYTHONPATH=. pytest -q
    PYTHONPATH=. pytest --cov=src --cov-report=term-missing
