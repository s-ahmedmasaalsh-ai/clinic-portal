# Phase 4 Traceability — Person 3 (Scheduling)

**Branch:** `movdy/scheduling-fr4-fr7`
**My part:** FR4, FR5, FR6, FR7, and showing FR10 follow-up requests to the Admin.

---

## 1. What is finished in Phase 4 vs Phase 5

| Requirement | Status now | Notes |
|---|---|---|
| **FR4** Choose specialty and view its doctors | Done | Only active specialties and active doctor accounts show up. Empty specialties show "No doctors available". |
| **FR5** Submit an appointment request | Done | Patient picks a doctor and optional reason. Saved as `Requested` with no time. Duplicate open request is blocked. Admin and doctor get a notification. |
| **FR6** Admin sets date/time and conflicts are prevented | Done | Admin confirms directly without doctor approval. System checks working hours and overlapping appointments before saving. Patient and doctor get notified. |
| **FR7** Doctors and patients view their appointments | Done | Each user sees only their own appointments split into pending, upcoming, and past, sorted by date. Doctor also has a read-only day calendar. |
| **FR10** (Admin view) See doctor follow-up requests | Done (read-only) | Open follow-up requests appear under the admin calendar. Shows an empty state until Person 4's clinical module is merged. |
| **FR8** Admin cancel / reschedule | Phase 5 | `cancel()` and the `Rescheduled` status are ready in the model, but the routes and screens are left for the final phase. |
| Request attachments | Phase 5 | Not implemented in this phase. |

---

## 2. How each FR maps to the code and tests

| FR | Model / Repository / Service | Route (Controller + Form) | Template | Main tests |
|---|---|---|---|---|
| **FR4** | `AppointmentRepository.list_active_specialties`, `list_doctors`, `Doctor.available_slots` → `SchedulingService.get_doctors`, `get_directory` | `GET /appointments/book` (`appointment.book`) | `patient/doctor_list.html` | `test_get_specialties_*`, `test_get_doctors_*`, `test_get_directory_*`, `test_book_page_*` |
| **FR5** | `Appointment`, `Notification`, `AppointmentRepository.find_open_request`, `lock_patient` → `SchedulingService.create_request` | `POST /appointments/request` (`AppointmentRequestForm`) | `patient/doctor_list.html` (shows 409/422 inside the doctor card) | `test_create_request_*`, `test_concurrent_duplicate_request_only_one_created`, `test_request_appointment_*` |
| **FR6** | `WorkingHours.contains_slot`, `Appointment.overlaps_interval`, `confirm`, `AppointmentRepository.lock_doctor`, `find_overlapping_candidates` → `SchedulingService.schedule`, `available_slots`, `get_doctor_day_view` | `GET /admin/schedule`, `POST /appointments/schedule` (`ScheduleAppointmentForm`), `GET /appointments/api/slots` | `admin/calendar.html` + `main.js` for clicking a slot | `test_schedule_*`, `test_available_slots_*`, `test_concurrent_schedule_same_slot_only_one_wins`, `test_schedule_route_*`, `test_slots_api_*` |
| **FR7** | `AppointmentRepository.list_for_patient`, `list_for_doctor` → `SchedulingService.partition_appointments`, `get_patient_appointments`, `get_doctor_appointments` | `GET /patient/appointments`, `GET /doctor/appointments` | `patient/appointments.html`, `doctor/appointments.html` | `test_patient_and_doctor_appointments_*`, `test_patient_and_doctor_views_*`, `test_doctor_view_shows_consultation_link_*` |
| **FR10** (Admin) | `AppointmentRepository.list_open_follow_ups` → `SchedulingService.get_open_follow_ups` | Part of `GET /admin/schedule` | Follow-up table in `admin/calendar.html` | `test_open_follow_ups_*` |

---

## 3. Non-functional requirements related to my part

- **NFR1 (Security / roles):** Every route uses `@login_required` or `@require_role(...)`. Every POST form has a CSRF token. User IDs always come from `current_user.id`, never from form input. Notifications can only be marked read by their owner. Tested by `test_role_matrix_denies_cross_role_pages`, `test_anonymous_*`, and `test_csrf_enforced_on_scheduling_posts_when_enabled`.
- **NFR4 (No overlapping appointments):** Checking conflicts and confirming happen in one database transaction. On MySQL we lock the doctor row with `FOR UPDATE` first, because locking existing appointments alone does not stop two admins from booking an empty slot at the same time. On SQLite (which ignores `FOR UPDATE`) we do a no-op update on that row to take the write lock first. If anything fails we roll back. Tested with two threads booking the same slot: only one succeeds.
- **NFR5 (MVC + 70% coverage):**
  - *Entities* hold single-object rules (`overlaps_interval`, status changes).
  - *Repository* holds all SQLAlchemy queries.
  - *Service* holds rules across tables and does `commit`/`rollback`.
  - *Controller* checks the form, calls the service, and returns a page or redirect (`SlotConflict` → 409, `ValidationError` → 422).
  - *Templates* only display the data passed to them.
  - Result: `pytest --cov=src` gives **67 passed, 94% total coverage** (scheduling files are 98–99%).
- **NFR3 (Under 3 seconds with 100 users):** Added the `(doctor_id, scheduled_at)` index from the SDD and eager loading so lists don't run extra queries per row. We have **not** run a 100-user load test yet, so that check is left for Phase 5.

---

## 4. How to explain my part in the demo

1. Patient logs in, opens **Book a visit**, filters by Cardiology, and sends a request to Dr. Ahmed → row saved as `Requested`.
2. If the patient sends the same request again, the service raises `DuplicateRequest` and the page shows **409** with the existing request number.
3. Admin opens **Schedule queue**, picks the request, and clicks a free slot on the calendar. `schedule()` locks the doctor row, checks working hours, checks overlaps, sets `Confirmed`, and writes both notifications in one commit.
4. Trying the same time for another patient raises `SlotConflict` (**409**) and nothing is saved.
5. Doctor and patient open their appointment pages and see the confirmed visit.
