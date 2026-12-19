# Test Evidence — Clinic Portal

## Current verification run

Run from `clinic-portal/` with the declared dependencies installed:

```bash
PYTHONPATH=. pytest -q -p no:cacheprovider --cov=src --cov-report=term-missing
```

Latest local result on **2026-12-17 (SQLite)**:

```text
146 passed, 1 skipped, 41 warnings
TOTAL coverage: 88%
```

The skipped test is the opt-in MySQL integration smoke test. A local MySQL server
was not available for this run. The GitHub Actions workflow is configured to run
the normal SQLite suite and, with a fresh MySQL 8 service,
`tests/test_mysql_smoke.py`; a current dirty-tree MySQL result is therefore not
claimed here.

### Coverage highlights

| Area | Measured result |
|---|---|
| Total `src` coverage | 88% (NFR5 minimum: 70%) |
| Scheduling service | 93% |
| Appointment controller | 88% |
| Appointment repository | 96% |
| Clinical service | 98% |
| Dispensing service | 99% |
| Appointment entity | 97% |
| User service (FR2/FR3) | 81% |
| Attachment service | 83% |

Uncovered lines are mainly database-specific lock branches, rare error handlers,
and defensive validation paths. The opt-in MySQL smoke test is intended to
exercise migration and scheduling lock paths against a real MySQL 8 server in CI.
These are measured results, not a claim of 100% coverage.

## What the tests check

- **FR1–FR3 accounts/profiles:** patient registration, bcrypt hashes, duplicate
  emails, login lockout, admin user CRUD, staff/doctor creation, profile updates,
  deletion safeguards, and role enforcement.
- **FR4–FR8 scheduling:** active directories, duplicate requests, private
  attachments, working-hours boundaries, half-open overlap rules, cancelled and
  unscheduled appointments, role isolation, notifications, admin cancellation,
  rescheduling, conflict rollback, and concurrent scheduling.
- **FR9–FR14 clinical/pharmacy:** report validation, follow-up creation, history
  privacy, prescription issue/dispense flows, inventory versions, stock rollback,
  and audit entries.
- **FR15–FR19 lab/equipment:** status transitions, specimen custody, published
  results, role checks, equipment quantity bounds, manager updates, assets, and
  maintenance history.
- **FR20 patient records:** patient-only reports, prescriptions with dispensing
  status, published lab results, record routes, and CSV privacy/escaping.
- **Security and HTTP:** role authorization, suspended-session invalidation,
  CSRF, owner-scoped notifications/attachments, and `Cache-Control: no-store`.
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
   **Dr. Ahmed** with a reason and, optionally, a PDF/image attachment. A second
   open request is rejected.
2. Log in as `admin@clinic.test` → **Manage users** to add/edit an account →
   **Schedule queue** → select the request and confirm a free slot.
3. As the same admin, open **Manage appointments** to cancel or reschedule the
   confirmed visit; both the doctor and patient receive notifications.
4. Log in as `doctor1@clinic.test` → **My schedule** and **Notifications** show
   the visit and attachment. A report cannot be saved before the appointment
   starts.
5. Log in back as `patient@clinic.test` → **My appointments** shows the confirmed
   appointment and **My records** shows published records.
