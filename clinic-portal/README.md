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

- admin@clinic.test
- pharmacist@clinic.test
- doctor1@clinic.test

Password for demo accounts:

    DemoPassword123!

These credentials are for local development only.

## Run

    flask --app src.app:app run --debug

## Tests

    pytest -q
    pytest --cov=src --cov-report=term-missing
