# Test Evidence — Scheduling Module (Person 3)

## 1. Automated test command

From `clinic-portal/`:

```bash
PYTHONPATH=. pytest -q --cov=src --cov-report=term-missing
```

## 2. Result (branch `movdy/scheduling-fr4-fr7`)

```text
66 passed in 8.27s
```

- Baseline on `main` before this branch: **7 passed, 76% total coverage**.
- After this branch: **66 passed, 93% total coverage** (NFR5 target: ≥ 70%).

### Coverage of scheduling & shared modules

| Module | Statements | Missed | Coverage |
|---|---:|---:|---:|
| `src/exceptions.py` | 12 | 0 | **100%** |
| `src/forms/appointment_forms.py` | 14 | 0 | **100%** |
| `src/services/access_guard.py` (Person 2, exercised with real `Appointment`) | 35 | 0 | **100%** |
| `src/controllers/appointment_controller.py` | 158 | 5 | **97%** |
| `src/models/entities/appointment.py` | 95 | 3 | **97%** |
| `src/services/scheduling_service.py` | 235 | 7 | **97%** |
| `src/models/repositories/appointment_repository.py` | 102 | 4 | **96%** |
| **TOTAL (`src/`)** | **982** | **70** | **93%** |

## 3. Key verified scenarios

- **FR4:** active specialties sorted; inactive specialties and inactive doctor accounts hidden; empty specialty shows `"No doctors available"`; unknown specialty → 404; next available day computed.
- **FR5:** request saved as `Requested` (`scheduled_at = NULL`); Admin + doctor notified atomically; duplicate open request → **409** with existing `#id` and full rollback; spoofed `patient_id` ignored (session identity used).
- **FR6:**
  - Confirmed directly by Admin without doctor approval; patient + doctor notified in same transaction.
  - Overlaps (same start, partial earlier/later, contained, enclosing) → **409 SlotConflict** with rollback.
  - Adjacent `10:00–10:30` and `10:30–11:00` accepted; cancelled slot reusable.
  - Before shift start, crossing shift end, and non-working weekday → **422 ValidationError**.
  - Past datetime → **422**; re-scheduling non-`Requested` → **409 IllegalTransition**.
  - **Multithreaded race test:** 2 threads scheduling the same slot → exactly 1 `Confirmed`, 1 `SlotConflict`.
  - **Multithreaded duplicate test:** 2 threads requesting same `(patient, doctor)` → exactly 1 row created.
- **FR7:** pending/upcoming/past sorted; patient A and doctor A never see unrelated records; consultation link only rendered when `clinical.consultation` endpoint is registered.
- **FR10 (Admin display):** empty before clinical merge; `Pending`/`Open` shown, `Scheduled`/`Cancelled` hidden after merge.
- **Security (NFR1):** 9-case role matrix → 403 + audit; anonymous → 302 login; cross-user notification read → 404; tokenless POST with `WTF_CSRF_ENABLED=True` → **400**.
- **Migrations:** `flask db upgrade` → `downgrade base` → `upgrade head` → `flask db check` ("No new upgrade operations detected").
- **Seed idempotency:** running `python -m deployment.seed` twice yields 3 doctors × 7 days = 21 `working_hours` rows (no duplicates).

## 4. Manual TA demo walkthrough (5 minutes)

```bash
cp deployment/.env.example .env   # set SECRET_KEY
flask --app src.app:app db upgrade
python -m deployment.seed
flask --app src.app:app run --debug
```

Password for all demo accounts: `DemoPassword123!`

1. **Patient (`patient@clinic.test`):** *Book a visit* → filter *Cardiology* → *Request appointment* for **Dr. Ahmed** with a reason → lands on *My appointments* (`Requested`). Submit again → inline **409** duplicate message.
2. **Admin (`admin@clinic.test`):** *Schedule queue* → select request → choose tomorrow → click a green **Free** slot → *Confirm appointment*.
   - Have a second patient request Dr. Ahmed, then try the same slot → inline **"Time already booked"** (409).
   - Try `07:00` → inline **"outside working hours"** (422).
3. **Doctor (`doctor1@clinic.test`):** *My schedule* shows the confirmed patient + read-only day calendar; *Notifications* shows request & confirmation.
4. **Patient:** *My appointments* now shows `Confirmed` with date/time and room `A101`.
