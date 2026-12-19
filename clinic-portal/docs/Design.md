# Clinic Portal — Design and MVC architecture

The consolidated Arabic Phase 5 guide is
[Phase-5-Final-Project.md](Phase-5-Final-Project.md).

## Purpose and sources

This document describes the current implementation of the Doctor Appointment &
Patient Portal. The approved requirements remain in
[Phase 2 SRS](phases/Phase-2%20SRS.pdf) and
[Phase 3 SDD](phases/phase%203.pdf). The official scope is FR1–FR20; bonus
requirements are optional and separate.

## Mandatory MVC pattern

MVC is a required course constraint, not just a folder convention. Each request
follows this flow:

```text
Browser → Controller (blueprint + WTForms) → Service (business rules)
        → Repository (SQLAlchemy queries) → Database
        ← Service result ← Controller rendering → Jinja View
```

| Layer | Location | Responsibility |
|---|---|---|
| **Model** | `src/models/entities/`, `src/models/repositories/`, `src/models/services/` | SQLAlchemy entities, entity invariants, database queries, cross-table business rules, permissions, and transactions |
| **View** | `src/view/templates/`, `src/view/static/` | Jinja role pages, shared components, CSS, and JavaScript; templates display data and do not execute business rules |
| **Controller** | `src/controllers/`, `src/controllers/forms/` | Flask blueprints, HTTP methods, form validation/CSRF, role guards, service calls, redirects, and error responses |

For example, an appointment request is handled by `appointment_controller.py`,
validated by `AppointmentRequestForm`, saved by `SchedulingService.create_request`,
and queried through `AppointmentRepository`. The resulting request is rendered by
`patient/doctor_list.html` or `patient/appointments.html`. Clinical and pharmacy
workflows use the same separation.

## Current project structure

```text
clinic-portal/
├── src/
│   ├── __init__.py                 # Application factory and blueprint registration
│   ├── app.py                      # WSGI application entry point
│   ├── config.py                   # Database, security, and upload settings
│   ├── extensions.py               # SQLAlchemy, Flask-Login, CSRF, Migrate
│   ├── controllers/
│   │   ├── auth_controller.py
│   │   ├── appointment_controller.py
│   │   ├── admin_controller.py
│   │   ├── doctor_controller.py
│   │   ├── clinical_controller.py
│   │   ├── pharmacy_controller.py
│   │   ├── lab_controller.py
│   │   ├── equipment_controller.py
│   │   ├── patient_records_controller.py
│   │   ├── audit_controller.py
│   │   └── forms/                  # WTForms and CSRF-protected forms
│   ├── models/
│   │   ├── entities/
│   │   │   ├── user.py             # Users, roles, doctors, specialties, audit
│   │   │   ├── appointment.py      # Appointments, attachments, notifications, hours
│   │   │   ├── clinical.py         # Visit reports and follow-up requests
│   │   │   ├── pharmacy.py         # Medicines, prescriptions, stock movements
│   │   │   └── support.py          # Lab and equipment workflows/assets
│   │   ├── repositories/           # Query objects for each aggregate
│   │   └── services/
│   │       ├── auth_service.py
│   │       ├── user_service.py
│   │       ├── scheduling_service.py
│   │       ├── attachment_service.py
│   │       ├── clinical_service.py
│   │       ├── dispensing_service.py
│   │       ├── lab_service.py
│   │       ├── equipment_service.py
│   │       ├── patient_records_service.py
│   │       └── access_guard.py
│   └── view/
│       ├── templates/              # base, role folders, and components
│       └── static/                 # css/ and js/
├── migrations/versions/            # Reviewed Alembic schema history
├── tests/                          # Service, controller, regression, and smoke tests
├── deployment/                     # requirements, environment example, seed, run guide
├── uploads/                        # Private files; ignored except .gitkeep
└── README.md
```

## Domain and data design

- `User` stores the shared account, role, bcrypt hash, account status, and login
  lock state. `Doctor` is the one-to-one professional profile linked to a doctor
  user and a specialty.
- `Appointment` owns the request/scheduling state machine. `WorkingHours` and
  `Appointment.overlaps_interval` enforce scheduling rules. `Notification` records
  messages for the relevant users.
- `VisitReport` and `FollowUpRequest` belong to an appointment. A prescription and
  its items belong to a report; medicines and stock movements preserve pharmacy
  history.
- `LabRequest`, `LabResult`, and specimen events implement the laboratory flow.
  `EquipmentRequest`, assets, and maintenance entries implement equipment flow.
- `AppointmentAttachment` stores metadata only. Binary content is kept in the
  private `UPLOAD_FOLDER` with a generated name; it is never exposed as a public
  static URL. Downloads pass through `AttachmentService` permission checks.

Alembic migrations are the schema source of truth for deployed databases. Tests
also use `db.create_all()` for isolated SQLite fixtures; migration upgrade/check
and downgrade/re-upgrade tests cover the checked-in migration path.

## Security and integrity rules

1. **Authentication:** patient self-registration is separate from admin-created
   staff accounts. Passwords are hashed with bcrypt; failed logins can temporarily
   lock an account.
2. **Authorization:** every private route uses a role guard or login plus an
   object-level check. A doctor must have an appointment relationship with a
   patient before opening that patient's history. Patients can read only their own
   records and attachments. Assigned doctors and active admins can download an
   appointment attachment; other users cannot.
3. **Write protection:** forms use Flask-WTF CSRF. Protected module responses use
   `Cache-Control: no-store`; CSV exports neutralize spreadsheet formula prefixes.
4. **Scheduling integrity:** confirmation and rescheduling check working hours and
   overlaps in one transaction. MySQL uses row locks; SQLite uses a write lock as
   its concurrency strategy. Cancelled appointments do not block slots.
5. **Request integrity:** clinical, pharmacy, lab, and equipment commands commit
   or roll back their related writes together. Inventory and prescription updates
   use conditional updates to prevent duplicate dispensing/stock debits.
6. **Upload integrity:** attachment type, non-empty content, and size are checked
   before storage. Failed database transactions remove newly written files.

## Verification and operability

- `README.md` contains setup, migrations, demo accounts, role walkthroughs, and
  measured test/coverage commands.
- `tests/test_services/` covers business rules and concurrency; `tests/test_controllers/`
  covers routes, roles, CSRF, and privacy; migration and MySQL smoke tests cover
  deployment paths.
- The latest local SQLite result is **146 passed, 1 skipped with 88% total
  coverage**. The skipped test is the opt-in MySQL smoke test; a local MySQL run
  is not claimed. See [test evidence](test_evidence_scheduling.md).
- NFR2 usability and NFR3 load targets require human/demo or load-test evidence;
  they are not represented as automatically proven by unit tests.

See [SRS.md](SRS.md) for the complete FR/NFR traceability table and
[integration_contract.md](integration_contract.md) for service/API boundaries.
