# FR8 - Admin cancel / reschedule (implemented)

Source: Phase 2 SRS, FR8 and UC8, plus the request-lifecycle state machine in section 3.5.
Actor: Admin. Precondition: the appointment is an active confirmed booking.

## Routes

| Method | Path | Role | Form |
|---|---|---|---|
| POST | `/appointments/<appointment_id>/cancel` | admin | `CancelAppointmentForm` |
| POST | `/appointments/<appointment_id>/reschedule` | admin | `RescheduleAppointmentForm` |

Both are listed in a new "Confirmed appointments (FR8)" table at the bottom of
`/admin/schedule`, next to the existing request queue and doctor calendar.
Both posts are CSRF protected and return 403 for any other role.

## Rules enforced in `SchedulingService`

- Only a confirmed booking can be cancelled or moved. `Completed`, `Cancelled`
  and `Requested` rows are rejected with 409 (SRS E1).
- A new time must be in the future, inside the doctor's working hours and must
  not overlap another confirmed appointment. The appointment being moved is
  excluded from its own overlap check. Conflict returns 409, invalid input
  returns 422, missing appointment returns 404.
- The booked duration is kept, so the end time moves with the start time.
- The patient and the doctor each get a notification, and an audit row is
  written (`appointment_cancelled` / `appointment_rescheduled`).
- The doctor row is locked before the change, the same way FR6 prevents double
  booking.

## State machine note

Rescheduling runs `Confirmed -> Rescheduled -> Confirmed` inside one
transaction, so the row ends as `Confirmed` at the new time.

Reason: the SRS state machine allows `Rescheduled --> Confirmed`, and the rest
of the application (FR9 visit report in `clinical_service`, and the doctor's
"Open consultation" link) only accepts `Confirmed` appointments. If the row
were left in `Rescheduled`, a moved appointment could never receive a visit
report. If the team prefers the literal UC8 postcondition ("Appointment is
Cancelled or Rescheduled"), it needs one extra condition in
`clinical_service.can_save_report` / `save_report` and in
`doctor/appointments.html`.

## Out of scope

- Cancelling a `Requested` appointment. The state diagram has
  `Requested --> Cancelled : admin cancels`, but UC8's precondition is
  `Confirmed`, so this change does not expose it. It needs a team decision.
- No database migration: the `Rescheduled` status and the columns already
  existed.

## Files

- `src/models/entities/appointment.py` - `Appointment.reschedule()`
- `src/models/repositories/appointment_repository.py` - `list_scheduled_appointments()`
- `src/models/services/scheduling_service.py` - `get_scheduled_appointments()`,
  `cancel_appointment()`, `reschedule_appointment()`, and the two small shared
  checks `_check_duration()` / `_check_slot()` that `schedule()` (FR6) uses too
- `src/controllers/forms/appointment_forms.py` - the two new forms
- `src/controllers/appointment_controller.py` - the two routes, admin page data
- `src/view/templates/admin/calendar.html` - the FR8 table
- `tests/test_services/test_fr8_scheduling.py` - service tests
- `tests/test_controllers/test_fr8_routes.py` - route and CSRF tests

## Tests

    PYTHONPATH=. pytest -q

Full suite: 152 passed, 1 skipped (the MySQL smoke test skips itself when no
database is given).

The MySQL smoke test is opt-in and needs a disposable MySQL 8 server:

    TEST_MYSQL=1 \
    TEST_DATABASE_URL=mysql+pymysql://user:password@127.0.0.1:3306/clinic_test \
    PYTHONPATH=. pytest -q tests/test_mysql_smoke.py

It runs the real Alembic migrations and the scheduling lock path against MySQL.
Verified locally on MySQL 8.0.46 (fresh database): 1 passed.
