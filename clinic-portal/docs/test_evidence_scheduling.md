# Test Evidence — Clinic Portal

## Current review-hardening run

Run from `clinic-portal/` with the declared dependencies installed:

```bash
PYTHONPATH=. pytest -q -p no:cacheprovider --cov=src --cov-report=term-missing
```

Result on 2026-12-17 (SQLite):

```text
126 passed, 1 skipped, 37 warnings
TOTAL coverage: 91%
```

The skipped test is the opt-in MySQL integration smoke test. The GitHub Actions
workflow runs the normal SQLite suite and, with a fresh MySQL 8 service, runs
`tests/test_mysql_smoke.py`. A local MySQL server was not available for this
run; do not treat the SQLite result as live MySQL validation.

### Coverage highlights

| Area | Current result |
|---|---|
| Scheduling service | 98% |
| Appointment controller | 98% |
| Appointment repository | 96% |
| Clinical service | 98% |
| Dispensing service | 99% |
| Appointment entity | 98% |

The remaining uncovered lines include database-specific lock branches and
rare error handlers. The MySQL smoke test is intended to exercise the migration
and scheduling lock paths against a real MySQL 8 server in CI.

## What the tests check

- **FR4–FR7 scheduling:** active directories, duplicate requests, working-hours
  boundaries, half-open overlap rules, cancelled/unscheduled appointments,
  role isolation, pending/upcoming/past ordering, and notifications.
- **Concurrency:** two-thread scheduling and duplicate-request races, plus
  conditional dispensing updates and stock debits.
- **Clinical/pharmacy:** report validation, future-visit rejection, prescription
  issue/dispense flows, inventory versions, and audit entries.
- **Lab/equipment:** status transitions, specimen custody, completed-result
  queue visibility, role checks, and bounded equipment input.
- **Security and HTTP:** role authorization, suspended-session invalidation,
  CSRF, owner-scoped notifications, CSV escaping, and `Cache-Control: no-store`.
- **Migrations and seed:** schema upgrade/check, downgrade/re-upgrade preservation,
  repeatable demo seeding, and explicit demo-seed opt-in protection.

## Quick demo for the TA

Use only a local/demo database for the seed step:

```bash
cp deployment/.env.example .env   # put any SECRET_KEY
flask --app src.app:app db upgrade
ALLOW_DEMO_SEED=true python -m deployment.seed
flask --app src.app:app run --debug
```

All demo accounts use password `DemoPassword123!`:

1. Log in as `patient@clinic.test` → **Book a visit** → Cardiology → request
   **Dr. Ahmed** with a reason. A second open request is rejected.
2. Log in as `admin@clinic.test` → **Schedule queue** → select the request and
   confirm a free slot.
3. Log in as `doctor1@clinic.test` → **My schedule** and **Notifications** show
   the visit. A report cannot be saved before the appointment starts.
4. Log in back as `patient@clinic.test` → **My appointments** shows the confirmed
   appointment and published records.
