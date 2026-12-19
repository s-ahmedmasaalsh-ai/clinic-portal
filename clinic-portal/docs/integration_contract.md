# Clinical and pharmacy integration contract

## Scope and traceability

Sources: [Phase 2 SRS](phases/Phase-2%20SRS.pdf), UC9–UC14 and NFR1/NFR4; [Phase 3 SDD](phases/phase%203.pdf), figs. 4.5–4.6, 4.12–4.14 and §4.4.3. Neither PDF was modified.

| Requirement | Implementation | Status / boundary |
|---|---|---|
| FR9 / UC9 | `ClinicalService.save_report`, consultation form, unique appointment/report | Complete; owner only, `Confirmed` → `Completed`, severity/diagnosis/notes required |
| FR10 / UC10 | `FollowUpRequest`, existing admin calendar | Complete for the requested creation/visibility scope; admin scheduling/closing the follow-up itself is a separate scheduling-module task |
| FR11 / UC11 | `doctor_history`, `AccessGuard`, history template, `LabService.list_published_results` | Complete; reports, prescriptions, and published lab results are integrated behind the doctor–patient guard |
| FR12 / UC12 | `issue_prescription`, active catalogue, prescription builder | Complete; one prescription per completed visit report, 1–20 distinct active medicine lines |
| FR13 / UC13 | `process_prescription`, pharmacy queue, movements, notification, doctor history, patient records | Complete end-to-end; dispensing status is visible to the doctor and patient. SQLite contention tested; live MySQL contention is covered by the opt-in CI smoke path, not claimed locally. |
| FR14 / UC14 | inventory add/list/update/deactivate, version checks | Complete; deactivate rather than delete so historical prescriptions stay readable |
| Proposed FR23 | None | Awaiting team approval, not in the original SRS; see the unapproved-proposal note in the [Phase 5 guide](Phase-5-Final-Project.md) |

## Data model and scheduling

| Table / entity | Keys and relationships |
|---|---|
| `visit_reports` / `VisitReport` | `appointment_id` unique FK → `appointments.appointment_id`; `author_id` FK → `doctors.user_id`. Has zero or one `prescription`. Patient is derived from the appointment. |
| `follow_up_requests` / `FollowUpRequest` | `appointment_id` unique FK → `appointments.appointment_id`; relates to the report via their shared unique appointment ID. `appointment` is available for the admin view. Starts `Pending`, with a positive `interval_days`. |
| `prescriptions` / `Prescription` | `report_id` unique FK → `visit_reports.id`; `dispensed_by` nullable FK → `users.id`; stores `issued_at`/`processed_at` and status. |
| `prescription_items` / `PrescriptionItem` | `prescription_id` FK with cascade; `medicine_id` restricted FK → `medicines.id`; unique `(prescription_id, medicine_id)`; dose, duration, prescribed `quantity`, actual `dispensed_quantity`. |
| `medicines` / `Medicine` | `name_key` is the unique case-folded catalogue name; `stock_quantity`, `is_active`, `version`; SDD price/low-stock fields default to zero and are not managed by FR14. |
| `stock_movements` / `StockMovement` | Unique `prescription_item_id` FK → `prescription_items.id`; one positive debit record per actually dispensed line. No debit for zero units. |

A saved report, `Appointment.mark_completed()` and the optional follow-up commit together. `SchedulingService.get_open_follow_ups()` and `admin/calendar.html` are unchanged: admins see `follow_ups` with `appointment_id`, `patient_name`, `doctor_name`, `interval_days`, `status`, not clinical notes. The existing scheduling filter excludes `Scheduled`, `Completed`, `Cancelled`, `Closed`.

## Service API

Use request-authenticated, database-loaded `User` objects as actors, never client-supplied IDs/roles. Command methods own the session commit/rollback boundary; do not call with unrelated pending writes. Returned ORM objects are for read/use within the app context, not direct JSON serialization. Errors: `AccessDenied`/403, `NotFound`/404, `Conflict` or `IllegalTransition`/409, `ValidationError`/422. Existing `AccessGuard` raises HTTP `Forbidden` for an unrelated doctor and commits its audit event before medical reads.

| Method | Result / permission |
|---|---|
| `ClinicalService.consultation(doctor, appointment_id)` | `(Appointment, VisitReport or None)`; active owner only |
| `ClinicalService.save_report(doctor, appointment_id, *, severity, diagnosis, notes, follow_up_needed=False, interval_days=None)` | `VisitReport`; active owner of a confirmed appointment; interval required only if checked |
| `ClinicalService.doctor_history(doctor, patient_id)` | `PatientHistory(records, lab_results)`; active doctor with an existing appointment with that patient, using current `AccessGuard` (any status per NFR1 and that guard) |
| `ClinicalService.patient_records(patient)` | `ClinicalRecords(reports, prescriptions)`; active patient, scope comes from `patient.id` only; no argument for a different subject |
| `DispensingService.catalogue(doctor)` | List of active `Medicine` rows (including zero stock); active doctor |
| `DispensingService.prescribing_visit(doctor, appointment_id)` | `(Appointment, VisitReport)` after ownership, `Completed`, author and no-existing-prescription checks |
| `DispensingService.issue_prescription(doctor, appointment_id, lines)` | `Prescription` in `New`; `lines` is a sequence of `PrescriptionLine(medicine_id, dose, duration_days, quantity)` |
| `DispensingService.queue(pharmacist)` / `get_prescription(pharmacist, prescription_id)` | List of `Prescription` rows (New first) / one prescription or 404; active pharmacist only |
| `DispensingService.process_prescription(pharmacist, prescription_id, quantities)` | Closed `Prescription`; `quantities` maps every item ID to the actual units dispensed, including zero |
| `DispensingService.inventory(pharmacist)` / `add_medicine(pharmacist, *, name, stock_quantity)` | List of active/inactive `Medicine` rows / new `Medicine` |
| `DispensingService.change_stock(pharmacist, medicine_id, *, version, stock_quantity)` / `deactivate_medicine(pharmacist, medicine_id, *, version)` | `None` on success; stale/inactive revisions return 409; no physical delete |

### FR20 implementation

`PatientRecordsService.get_records(patient_id)` builds display-only reports,
prescriptions, and published lab results for the authenticated patient. The
`patient_records` controller requires `ROLE_PATIENT`; `/patient/records` and the
CSV export use `current_user.id`, while `/patient/records/<patient_id>` rejects a
different subject. The template escapes display fields and the controller sets
`Cache-Control: no-store`.

Both clinical collections are newest first. `prescription.status` exposes the
four SRS labels; items expose medicine, dose, duration, prescribed quantity, and
dispensed quantity. Lab results include only published values and safe specimen
event labels/timestamps.

### Lab integration (FR11 and FR17)

`clinical_controller.patient_history` passes `LabService()` to
`ClinicalService`, so the history includes `LabService.list_published_results`.
That service checks the doctor–patient relationship and returns only published
results. The patient records service independently scopes lab results to the
authenticated patient; internal staff notes and specimen custody details are not
exposed. `None` in the clinical history means no lab adapter was supplied, while
`()` means the adapter returned no published records.

### Dispensing state and concurrency

All four SRS labels are shown. A `New` prescription can be finalized **once**: full quantities → `Dispensed`, some units → `Partially Dispensed`, all zero → `Unavailable`. A partial or unavailable final outcome adds a notification to the prescribing doctor in the same transaction. No retries against a finalized prescription can debit stock. The SDD strict stock check applies to each requested debit: stale, insufficient or inactive stock returns 409 and rolls back all writes; the pharmacist can review stock and explicitly record the actual (possibly zero) amounts. No auto-substitution, reopening, or prescription correction is part of this change.

An atomic `UPDATE ... WHERE status = 'New'` claims the prescription; atomic `UPDATE ... WHERE is_active AND stock_quantity >= qty` debits unique medicine rows in ID order. A stock edit/deactivation must match the displayed version, which also increments on dispense. The database `CHECK`s and FK constraints are enabled on SQLite and present in MySQL DDL; SQLite uses a write lock for overlapping report/issue operations, while the MySQL path uses `FOR UPDATE` and should use InnoDB. Verified with two concurrent SQLite connections (same prescription; different prescriptions competing for the same stock), rollback after an earlier debit and duplicate POST. MySQL was not exercised against a live server.

## HTTP / Jinja contract

All write routes use Flask-WTF and global CSRF. The application uses `no-store` for clinical/pharmacy responses. Paths are relative to the app root.

| Endpoint (method, path) | Role | Template / variables |
|---|---|---|
| `clinical.consultation` GET/POST `/clinical/consultation/<appointment_id>` | Owner doctor | `doctor/report_form.html`: `appointment`, `report`, `form`, `error_message` |
| `clinical.patient_history` GET `/clinical/patients/<patient_id>/history` | Related doctor | `doctor/patient_history.html`: `patient_id`, `history` |
| `clinical.prescription` GET/POST `/clinical/consultation/<appointment_id>/prescription` | Owner doctor | `doctor/prescription_form.html`: `appointment`, `appointment_id`, `form`, `catalogue`, `max_items`, `error_message`; on a guard conflict, `form=None` and visit ID only |
| `pharmacy.queue` GET `/pharmacy/prescriptions` | Pharmacist | `pharmacy/pharmacy_queue.html`: `prescriptions` |
| `pharmacy.process` GET/POST `/pharmacy/prescriptions/<prescription_id>` | Pharmacist | same template: `prescription`, `form`, `can_process`, `error_message`; POST `quantity_<item_id>` for each line |
| `pharmacy.inventory` GET/POST `/pharmacy/inventory` | Pharmacist | `pharmacy/inventory.html`: `medicines`, `add_form`, `stock_forms`, `remove_forms`, `error_message` |
| `pharmacy.change_stock` POST `/pharmacy/inventory/<medicine_id>/stock` | Pharmacist | same inventory page on validation/conflict; prefixed `stock-<id>` form |
| `pharmacy.deactivate_medicine` POST `/pharmacy/inventory/<medicine_id>/deactivate` | Pharmacist | same inventory page on validation/conflict; prefixed `remove-<id>` form |

Successful writes redirect with 303 (the existing appointment-request redirect uses Flask's default 302). No allergy tables/routes are added because FR23 is only a proposal.

Current web entry points are `/admin/users`, `/admin/schedule`, `/appointments/schedule`,
`/clinical/consultation/<appointment_id>`, `/pharmacy/prescriptions`, and
`/patient/records`. There are no `/admin/appointments` or appointment-attachment
routes in the current route map. The checked-in linear migration head is
`b7d4e2a91c60`; see `migrations/versions/` before upgrading an existing database.
The optional FR5 attachment question is recorded in `implementation_scope.md`.
