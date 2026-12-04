# Test Evidence — Person 3 (Scheduling)

## Command

Run from `clinic-portal/`:

```bash
PYTHONPATH=. pytest -q --cov=src --cov-report=term-missing
```

## Result

```text
67 passed in 7.89s
TOTAL coverage: 94%   (was 76% on main before my branch; NFR5 minimum is 70%)
```

| File | Coverage |
|---|---|
| `src/exceptions.py` | 100% |
| `src/forms/appointment_forms.py` | 100% |
| `src/services/access_guard.py` | 100% |
| `src/models/entities/appointment.py` | 99% |
| `src/models/repositories/appointment_repository.py` | 98% |
| `src/services/scheduling_service.py` | 99% |
| `src/controllers/appointment_controller.py` | 98% |

(The few uncovered lines are the MySQL-only branches of `lock_doctor`/`lock_patient` and rare error handlers.)

## What the tests check

- **FR4:** inactive specialties/doctors hidden, filter by specialty, empty specialty message, unknown specialty → 404, next available day.
- **FR5:** saves `Requested`, notifies admin + doctor, duplicate request → 409 with `#id` and rollback, ignores any `patient_id` sent in the form, reason max 500 chars.
- **FR6:** confirms inside working hours, notifies patient + doctor, rejects overlaps (same start, partial overlap earlier/later) → 409 with rollback, allows back-to-back slots, allows reusing a cancelled slot, rejects outside hours / day off / past dates → 422, rejects scheduling twice → 409.
- **Concurrency:** two threads scheduling the same slot → one succeeds and one gets `SlotConflict`. Two threads requesting the same doctor for the same patient → one row created.
- **FR7:** pending/upcoming/past sorting, patients and doctors only see their own rows, consultation button only shows once `clinical.consultation` exists.
- **FR10:** empty before clinical merge; shows `Pending`/`Open` and hides `Scheduled`/`Cancelled`.
- **Security:** anonymous users redirected to login, wrong role → 403 + audit log, reading another user's notification → 404, POST without CSRF token when CSRF is on → 400.
- **Migrations & seed:** `upgrade` → `downgrade base` → `upgrade head` → `flask db check` passes. Running `deployment.seed` twice still leaves 21 working-hours rows (3 doctors × 7 days).

## Quick demo for the TA

```bash
cp deployment/.env.example .env   # put any SECRET_KEY
flask --app src.app:app db upgrade
python -m deployment.seed
flask --app src.app:app run --debug
```

All demo accounts use password `DemoPassword123!`:

1. Login as `patient@clinic.test` → **Book a visit** → Cardiology → request **Dr. Ahmed** with a reason. Try requesting him again to see the duplicate error.
2. Login as `admin@clinic.test` → **Schedule queue** → select the request → click a green free slot tomorrow → **Confirm appointment**.
3. Request Dr. Ahmed from a second patient account and try the same slot → "Time already booked". Try `07:00` → "outside working hours".
4. Login as `doctor1@clinic.test` → **My schedule** and **Notifications** show the visit.
5. Login back as `patient@clinic.test` → **My appointments** shows `Confirmed` with the date/time and room A101.
