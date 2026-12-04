# Pull Request: Person 3 — Scheduling Module (FR4–FR7 + FR10 Admin View)

- **Base branch:** `main`
- **Compare branch:** `movdy/scheduling-fr4-fr7`
- **Author:** Person 3 (`movdy`)
- **Important (Phase 4 Branch Retention Policy):** **DO NOT delete** `movdy/scheduling-fr4-fr7` after merging.

---

## Summary

Implements the complete Scheduling vertical slice in MVC for Phase 4:
- **FR4:** Browse active specialties and their active doctors, with next available day and empty states.
- **FR5:** Submit appointment requests (`Requested`, no time chosen by patient), reject duplicate open requests (`409` with existing request `#id`), and notify Admin + doctor atomically.
- **FR6:** Admin places requests on the doctor's calendar without doctor approval; enforces working hours and prevents overlaps inside one transaction using a doctor-row `FOR UPDATE` lock (MySQL) + per-doctor mutex (single-process SQLite dev). Notifies patient + doctor atomically.
- **FR7:** Patients and doctors view pending/upcoming/past appointments sorted by date and strictly isolated by identity; includes read-only doctor day calendar and JSON slots endpoint.
- **FR10 (Admin read-only):** Displays open `follow_up_requests` on the Admin calendar, safely degrading to an empty state until Person 4's `clinical.py` merges.
- **In-app notifications:** unread badge in `base.html`, list/filter, owner-scoped mark-as-read.

## Documentation

- `docs/traceability_person3.md` — SRS → SDD → MVC files → routes → tests matrix + Phase 4 vs Phase 5 scope (FR8 deferred).
- `docs/scheduling_contract.md` — `Appointment` / `FollowUpRequest` / template context contracts for Persons 1, 2, 4.
- `docs/design_changes.md` — rationale for PK `.id` mapping, `duration_minutes` snapshot, half-open overlap rule, phantom-insert lock fix, and housekeeping.
- `docs/test_evidence_scheduling.md` — coverage numbers and 5-minute TA demo walkthrough.
- `deployment/run_instructions.md` — full setup/run/seed/test guide.

## Additional fixes needed for end-to-end integration

1. **`fix(auth)`:** WTForms `Email()` (via `email-validator` 2.x) rejected reserved `.test` TLDs, so **no seeded `@clinic.test` account could log in**. Added `PortalEmail` gated by `ALLOW_RESERVED_TLD_EMAILS` (`true` locally, set `false` in production).
2. **Housekeeping:** removed unreferenced duplicate package `src/models/repisitories/`; renamed `src/forms/__ini__.py` → `src/forms/__init__.py`.
3. **Seed & migrations:** added idempotent working-hours seeding + `patient@clinic.test`; migration `c8b1b9eeea4e` verified with `upgrade` / `downgrade base` / `upgrade head` / `flask db check`.

## Verification

```text
PYTHONPATH=. pytest -q --cov=src --cov-report=term-missing
66 passed in 8.27s
TOTAL coverage: 93% (NFR5 >= 70%)
Scheduling modules: 96–100%
```

Includes multithreaded race tests proving:
- Two simultaneous schedules for the same doctor/slot → exactly one `Confirmed`, one `SlotConflict`.
- Two simultaneous requests for the same `(patient, doctor)` → exactly one `Requested` row.
- Real CSRF rejection (`400`) when `WTF_CSRF_ENABLED=True`.

## Checklist

- [x] MVC boundaries respected (SQL only in repository; rules only in entities/services; thin controllers ≤ ~25 lines)
- [x] CSRF on all POSTs; role guards on all routes; session identity only
- [x] Alembic migration reversible & drift-free
- [x] Idempotent seed data + demo accounts documented
- [x] All 66 tests passing; coverage ≥ 70%
- [x] Work branch retained after merge (TA audit requirement)
