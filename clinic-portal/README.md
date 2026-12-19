# Clinic Portal

Doctor Appointment & Patient Portal — a Flask **MVC** application for patients,
doctors, administrators, pharmacists, laboratory technicians, and equipment
managers.

The official Phase 2 scope is **FR1–FR20**. The optional bonus requirements are
kept separate and are not counted as official SRS requirements. See
[SRS and traceability](docs/SRS.md) for the requirement-by-requirement map,
[Design / MVC](docs/Design.md) for the architecture, and the
[Arabic Phase 5 final-project guide](docs/Phase-5-Final-Project.md) for the full
explanation, Person 3 scope, Bonus, demo, and TA questions.

## Features

- Patient registration and role-based login/logout, bcrypt password hashes, and
  temporary lockout after repeated failed attempts.
- Admin user management (add, view, edit, and delete/deactivate accounts),
  appointment scheduling, conflict prevention, cancellation, and rescheduling.
- Doctor profiles, specialty browsing, appointment requests visit reports, follow-up requests, prescriptions, lab requests, and equipment
  requests.
- Pharmacist prescription processing and medicine inventory management.
- Laboratory status/result workflows and equipment request/asset workflows.
- Patient-only access to their own reports, prescriptions with dispensing status,
  and published lab results.
- Role-specific dashboards, notifications, audit logging, CSRF protection, and
  `Cache-Control: no-store` on protected module responses.

## Requirements

- Python 3.11
- pip
- MySQL 8 for the deployed database, or SQLite for local development

All commands below are run from the inner `clinic-portal/` directory (the
directory containing this README).

## Setup

Create and activate a virtual environment, then install the declared dependencies:

```bash
python -m venv .venv
source .venv/bin/activate              # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r deployment/requirements.txt
```

Copy the environment template and set a strong random secret:

```bash
cp deployment/.env.example .env
```

Important settings:

| Variable | Purpose |
|---|---|
| `SECRET_KEY` | Required Flask session/CSRF secret; never commit a real value |
| `DATABASE_URL` | `sqlite:///clinic.db` locally or a MySQL 8 connection string |
| `ALLOW_DEMO_SEED` | Must be explicitly `true` only for a local/demo database |
| `ALLOW_RESERVED_TLD_EMAILS` | Allows demo `@clinic.test` addresses locally; use `false` in production |
| `SESSION_COOKIE_SECURE` | Set `true` when served over HTTPS |
| `BEHIND_PROXY` | Set `true` only behind a correctly configured proxy |

## Database migrations

The reviewed Alembic migrations are checked in.
Apply them with:

```bash
flask --app src.app:app db upgrade
```

Do not create another initial migration for an existing database. After changing
models, review a new migration and run `db upgrade`. For a disposable MySQL test
database, use a newly created database rather than a production/shared one.

## Demo data

For an explicit local/demo database only:

```bash
export ALLOW_DEMO_SEED=true
python -m deployment.seed
```

Leave `ALLOW_DEMO_SEED=false` in production. The seed is repeatable and refuses
to create known demo credentials without the opt-in.

Demo accounts (local testing only):

| Role | Email |
|---|---|
| Patient | `patient@clinic.test` |
| Admin | `admin@clinic.test` |
| Doctor — Cardiology | `doctor1@clinic.test` |
| Doctor — Dermatology | `doctor2@clinic.test` |
| Doctor — Pediatrics | `doctor3@clinic.test` |
| Pharmacist | `pharmacist@clinic.test` |
| Lab technician | `lab-technician@clinic.test` |
| Equipment manager | `equipment-manager@clinic.test` |

Password for every demo account:

```text
DemoPassword123!
```

Demo doctors work 09:00–17:00 on all seven days with 30-minute visits. Never use
these credentials for a real deployment.

## Run

```bash
flask --app src.app:app run --debug
```

Open the local URL printed by Flask. A short role-based walkthrough is in
[deployment/run_instructions.md](deployment/run_instructions.md).

### Suggested demo flow

1. **Patient:** register or log in, choose a specialty/doctor, submit an appointment request.
2. **Admin:** open **Manage users** to add/edit a staff account; open **Schedule
   queue**, select the request, and confirm a free slot. Use **Manage
   appointments** to cancel or reschedule a confirmed visit.
3. **Doctor:** open **My profile** to update specialty/profile data, then use
   **My schedule** for the visit report, prescription, and support requests.
4. **Pharmacist / Lab technician / Equipment manager:** process their respective
   queues and inventory/assets.
5. **Patient:** open **My records** to see only their own reports, prescription
   status, and published lab results.

## Current scope note

Appointment requests are implemented, but private file attachments are not part
of this checkout. The prior upload/download description was removed because
there is no corresponding route, service, or model in the current source. Check
[implementation scope](docs/implementation_scope.md) against the approved PDFs
before treating attachments as in-scope.

## MVC structure

```text
src/
├── controllers/          # Flask blueprints, HTTP handling, forms, guards
│   └── forms/
├── models/
│   ├── entities/         # SQLAlchemy domain models and entity rules
│   ├── repositories/     # Database queries
│   └── services/         # Business rules, permissions, transactions
├── view/
│   ├── templates/        # Jinja views by role and shared components
│   └── static/           # CSS and JavaScript
├── config.py
└── app.py
```

Controllers do not contain the scheduling, clinical, pharmacy, lab, or equipment
business rules. Those rules live in services; persistence lives in repositories;
Jinja templates only render data supplied by controllers. See
[Design / MVC](docs/Design.md).

## Tests and measured verification

Run the SQLite suite:

```bash
PYTHONPATH=. pytest -q -p no:cacheprovider
```

Run it with coverage:

```bash
PYTHONPATH=. pytest -q -p no:cacheprovider --cov=src --cov-report=term-missing
```

Latest local measurement on **2026-12-19**: **216 passed, 1 skipped**. Controller
coverage is **91.30%** and repository coverage is **94.18%**, each measured by a
separate scoped coverage run with an 80% threshold. This is SQLite evidence, not
a claim of whole-project coverage or a MySQL guarantee. The skipped test is the
opt-in MySQL smoke test; no local MySQL server was available.

For a disposable MySQL 8 database, the integration smoke test can be run with:

```bash
TEST_MYSQL=1 \
TEST_DATABASE_URL='mysql+pymysql://user:password@127.0.0.1:3306/clinic_test' \
PYTHONPATH=. pytest -q -p no:cacheprovider tests/test_mysql_smoke.py
```

See [test evidence](docs/test_evidence.md) for the test areas and
[the CI workflow](../.github/workflows/clinic-portal.yml) for SQLite/MySQL CI.

## Documentation and deliverable files

- [Arabic Phase 5 final-project guide](docs/Phase-5-Final-Project.md)
- [Official SRS implementation map](docs/SRS.md)
- [MVC design and current project structure](docs/Design.md)
- [Clinical/pharmacy integration contract](docs/integration_contract.md)
- [Run instructions and demo walkthrough](deployment/run_instructions.md)
- [Test evidence](docs/test_evidence.md)
- [Implementation scope](docs/implementation_scope.md)
- [Design changes](docs/design_changes.md)
- Source code: `src/`
- Schema migrations: `migrations/versions/`
- Seed/configuration: `deployment/seed.py`, `deployment/.env.example`
- Tests: `tests/`

The consolidated Arabic Phase 5 guide is
[docs/Phase-5-Final-Project.md](docs/Phase-5-Final-Project.md). Its Bonus section
is optional and is not part of the official FR1–FR20 scope. Proposed allergy
FR23 is also not an approved official requirement.
