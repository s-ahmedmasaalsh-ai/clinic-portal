# Clinic Portal requirements index

This is a current-code implementation map, not a replacement for the approved
[Phase 2 SRS](phases/Phase-2%20SRS.pdf) and
[Phase 3 SDD](phases/phase%203.pdf). The approved scope is FR1–FR20 and NFR1–NFR5.
Optional bonus work is not counted as FR21–FR25. The consolidated project guide
is [Phase-5-Final-Project.md](Phase-5-Final-Project.md).

## Functional requirements

| ID | Current implementation | Entry points and evidence |
|---|---|---|
| FR1 | Patient self-registration; staff login/logout; role dashboards; bcrypt and login lockout. | `src/controllers/auth_controller.py`, `src/models/services/auth_service.py`; `tests/test_controllers/test_auth_routes.py`, `tests/test_services/test_auth_service.py` |
| FR2 | Admin account create, list, edit, suspend and delete controls. | `src/controllers/admin_controller.py`, `src/models/services/user_service.py`, `/admin/users`; `tests/test_controllers/test_admin_routes.py` |
| FR3 | Doctor profile and specialty editing. | `src/controllers/profile_controller.py`, `/doctor/profile`, `src/view/templates/doctor/profile.html`; `tests/test_controllers/test_profile_routes.py` |
| FR4 | Active specialty and doctor directory. | `SchedulingService.get_directory`, `/appointments/book`; `tests/test_controllers/test_appointment_routes.py` |
| FR5 | Appointment request, duplicate-open-request rejection and scheduling workflow. Optional attachment upload/download is absent from the current code. | `SchedulingService.create_request`, `/appointments/request`; `tests/test_controllers/test_appointment_routes.py` |
| FR6 | Admin scheduling with working-hours and overlap validation. | `SchedulingService.schedule`, `/admin/schedule`, `/appointments/schedule`; appointment/scheduling service tests |
| FR7 | Patient/doctor appointment views restricted to their own appointments. | `/patient/appointments`, `/doctor/appointments`; `tests/test_controllers/test_appointment_routes.py` |
| FR8 | Admin cancellation/rescheduling with conflict validation and notifications. | `src/controllers/appointment_controller.py`, `SchedulingService`; `tests/test_controllers/test_fr8_routes.py` |
| FR9 | Doctor visit report and completion; reports cannot be written before appointment time. | `ClinicalService.save_report`, `/clinical/consultation/<appointment_id>`; clinical route/service tests |
| FR10 | Follow-up flag/interval and admin-visible follow-up request. | `FollowUpRequest`, `/admin/schedule`; clinical and scheduling tests |
| FR11 | Doctor history with reports, prescriptions and published lab results, guarded by doctor/patient relationship. | `ClinicalService.doctor_history`, `LabService.list_published_results`, `/clinical/patients/<patient_id>/history` |
| FR12 | Doctor issues a medicine/dose/duration prescription. | `DispensingService.issue_prescription`, `/clinical/consultation/<appointment_id>/prescription` |
| FR13 | Pharmacist processes prescriptions with stock changes and patient-visible status. | `DispensingService.process_prescription`, `/pharmacy/prescriptions`; pharmacy route/service tests |
| FR14 | Pharmacist maintains medicine inventory and deactivates catalogue entries. | `DispensingService`, `/pharmacy/inventory`; pharmacy route/service tests |
| FR15 | Doctor requests a test for a related patient. | `LabService.request_test`, `/doctor/labs/request`; `tests/test_services/test_lab_service.py`, support route tests |
| FR16 | Lab technician advances request status through collection, testing and completion. | `LabService.update_status`, `/lab/requests`; lab route/service tests |
| FR17 | Lab technician publishes results; published result appears in patient records and doctor history. | `LabService.publish_result`, `/patient/records`, `/clinical/patients/<patient_id>/history` |
| FR18 | Doctor requests equipment, optionally linked to a patient. | `EquipmentService.create_request`, `/doctor/equipment/request`; equipment service/support tests |
| FR19 | Equipment manager advances requests and maintains asset/maintenance data. | `EquipmentService.update_status`, `/equipment/requests`, `/equipment/assets`; equipment service/support tests |
| FR20 | Patient can view/export only their own reports, prescriptions and published results. | `PatientRecordsService`, `/patient/records`, `/patient/records/export`; patient records and support tests |

## Non-functional requirements

- **NFR1 Security:** `@require_role` protects role routes; services enforce ownership
  and doctor–patient relationship checks; Flask-WTF CSRF protects POST forms;
  protected records use no-store responses. Tests cover role, privacy and CSRF.
- **NFR2 Usability:** role dashboards, labelled forms, empty states and
  `deployment/run_instructions.md` provide a guided flow. Human usability targets
  have not been measured.
- **NFR3 Performance:** indexed/eager-loaded repository reads are implemented;
  no 100-concurrent-user load test has been run, so no latency guarantee is made.
- **NFR4 Reliability:** SQL constraints, transactions and row/conditional updates
  protect key workflows. The SQLite suite passes; local MySQL was not available.
- **NFR5 Maintainability:** code is separated into `src/controllers`,
  `src/models/entities`, `src/models/repositories`, `src/models/services`, and
  `src/view`. Current local test and coverage results are in
  [`test_evidence.md`](test_evidence.md).

## Scope notes

- FR5 attachment behavior is not implemented in this checkout. Consult
  [`implementation_scope.md`](implementation_scope.md) to decide whether the
  approved PDFs make it mandatory; this index does not claim upload/download
  support.
- Patient allergies remain a proposed, unapproved addendum and are not
  implemented or counted as official FR requirements.
