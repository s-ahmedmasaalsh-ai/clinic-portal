# Phase 4 Feature Traceability Report — Person 3 (Scheduling)

**Author branch:** `movdy/scheduling-fr4-fr7`
**SRS source:** `docs/phases/Phase-2 SRS.pdf` (FR4–FR7, FR10 admin consumption; NFR1, NFR3, NFR4, NFR5)
**SDD source:** `docs/phases/phase 3.pdf` (Figures 4.3, 4.4, 4.8, 4.14; WF-2, WF-3; Data Dictionary 4.4.3)

---

## 1. Phase 4 Status Summary

| Requirement | Phase 4 Status | Evidence |
|---|---|---|
| **FR4** Browse specialties & doctors | **Completed** | Directory filtered by active specialty & active accounts; empty state |
| **FR5** Submit appointment request | **Completed** | `Requested` without time; duplicate open request rejected (409 + `#id`); Admin & doctor notified |
| **FR6** Admin schedules without doctor approval & conflict prevention | **Completed** | Working-hours check + transactional doctor lock + half-open overlap check; atomic notifications |
| **FR7** Doctor & patient view scheduled appointments | **Completed** | Role-scoped pending/upcoming/past views sorted by date + read-only doctor day calendar |
| **FR10** (Admin side) Display doctor follow-up requests | **Completed (read-only display)** | Open follow-ups listed on `/admin/schedule`; safe before/after Person 4 merge |
| **FR8** Admin cancel / reschedule confirmed appointment | **Deferred to Phase 5** | Entity state machine (`cancel()`, `Rescheduled`) ready; routes/UI & notifications for FR8 scheduled for final phase |
| Request file attachments (`uploads/`) | **Deferred to Phase 5** | `uploads/` retained in `.gitignore`; no attachment table in the 15-table SDD schema |

---

## 2. Detailed Traceability Matrix

| FR / NFR | SRS Use Case & SDD Artefact | Model (Entities + Repositories + Services) | Controller | View | Tests |
|---|---|---|---|---|---|
| **FR4** | UC4; SDD Fig 4.3; WF-2 | `Specialty`/`Doctor` (P2); `WorkingHours`; `Doctor.available_slots()`; `AppointmentRepository.list_active_specialties`, `get_active_specialty`, `list_doctors`; `SchedulingService.get_specialties`, `get_doctors`, `get_directory` | `appointment.book` (`GET /appointments/book`) | `patient/doctor_list.html` | `test_get_specialties_returns_only_active_ordered`, `test_get_doctors_filters_and_excludes_inactive_accounts_and_specialties`, `test_get_doctors_empty_specialty_and_missing_specialty`, `test_get_directory_computes_next_available_day`, `test_book_page_lists_doctors_filters_specialty_and_empty_state` |
| **FR5** | UC5 (+E1 duplicate); SDD Fig 4.3; WF-2 | `Appointment`, `Notification`, `AppointmentStatus.REQUESTED`; `AppointmentRepository.find_open_request`, `lock_patient`, `add_notification`, `list_active_admin_ids`; `SchedulingService.create_request`; `DuplicateRequest(existing_id)` | `appointment.request_appointment` (`POST /appointments/request`) + `AppointmentRequestForm` | `patient/doctor_list.html` (inline 409/422 next to card) | `test_create_request_*` (7 tests), `test_concurrent_duplicate_request_only_one_created`, `test_request_appointment_success_duplicate_validation_and_no_spoofing` |
| **FR6** | UC6 (+E1 conflict); SDD Fig 4.4; G1; WF-3 | `WorkingHours.contains_slot`, `Appointment.overlaps`/`overlaps_interval`/`confirm`; index `ix_appointments_doctor_scheduled`; `AppointmentRepository.lock_doctor`, `lock_appointment`, `get_working_hours`, `list_doctor_window`, `list_pending_requests`, `list_doctor_day`; `SchedulingService.schedule`, `available_slots`, `get_doctor_day_view`; `SlotConflict`, `IllegalTransition` | `appointment.admin_schedule` (`GET /admin/schedule`), `appointment.schedule` (`POST /appointments/schedule`), `appointment.available_slots_api` (`GET /appointments/api/slots`) + `ScheduleAppointmentForm` | `admin/calendar.html`, `main.js` (slot picker only) | `test_schedule_*` (9 tests), `test_available_slots_and_day_view_skip_booked_and_past`, `test_concurrent_schedule_same_slot_only_one_wins`, `test_admin_schedule_page_*`, `test_schedule_route_*`, `test_slots_api_permissions_and_payload` |
| **FR7** | UC7 (+A1 empty); SRS 3.5 | `AppointmentRepository.list_for_patient`, `list_for_doctor`; `SchedulingService.partition_appointments`, `get_patient_appointments`, `get_doctor_appointments` | `appointment.patient_appointments` (`GET /patient/appointments`), `appointment.doctor_appointments` (`GET /doctor/appointments`) | `patient/appointments.html`, `doctor/appointments.html` | `test_patient_and_doctor_appointments_partition_sort_and_isolate`, `test_patient_and_doctor_views_empty_populated_and_isolated`, `test_doctor_view_shows_consultation_link_only_when_clinical_registered` |
| **FR10** (Admin read-only) | UC10 postcondition ("Admin sees a follow-up request"); SDD Fig 4.5 | `AppointmentRepository.list_open_follow_ups` (dynamic `follow_up_requests` mapper discovery); `SchedulingService.get_open_follow_ups` | `_follow_up_rows` adapter in `admin_schedule` | `admin/calendar.html` follow-up table | `test_open_follow_ups_empty_when_clinical_model_not_merged`, `test_open_follow_ups_filters_closed_and_maps_display_rows` |
| **NFR1** Security / RBAC & privacy | SRS NFR1; SDD G3 | Service-level actor checks (`_require_patient`, `_require_admin`, `_require_doctor`) | `@require_role(...)` + `@login_required` on every route; owner-scoped notification read; `current_user.id` only | `errors/403.html`, `errors/404.html` | `test_anonymous_*`, `test_role_matrix_denies_cross_role_pages` (9 cases), `test_access_guard_contract_with_appointment_rows`, `test_csrf_enforced_on_scheduling_posts_when_enabled` |
| **NFR4** Reliability / no double booking | SRS NFR4; SDD G1 | Single scheduling transaction; doctor row `FOR UPDATE` + in-process per-doctor mutex (SQLite dev); rollback on any domain/DB error; half-open `[start, end)` overlap rule | Returns **409** on conflict with zero partial writes | Inline error in `admin/calendar.html` | `test_schedule_rejects_overlapping_slots_and_rolls_back`, both multithreaded race tests, `test_database_errors_translate_to_conflict_and_rollback` |
| **NFR5** Maintainability / MVC / ≥70% coverage | SRS NFR5; SDD 4.1 | Clear MVC separation; controller actions ≤ ~25 lines; business rules only in entities/services; SQL only in repository | Thin HTTP translation layer | Display-only Jinja macros & loops | `pytest --cov=src`: **66 passed, 93% total coverage** (scheduling modules 96–100%) |
| **NFR3** Performance (<3s @ 100 users) | SRS NFR3 | Indexed lookup `ix_appointments_doctor_scheduled (doctor_id, scheduled_at)`; eager loading (`joinedload`/`selectinload`) avoids N+1 in directory & queues | Async JSON slot endpoint | — | Query/index design implemented; **formal 100-user load test deferred to Phase 5** (not claimed as verified). |

---

## 3. MVC Directory Reflection (Person 3 Artefacts)

```text
src/
├── models/
│   ├── entities/appointment.py               # WorkingHours, Appointment (+state machine), Notification
│   └── repositories/appointment_repository.py
├── services/scheduling_service.py            # Cross-entity rules & transaction boundaries
├── controllers/appointment_controller.py     # appointment_bp: HTTP → service → view
├── forms/appointment_forms.py                # WTForms + CSRF
├── templates/
│   ├── patient/{doctor_list,appointments}.html
│   ├── admin/calendar.html
│   ├── doctor/appointments.html
│   ├── notifications/list.html
│   ├── dashboard.html
│   ├── components/{badge,form}.html
│   └── errors/{403,404,500}.html
└── static/{css/style.css, js/main.js}
migrations/versions/c8b1b9eeea4e_add_scheduling_tables_working_hours_.py
tests/
├── fixtures/scheduling.py
├── test_services/test_scheduling_service.py
└── test_controllers/test_appointment_routes.py
```

---

## 4. Hand-off Items Scheduled for Final Phase (Phase 5)

1. **FR8 (Cancel / Reschedule):** add Admin cancel/reschedule routes reusing `Appointment.cancel()`, `ALLOWED_TRANSITIONS` (`Confirmed → Rescheduled → Confirmed`), and `SchedulingService`'s locked overlap check; mark consumed `FollowUpRequest.status = "Scheduled"`.
2. **Attachments:** if implemented, add a dedicated migration/table (not among the 15 SDD tables) and permission-checked download route; document in `design_changes.md`.
3. **MySQL deployment & NFR3 load test:** run against MySQL 8 (where `SELECT ... FOR UPDATE` on `doctors` enforces cross-process serialization) and execute a 100-concurrent-user load test before claiming NFR3 compliance.
