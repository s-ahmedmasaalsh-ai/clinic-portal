# Scheduling test evidence (legacy link)

The up-to-date test commands, current test totals, scoped coverage measurements,
seed/migration result, and MySQL limitation are maintained in
[`test_evidence.md`](test_evidence.md).

Scheduling-specific behavior is covered by:

- `tests/test_services/test_scheduling_service.py`
- `tests/test_services/test_fr8_scheduling.py`
- `tests/test_controllers/test_appointment_routes.py`
- `tests/test_controllers/test_fr8_routes.py`
- `tests/test_services/test_full_clinic_journey.py`

No appointment file-attachment behavior is claimed; see
[`implementation_scope.md`](implementation_scope.md) for the FR5 scope note.
