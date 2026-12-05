# PR: Person 3 — Scheduling (FR4–FR7 + admin follow-up list)

**Branch:** `movdy/scheduling-fr4-fr7` → `main`
**Note:** Please don't delete this branch after merging — the TA checks branch history for Phase 4.

## What I added

- **FR4:** `/appointments/book` — filter active specialties, view active doctors, next available day, empty state.
- **FR5:** `/appointments/request` — saves a `Requested` appointment, blocks duplicate open requests (409 with existing request id), notifies admins and the doctor.
- **FR6:** `/admin/schedule` + `/appointments/schedule` + `/appointments/api/slots` — admin picks a time directly on the doctor's calendar. Checks working hours and overlaps in one transaction (locks the doctor row first) and notifies patient + doctor. Conflicts return 409, outside hours returns 422.
- **FR7:** `/patient/appointments` and `/doctor/appointments` — pending/upcoming/past lists sorted by date, scoped to the logged-in user, plus a read-only day calendar for the doctor.
- **FR10 (admin view):** open `follow_up_requests` table on the admin page. Returns an empty list if Person 4 hasn't merged `clinical.py` yet.
- In-app notifications page + unread counter in `base.html`.
- Working templates (`doctor_list`, `calendar`, `appointments`, `notifications`, error pages) and `style.css` so the flow can be tested end-to-end; Person 1 can restyle them.

## Fixes needed along the way

- Seeded `@clinic.test` accounts couldn't log in because WTForms `Email()` rejects `.test` domains in `email-validator` 2.x. Added `PortalEmail` controlled by `ALLOW_RESERVED_TLD_EMAILS` (default `true` for local dev, set `false` in production).
- Removed the unused duplicate `src/models/repisitories/` folder and fixed `src/forms/__init__.py`.
- Added migration `c8b1b9eeea4e` (`working_hours`, `appointments`, `notifications`) and seed script you can safely re-run for working hours + `patient@clinic.test`.

## Testing

`PYTHONPATH=. pytest -q --cov=src --cov-report=term-missing` → **67 passed, 94% total coverage** (scheduling modules 98–99%).

Includes two-thread race tests for double booking and duplicate requests, role checks, and CSRF enabled tests.

Docs:
- `docs/traceability_person3.md` (FR → code → tests, Phase 4 vs Phase 5)
- `docs/scheduling_contract.md` (notes for Person 1 and Person 4)
- `docs/design_changes.md`
- `docs/test_evidence_scheduling.md`
