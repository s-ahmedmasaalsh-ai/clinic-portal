# Implementation scope and traceability

The approved requirement baseline remains FR1–FR20 and NFR1–NFR5 in the
Phase 2 SRS and Phase 3 SDD PDFs. This page records what this checkout actually
implements; it does not approve new requirements. Optional bonus workflows are
not counted as FR21–FR25.

| Requirement | Implementation status | Code and route entry points |
|---|---|---|
| FR1 | Implemented: patient registration, login/logout, role dashboards, bcrypt and lockout. | `src/controllers/auth_controller.py` (`/auth/register`, `/auth/login`, `/auth/logout`), `src/models/services/auth_service.py`, `src/view/templates/dashboard.html` |
| FR2 | Implemented: admin account create/list/edit/deactivate/delete controls. | `src/controllers/admin_controller.py` (`/admin/users`), `src/models/services/user_service.py`, `src/view/templates/admin/` |
| FR3 | Implemented: doctor profile, bio, phone, specialty, room and visit duration. | `src/controllers/profile_controller.py` (`/doctor/profile`), `src/models/services/user_service.py`, `src/view/templates/doctor/profile.html` |
| FR4 | Implemented: active specialty and doctor directory. | `src/models/services/scheduling_service.py`, `GET /appointments/book` |
| FR5 | Implemented: patient appointment request and duplicate-open-request validation. The optional file-upload/download behavior is **not implemented** in this checkout. | `POST /appointments/request`, `src/models/services/scheduling_service.py`; see decision note below |
| FR6–FR8 | Implemented: scheduling, owner views, cancel/reschedule, conflict checks and notifications. | `src/controllers/appointment_controller.py` (`/admin/schedule`, `/appointments/schedule`, cancel/reschedule, patient/doctor appointments), scheduling services/repositories |
| FR9–FR11 | Implemented: consultation report, follow-up, doctor history and published-result integration. | `src/controllers/clinical_controller.py`, `src/models/services/clinical_service.py`, `src/models/services/lab_results.py` |
| FR12–FR14 | Implemented: prescription creation, pharmacist processing and inventory. | `src/controllers/pharmacy_controller.py`, `src/models/services/dispensing_service.py`, `/clinical/consultation/<id>/prescription`, `/pharmacy/*` |
| FR15–FR17 | Implemented: doctor lab requests, technician status progression/results and patient-visible published results. | `src/controllers/lab_controller.py`, `src/models/services/lab_service.py`, `/doctor/labs/*`, `/lab/requests/*` |
| FR18–FR19 | Implemented: equipment requests and manager status/asset workflows. | `src/controllers/equipment_controller.py`, `src/models/services/equipment_service.py`, `/doctor/equipment/*`, `/equipment/*` |
| FR20 | Implemented: authenticated patients can read/export only their own reports, prescriptions and published lab results. | `src/controllers/patient_records_controller.py` (`/patient/records*`), `src/models/services/patient_records_service.py` |

## Security and architecture status

- Protected module routes use `@require_role`; user-specific records also enforce
  ownership/relationship checks in services.
- Flask-WTF CSRF is globally enabled for production and applies to POST requests;
  rendered POST forms include their form token.
- Controllers pass data to templates through services; SQL queries are in
  `src/models/repositories/` and entities. Business command commits and rollbacks
  live in services/transaction helpers.
- Patient attachment upload/download claims were removed from the product
  overview because no attachment route, service, or entity is present.

## Decision to resolve

The project PDFs should be checked to confirm whether private attachments are a
mandatory part of FR5 or an optional enhancement. They are absent from this code;
no attachment feature was added during this audit. If the approved requirement
requires them, that needs a scoped implementation decision.
