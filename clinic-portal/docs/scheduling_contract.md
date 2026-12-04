# Scheduling Module Integration Contract (Person 3 — `movdy`)

Branch: `movdy/scheduling-fr4-fr7`
Scope: **FR4, FR5, FR6, FR7** + **read-only Admin display of FR10 follow-up requests** + in-app notifications.

---

## 1. Contract for Person 4 (Clinical + Pharmacy)

Import entities from `src.models.entities.appointment`:

```python
from src.models.entities.appointment import Appointment, AppointmentStatus
```

### `Appointment` fields

| Python attribute | DB column | Type | Notes |
|---|---|---|---|
| `id` | `appointment_id` | `int` PK | `.id` keeps compatibility with `AccessGuard` & `BaseRepository` |
| `patient_id` | `patient_id` | `int` FK → `users.id` | Not null |
| `doctor_id` | `doctor_id` | `int` FK → `doctors.user_id` | Same value as doctor's `User.id` |
| `admin_id` | `admin_id` | `int` FK → `users.id` | `None` until Admin schedules |
| `requested_at` | `requested_at` | `datetime` | UTC naive (`datetime.utcnow`) |
| `scheduled_at` | `scheduled_at` | `datetime` (nullable) | `None` while `Requested` |
| `duration_minutes` | `duration_minutes` | `int` (nullable) | Snapshot of `Doctor.consultation_minutes` at scheduling |
| `status` | `status` | `str(20)` | `Requested` / `Confirmed` / `Rescheduled` / `Completed` / `Cancelled` |
| `reason` | `reason` | `str(500)` (nullable) | Optional patient reason |

Relationships: `appointment.patient` (`User`), `appointment.doctor` (`Doctor`, so `appointment.doctor.user.name`), `appointment.admin` (`User`).
Computed helpers: `appointment.end_at`, `appointment.effective_duration_minutes`, `appointment.blocks_slot()`, `appointment.overlaps(other)`, `appointment.overlaps_interval(start, end)`.

### Completing an appointment in `ClinicalService` (FR9)

When saving a visit report, **do not assign `appointment.status` directly**. Call the state-machine method inside your transaction:

```python
if appointment.doctor_id != current_user.id:
    raise AccessDenied("Only the owning doctor can write this report.")
if appointment.status != AppointmentStatus.CONFIRMED.value:
    raise IllegalTransition("Report requires a Confirmed appointment.")
# ... validate & flush VisitReport ...
appointment.mark_completed()  # raises IllegalTransition if not Confirmed
db.session.commit()
```

### `FollowUpRequest` expected by Admin calendar (FR10)

`SchedulingService.get_open_follow_ups()` discovers the mapped class whose `__tablename__ == "follow_up_requests"` dynamically (zero import-time coupling — scheduling works before and after `clinical.py` merges).

Recommended definition in `src/models/entities/clinical.py`:

```python
class FollowUpRequest(db.Model):
    __tablename__ = "follow_up_requests"
    id = db.Column(db.Integer, primary_key=True)
    appointment_id = db.Column(db.Integer, db.ForeignKey("appointments.appointment_id"), nullable=False)
    interval_days = db.Column(db.Integer, nullable=True)
    status = db.Column(db.String(20), nullable=False, default="Pending")
    appointment = db.relationship("Appointment")  # optional but enables patient/doctor names
```

- **Shown in Admin queue:** any status except `Scheduled`, `Completed`, `Cancelled`, `Closed` (use `"Pending"` for new items).
- When Admin later consumes a follow-up (Phase 5 / FR8), set `status = "Scheduled"`.

---

## 2. Routes (all POSTs CSRF-protected)

| Method | Route | Endpoint | Allowed role | Success | Domain errors |
|---|---|---|---|---|---|
| GET | `/appointments/book?specialty_id=` | `appointment.book` | `patient` | 200 `patient/doctor_list.html` | 404 unknown specialty |
| POST | `/appointments/request` | `appointment.request_appointment` | `patient` | 302 → `appointment.patient_appointments` | 409 `DuplicateRequest` (shows `#id`), 422 validation, 404 doctor |
| GET | `/admin/schedule?request_id=&doctor_id=&date=` | `appointment.admin_schedule` | `admin` | 200 `admin/calendar.html` | 400 bad date |
| POST | `/appointments/schedule` | `appointment.schedule` | `admin` | 302 → `appointment.admin_schedule` | 409 `SlotConflict`/`IllegalTransition`, 422 outside hours/past, 404 request |
| GET | `/appointments/api/slots?doctor_id=&date=` | `appointment.available_slots_api` | `admin`, own `doctor` | 200 JSON `{"doctor_id", "date", "slots": ["YYYY-MM-DDTHH:MM", ...]}` | 400, 403, 404 |
| GET | `/patient/appointments` | `appointment.patient_appointments` | `patient` | 200 `patient/appointments.html` | — |
| GET | `/doctor/appointments?date=` | `appointment.doctor_appointments` | `doctor` | 200 `doctor/appointments.html` | 400 bad date |
| GET | `/notifications?filter=unread` | `appointment.notifications` | any logged-in | 200 `notifications/list.html` | — |
| POST | `/notifications/<id>/read` | `appointment.mark_notification_read` | owner | 302 → notifications | 404 if not owner |
| POST | `/notifications/read-all` | `appointment.mark_all_notifications_read` | any logged-in | 302 → notifications | — |

Identity is always taken from `current_user.id`; form-supplied `patient_id`/`admin_id` values are never trusted.

---

## 3. Template Context for Person 1 (Frontend)

Shared macros:
- `{% from "components/badge.html" import status_badge %}` → `{{ status_badge(appt.status) }}`
- `{% from "components/form.html" import field_errors, text_field %}`
- Global context from `create_app`: `unread_notifications_count`, `logout_form`, `ROLE_ADMIN`, `ROLE_DOCTOR`, `ROLE_PATIENT`.

| Template | Context variables |
|---|---|
| `patient/doctor_list.html` | `specialties`, `selected_specialty`, `doctors`, `next_available` (`{doctor_id: date|None}`), `form` (`AppointmentRequestForm`), `error_message`, `error_doctor_id` |
| `patient/appointments.html` | `schedule` (`{"all", "pending", "upcoming", "past"}` — already sorted by service) |
| `admin/calendar.html` | `pending_requests`, `selected_request`, `follow_ups` (display dicts: `id`, `appointment_id`, `patient_name`, `doctor_name`, `interval_days`, `status`), `doctors`, `selected_doctor_id`, `selected_day`, `day_view` (`doctor`, `day`, `working_hours`, `appointments`, `available_slots`), `form` (`ScheduleAppointmentForm`), `error_message` |
| `doctor/appointments.html` | `schedule`, `day_view`, `selected_day`, `clinical_enabled` (bool decided in controller) |
| `notifications/list.html` | `notifications`, `unread_only`, `read_form` |
| `dashboard.html` | `user` |

**Frontend rule (SDD 4.1.3):** templates only iterate and branch on controller-provided flags — no queries, no overlap math, no permission decisions.

---

## 4. Notes for Person 2 (Foundation + Auth)

1. **`@clinic.test` login bug fixed (`b0731c8`):** `email-validator` 2.x rejected `.test` TLDs inside WTForms `Email()`, blocking all seeded demo logins. `PortalEmail` honors `ALLOW_RESERVED_TLD_EMAILS` (default `true` locally; set `false` in production).
2. **Removed dead `src/models/repisitories/`:** nothing imported it; all imports use `src/models/repositories/`. Also renamed `src/forms/__ini__.py` → `src/forms/__init__.py`.
3. **Seed:** `python -m deployment.seed` now also creates `patient@clinic.test` and `WorkingHours` 09:00–17:00 for all 3 demo doctors, idempotently. Medicines remain for Person 4.
4. **Migration:** run `flask --app src.app:app db upgrade` (adds `c8b1b9eeea4e` on top of `9228e5c0818d`).
