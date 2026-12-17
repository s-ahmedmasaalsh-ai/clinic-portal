# Design Notes & Changes During Implementation

## Person 3 — Scheduling (`movdy/scheduling-fr4-fr7`)

1. **`Appointment.id` / `Notification.id` attribute names.**
   In the database the PK columns are `appointment_id` and `notification_id` like the ER diagram. In Python I named the attributes `.id` (`id = db.Column("appointment_id", ...)`) because Person 2's `AccessGuard` already queries `Appointment.id`.

2. **`duration_minutes` on `appointments`.**
   The ER diagram has `doctors.consultation_minutes` but no end time on `appointments`. I save a copy of the doctor's visit length when the admin confirms, so old bookings don't shift if the doctor edits their profile later. `end_at` is `scheduled_at + duration_minutes`.

3. **Overlap rule.**
   One method (`Appointment.overlaps_interval`) checks `start < existing.end_at and existing.scheduled_at < end`. Back-to-back visits (`10:00–10:30` and `10:30–11:00`) are allowed. Cancelled appointments don't block slots.

4. **Locking the doctor row before checking conflicts.**
   Locking existing overlapping rows isn't enough when the doctor has no appointments yet. So `schedule()` locks the doctor row first inside the transaction, then checks working hours and overlaps, then commits. On MySQL this uses `SELECT ... FOR UPDATE`. SQLite ignores `FOR UPDATE`, so on SQLite `lock_doctor()` runs a no-op update on that row to take the write lock first. Both cases are covered by the two-thread tests.

5. **What counts as a duplicate request (UC5-E1).**
   Only an existing `Requested` row for the same patient and doctor blocks a new request. Once it is confirmed, completed, or cancelled, it isn't a pending request anymore.

6. **Notifications when a request is created.**
   SRS UC5 says notify the Admin; SDD Fig 4.3 says two notification rows (Admin and doctor). I notify all active admins plus the doctor.

7. **Reading FR10 follow-ups before Person 4 merges.**
   `list_open_follow_ups()` uses `try: from src.models.entities.clinical import FollowUpRequest` and returns `[]` on `ImportError`, so the admin page works even before `clinical.py` is written.

8. **Small repo cleanups.**
   - Deleted the duplicate misspelled `src/models/repisitories/` folder (nothing imported it).
   - Renamed `src/forms/__ini__.py` to `__init__.py`.
   - Added `src/static/css/style.css` (left Person 1's empty `sltye.css` alone).

9. **Fix for `@clinic.test` demo logins.**
   WTForms `Email()` uses `email-validator` 2.x, which rejects `.test` domains by default, so none of the seeded demo accounts could log in. `PortalEmail` allows reserved test domains when `ALLOW_RESERVED_TLD_EMAILS=true` (set to `false` in production).

## Clinical / Pharmacy — FR9–FR14

- Diagnosis is mandatory alongside severity and notes (SDD Fig. 4.5 and SRS UC9). One report per appointment (SDD Fig. 4.14), one prescription per report (SRS class diagram). Follow-up uses the same unique appointment key as the report to preserve the scheduling contract.
- FR13 finalizes once from `New` (UC13). Full, partial or zero quantities give the three final status labels. An invalid debit rolls back; the pharmacist must resubmit the actual available quantities, including explicit zero for unavailable items. Partial or unavailable outcomes notify the author. The clinical stock ledger records per-line debits; inventory corrections change the current quantity with optimistic version checking. See [the integration contract](integration_contract.md) for transaction details and tested databases.
- Medicine remove means deactivate (SDD §4.4); no hard delete or renaming, so issued lines retain their catalogue references. The new revision only creates clinical/pharmacy tables and leaves scheduling tables intact.
- FR11 Lab and FR20 view are integration dependencies, not replacement implementations.
- Proposed FR23 is **not implemented**. If approved, add a patient-owned aggregate, scoped read/write services using the existing doctor–patient guard, and WTForms/CSRF for patient writes in a separate change. See the [proposed addendum](srs_addendum.md); no changes to the original SRS/SDD PDFs.
