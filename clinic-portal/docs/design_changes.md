# Design Changes & Implementation Clarifications Log

Shared log for approved implementation refinements relative to Phase 3 SDD.

---

## Person 3 — Scheduling (`movdy/scheduling-fr4-fr7`, 2026-12-04)

1. **Primary-key attribute naming (`appointments`, `notifications`).**
   Physical columns follow ER Figure 4.14 (`appointment_id`, `notification_id`), while Python attributes are named `.id` (`id = db.Column("appointment_id", ...)`). This satisfies Person 2's existing `AccessGuard` (`db.select(Appointment.id)`) and `BaseRepository` without altering the physical schema.

2. **Visit duration snapshot (`appointments.duration_minutes`, `updated_at`).**
   `doctors.consultation_minutes` defines slot length, but the ER table listed no end column. Storing `duration_minutes` at confirmation time makes `[scheduled_at, end_at)` stable even if a doctor's profile changes later, and keeps overlap checks exact and index-friendly via `ix_appointments_doctor_scheduled (doctor_id, scheduled_at)`. `updated_at` supports auditing/debugging.

3. **Overlap rule implemented once in the entity (G2).**
   SDD mentions `Appointment.overlaps(other)`. Both scheduling and `Doctor.available_slots(day)` delegate to `Appointment.overlaps_interval(start, end)` using half-open intervals (`[10:00, 10:30)` does **not** conflict with `[10:30, 11:00)`). The repository narrows candidates via the `(doctor_id, scheduled_at)` index; the entity decides overlap.

4. **Concurrency strategy (G1 / NFR4) — closing the phantom-insert gap.**
   Locking only existing overlapping rows is insufficient when no appointment exists yet. `SchedulingService.schedule` therefore:
   - Locks the **doctor row first** (`SELECT ... FROM doctors WHERE user_id = ? FOR UPDATE` on MySQL/InnoDB), serializing all scheduling for that doctor across processes;
   - Also holds a per-doctor in-process `RLock` so concurrent threads on SQLite (which ignores `FOR UPDATE`) in the single-process monolith (SDD 3.2) are deterministic;
   - Re-checks `Requested` status and overlaps under lock, commits status + notifications + audit atomically, and rolls back on any failure.

5. **Duplicate request definition (UC5-E1).**
   "Pending/open request" is interpreted literally as `status = 'Requested'` for the same `(patient_id, doctor_id)`. Once an appointment is `Confirmed`, `Completed`, or `Cancelled`, it is no longer a pending request.

6. **Notifications on request (SDD Fig 4.3 vs SRS UC5).**
   SRS UC5 step 5 says "notifies the Admin"; SDD Fig 4.3 postcondition states two notification rows (Admin and doctor). Implemented: every active Admin receives a row (1 row with single seeded admin) + the chosen doctor receives a row.

7. **Decoupled FR10 display before Person 4 merges.**
   `AppointmentRepository.list_open_follow_ups()` resolves the `follow_up_requests` mapper from `db.Model.registry` at call time rather than importing `clinical.py` at module load. Before Person 4 merges, Admin sees an empty state instead of an import error.

8. **Repository/package housekeeping.**
   - Removed unreferenced duplicate package `src/models/repisitories/` (all code imports `src.models.repositories`).
   - Renamed `src/forms/__ini__.py` → `src/forms/__init__.py`.
   - Added `src/static/css/style.css` per SDD 4.4.2 (left Person 1's empty `sltye.css` untouched).
   - Shared template macros created in existing placeholder files `components/badge.html` and `components/form.html`.

9. **Demo login fix (`ALLOW_RESERVED_TLD_EMAILS`).**
   WTForms `Email()` (backed by `email-validator` 2.x) rejects reserved `.test` TLDs, preventing all seeded `@clinic.test` demo accounts from logging in. Added `PortalEmail` honoring `ALLOW_RESERVED_TLD_EMAILS` (`true` in local `.env.example`, should be `false` in production).
