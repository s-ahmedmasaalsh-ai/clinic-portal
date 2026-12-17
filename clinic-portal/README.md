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
Set a random `SECRET_KEY`.

## Database migrations

The migrations are checked in. Apply them with:

    flask --app src.app:app db upgrade

Only if the migrations folder is missing, initialize it first with
`flask --app src.app:app db init`. After changing models, import them in
`create_app`, generate and review a new migration, then run `db upgrade`.
Do not generate a second initial migration for the checked-in schema.

## Demo data

For an explicit local/demo database only, opt in and then seed:

    export ALLOW_DEMO_SEED=true
    python -m deployment.seed

Leave `ALLOW_DEMO_SEED=false` in production. The seed refuses to run without
this opt-in so known demo credentials are not created accidentally.

Demo accounts:

- patient@clinic.test
- admin@clinic.test
- pharmacist@clinic.test
- lab-technician@clinic.test
- equipment-manager@clinic.test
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

The GitHub Actions workflow runs the SQLite suite and an isolated MySQL 8
migration/scheduling smoke test. For a local MySQL run, use a newly created,
disposable test database and explicitly set `TEST_MYSQL=1` and
`TEST_DATABASE_URL`; never use a production or shared database for that test.
