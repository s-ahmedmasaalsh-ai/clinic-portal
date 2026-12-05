# Handoff Notes — Scheduling (Person 3)

## For Person 4 (Clinical + Pharmacy)

Import from `src.models.entities.appointment`:

```python
from src.models.entities.appointment import Appointment, AppointmentStatus
```

`Appointment` columns/attributes:
- `id` (DB column name is `appointment_id` so `AccessGuard` keeps working)
- `patient_id`, `doctor_id` (same as the doctor's `User.id`), `admin_id`
- `requested_at`, `scheduled_at` (`None` until scheduled), `duration_minutes`
- `status`: `Requested` / `Confirmed` / `Rescheduled` / `Completed` / `Cancelled`
- `reason`
- Relationships: `appt.patient`, `appt.doctor` (use `appt.doctor.user.name`), `appt.admin`
- Helpers: `appt.end_at`, `appt.overlaps(other)`

**When saving a visit report (FR9):** check `appt.doctor_id == current_user.id`, save your report, then call `appt.mark_completed()` before `db.session.commit()`. Don't set `appt.status` by hand — `mark_completed()` checks that the appointment was `Confirmed`.

**Follow-up requests (FR10):** create `FollowUpRequest` in `src/models/entities/clinical.py` with:
- `__tablename__ = "follow_up_requests"`
- `id` (PK), `appointment_id` (FK → `appointments.appointment_id`), `interval_days`, `status` (default `"Pending"`)
- `appointment = db.relationship("Appointment")` (optional, lets the admin table show patient and doctor names)

My admin query shows every row whose status is not `Scheduled`, `Completed`, `Cancelled`, or `Closed`. If `FollowUpRequest` doesn't exist yet, it just returns `[]` so nothing crashes before you merge.

---

## For Person 1 (Frontend)

Pages I added placeholder working HTML for (you can restyle them, just keep the variable names):

| Template | Variables passed by controller |
|---|---|
| `patient/doctor_list.html` | `specialties`, `selected_specialty`, `doctors`, `next_available` (dict `doctor_id → date`), `form`, `error_message`, `error_doctor_id` |
| `patient/appointments.html` | `schedule` with `schedule.pending`, `schedule.upcoming`, `schedule.past`, `schedule.all` |
| `admin/calendar.html` | `pending_requests`, `selected_request`, `follow_ups`, `doctors`, `selected_doctor_id`, `selected_day`, `day_view` (`working_hours`, `appointments`, `available_slots`), `form`, `error_message` |
| `doctor/appointments.html` | `schedule`, `day_view`, `selected_day`, `clinical_enabled` |
| `notifications/list.html` | `notifications`, `unread_only`, `read_form` |

Shared macros:
- `components/badge.html` → `status_badge(status)`
- `components/form.html` → `field_errors(field)`, `text_field(field)`

`base.html` already has role links, flash messages, logout with CSRF, and `unread_notifications_count`.

---

## Routes

| Method | Path | Role |
|---|---|---|
| GET | `/appointments/book?specialty_id=` | patient |
| POST | `/appointments/request` | patient |
| GET | `/patient/appointments` | patient |
| GET | `/admin/schedule?request_id=&doctor_id=&date=` | admin |
| POST | `/appointments/schedule` | admin |
| GET | `/appointments/api/slots?doctor_id=&date=` | admin, or doctor for own id |
| GET | `/doctor/appointments?date=` | doctor |
| GET | `/notifications?filter=unread` | any logged-in user |
| POST | `/notifications/<id>/read` | owner |
| POST | `/notifications/read-all` | any logged-in user |

Errors: `409` for conflict/duplicate/illegal status change, `422` for invalid input or outside working hours, `403` for wrong role, `404` for missing records.
