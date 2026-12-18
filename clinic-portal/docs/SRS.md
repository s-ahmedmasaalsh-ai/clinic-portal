# Clinic Portal requirements index

This file is an index, not a replacement for the approved requirements.

## Source documents

- [Phase 2 SRS](phases/Phase-2%20SRS.pdf)
- [Phase 3 SDD](phases/phase%203.pdf)
- [Scheduling handoff](scheduling_contract.md)
- [Clinical and pharmacy integration contract](integration_contract.md)
- [Optional bonus requirements](bonus_requirements_person3.md)

## Implementation map

| Area | Main implementation | Tests |
|---|---|---|
| Authentication and roles | `src/models/services/auth_service.py`, `src/models/services/access_guard.py` | `tests/test_services/test_auth_service.py`, `tests/test_services/test_access_guard.py` |
| Scheduling | `src/models/services/scheduling_service.py`, `src/controllers/appointment_controller.py` | `tests/test_services/test_scheduling_service.py`, `tests/test_controllers/test_appointment_routes.py` |
| Clinical records | `src/models/services/clinical_service.py` | `tests/test_services/test_clinical_service.py` |
| Pharmacy and inventory | `src/models/services/dispensing_service.py` | `tests/test_services/test_dispensing_service.py`, `tests/test_services/test_dispensing_concurrency.py` |
| Lab and equipment | `src/models/services/lab_service.py`, `src/models/services/equipment_service.py` | `tests/test_services/test_lab_service.py`, `tests/test_services/test_equipment_service.py` |
| Patient records and audit exports | `src/models/services/patient_records_service.py`, `src/models/services/audit_service.py` | `tests/test_controllers/test_bonus_exports.py` |

## Scope notes

- FR8 admin cancellation/rescheduling is implemented in `scheduling_service.py` and `appointment_controller.py`; see `fr8_admin_cancel_reschedule.md`. Follow-up scheduling/closing remains deferred, and the current admin calendar is read-only for follow-ups.
- FR1-FR3 account management and the doctor profile are implemented in `user_service.py`, `admin_controller.py` and `profile_controller.py`; see `fr1_fr2_fr3_accounts.md`. Request attachments are still not implemented by the empty placeholder module/template.
- Patient allergies are only a proposal in `srs_addendum.md`; they are not approved or implemented requirements.
- The PDFs remain the authoritative source. Update this index when scope or ownership changes rather than treating placeholders as completed features.
