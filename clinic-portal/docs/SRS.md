# Clinic Portal requirements index

For the consolidated Arabic Phase 5 explanation, Person 3 scope, Bonus, demo,
and TA questions, see [Phase-5-Final-Project.md](Phase-5-Final-Project.md).

This is an implementation index, not a replacement for the approved PDFs:
[Phase 2 SRS](phases/Phase-2%20SRS.pdf) and
[Phase 3 SDD](phases/phase%203.pdf). The official scope is **FR1–FR20 and
NFR1–NFR5**. Optional bonus BR-01–BR-05 and the proposed allergy FR23 are not
official requirements.

## Functional requirements

| ID | Requirement and implementation | Main tests |
|---|---|---|
| FR1 | Patient self-registration, admin-created staff, login/logout, role dashboards, bcrypt and lockout: `auth_service.py`, `auth_controller.py`, `user_service.py` | `test_auth_service.py`, `test_auth_routes.py` |
| FR2 | Admin add/view/edit/delete doctors, patients, and support staff; historical accounts are safely deactivated: `user_service.py`, `admin_controller.py`, admin templates | `test_user_service.py`, `test_admin_and_profile_routes.py` |
| FR3 | Doctor personal/professional profile and specialty editing: `UserService.update_doctor_profile`, `doctor_controller.py`, `doctor/profile.html` | `test_user_service.py`, `test_admin_and_profile_routes.py` |
| FR4 | Predefined active specialties and available doctors: `SchedulingService.get_directory`, doctor directory template | `test_scheduling_service.py`, `test_appointment_routes.py` |
| FR5 | Patient selects a doctor and submits a request; duplicate open requests are rejected; optional private attachments: `SchedulingService.create_request`, `AttachmentService` | `test_scheduling_service.py`, `test_appointment_routes.py`, `test_appointment_attachments.py` |
| FR6 | Admin assigns a time directly, with working-hours and overlap checks: `SchedulingService.schedule`, scheduling repository/entity rules | `test_scheduling_service.py`, `test_appointment_routes.py` |
| FR7 | Patient and doctor upcoming/past appointment views, isolated by owner: `get_patient_appointments`, `get_doctor_appointments` | `test_scheduling_service.py`, `test_appointment_routes.py` |
| FR8 | Admin cancellation/rescheduling with conflict checks and notifications to both parties: `cancel_appointment`, `reschedule_appointment`, admin management routes/templates | `test_appointment_management.py`, `test_appointment_management_routes.py` |
| FR9 | Doctor visit report with danger/safe/simple severity, diagnosis, and notes; completed visit: `ClinicalService.save_report` | `test_clinical_service.py`, `test_clinical_routes.py` |
| FR10 | Follow-up flag/interval and follow-up request visible to admin: `FollowUpRequest`, `get_open_follow_ups`, admin calendar | `test_clinical_service.py`, `test_clinical_routes.py` |
| FR11 | Doctor history with previous reports, prescriptions, and published lab results, guarded by doctor–patient relationship: `ClinicalService.doctor_history`, `LabService.list_published_results` | `test_clinical_service.py`, `test_clinical_routes.py`, `test_lab_service.py` |
| FR12 | Doctor issues medicine/dose/duration prescription to pharmacy: `DispensingService.issue_prescription` | `test_dispensing_service.py`, `test_clinical_routes.py` |
| FR13 | Pharmacist views and processes New/Dispensed/Partially Dispensed/Unavailable prescriptions; status visible in history/records: `DispensingService.process_prescription` | `test_dispensing_service.py`, `test_pharmacy_routes.py` |
| FR14 | Pharmacist adds medicines, updates quantity, and removes/deactivates catalogue entries while preserving history: `DispensingService` inventory methods | `test_dispensing_service.py`, `test_pharmacy_routes.py` |
| FR15 | Doctor requests a lab test for a related patient: `LabService.request_test` | `test_lab_service.py`, `test_support_routes.py` |
| FR16 | Lab technician views requests and advances Requested → Sample Collected → In Progress → Completed: `LabService.update_status` | `test_lab_service.py`, `test_support_routes.py` |
| FR17 | Lab technician publishes results; doctor and patient are notified and patient records show published values: `LabService.publish_result`, `PatientRecordsService` | `test_lab_service.py`, `test_patient_records_service.py` |
| FR18 | Doctor requests equipment with quantity, urgency, and optional patient: `EquipmentService.create_request` | `test_equipment_service.py`, `test_support_routes.py` |
| FR19 | Equipment manager views “doctor X needs Y” and updates Pending/Prepared/Unavailable: `EquipmentService.update_status` | `test_equipment_service.py`, `test_support_routes.py` |
| FR20 | Patient-only reports, prescriptions with dispensing status, and published lab results: `PatientRecordsService`, patient records routes/template | `test_patient_records_service.py`, `test_bonus_exports.py`, `test_support_routes.py` |

## Non-functional requirements

| ID | Implementation and verification |
|---|---|
| NFR1 — Security | bcrypt hashes; `@require_role` route guards; owner/relation checks for appointments, medical history, records, notifications, and attachments; CSRF on writes. Role and privacy tests are in `test_access_guard.py`, `test_appointment_routes.py`, `test_clinical_routes.py`, and `test_appointment_attachments.py`. |
| NFR2 — Usability | Role-specific dashboards, labelled forms, empty states, validation messages, and a guided demo in `deployment/run_instructions.md`. The under-five-minute task target still needs a human usability/demo check; it is not claimed as an automated measurement. |
| NFR3 — Performance | Indexed scheduling queries, eager loading, and bounded queries are implemented. A 100-concurrent-user/3-second load test has **not** been run locally; no performance guarantee is claimed. |
| NFR4 — Reliability/integrity | Database constraints, transactions, doctor/row locking, conditional updates, and rollback protect appointments and submitted requests. SQLite concurrency tests pass; the opt-in MySQL smoke test is run by CI when a fresh MySQL service is available. |
| NFR5 — Maintainability | Mandatory MVC separation is documented in [Design.md](Design.md) and reflected in `src/models`, `src/controllers`, and `src/view`. Latest local SQLite measurement: **146 passed, 1 skipped; 88% total coverage**, exceeding the 70% minimum. |

## Scope and verification notes

- FR8 routes and controls are implemented; they are not deferred.
- Appointment attachments use private file storage and permission-checked downloads.
- Admin user management and doctor profile editing are implemented, not placeholders.
- FR11 and FR20 include the published lab-result integration; they are not left as
  disconnected handoffs.
- Patient allergies remain only a proposed, unapproved addendum and are not
  implemented or counted as official FR requirements.
- The PDFs remain authoritative. Update this index when scope changes rather than
  treating a placeholder or an optional bonus as completed official work.
- Latest measured results and the MySQL limitation are recorded in
  [test evidence](test_evidence_scheduling.md); no unsupported “100%” claim is made.
