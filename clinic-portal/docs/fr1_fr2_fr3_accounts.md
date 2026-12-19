# FR1 / FR2 / FR3 - Accounts and doctor profile (implemented)

Source: Phase 2 SRS FR1-FR3 and UC1-UC3.

## FR1 - accounts and login

- Patients self-register at `/auth/register`. That path was already there
  (`AuthService.register_patient`) and is unchanged.
- Every other role (doctor, admin, pharmacist, lab technician, equipment
  manager) is created by an admin at `/admin/users/new`. The same form also
  creates patient accounts, so "staff accounts are created by Admin" (FR1) and
  "Admin adds accounts" (FR2) are one implementation, not two.
- Login, logout, the five-attempt lock and the role dashboards were already
  implemented; nothing changed there.

## FR2 - the admin manages accounts

All four routes are admin only: another role gets 403, a visitor is sent to the
login page.

| Method | Path | What it does |
|---|---|---|
| GET | `/admin/users` | list accounts, optional `?role=` filter |
| GET/POST | `/admin/users/new` | create an account |
| GET/POST | `/admin/users/<id>/edit` | edit an account |
| POST | `/admin/users/<id>/delete` | delete an account |

Rules:

- Name is required (max 120). Email must be valid and unused; it is stored in
  lower case. Phone is optional (max 30).
- The role must be one of the six roles in `ALL_ROLES`.
- A doctor account needs an active specialty, a consultation length between 1
  and 480 minutes (default 30) and an optional room (max 20 characters).
- Account status is `active` or `suspended`. A suspended account keeps its
  history and cannot log in (`User.is_active` is checked on every request).
- The last active admin cannot be suspended or deleted, and an admin cannot
  delete their own account.
- Delete, UC2 E1: a doctor who still has open or upcoming appointments is
  refused, with a message to cancel or reschedule them first. Any other account
  that is linked to clinic records (appointments, reports, prescriptions,
  requests, notifications, audit rows) is refused by the database foreign keys
  and reported as "suspend it instead". An account with no history is deleted.
- Every create, update and delete writes an audit row:
  `account_created`, `account_updated`, `account_deleted`.

## FR3 - the doctor edits their profile

- `GET/POST /doctor/profile`, doctors only.
- The doctor edits name, phone, bio (max 2000 characters) and specialty from the
  active list.
- Email, clinic room and visit length stay under the admin's control and are
  shown read-only.
- Postcondition: the patient "Book a visit" page already prints name, specialty,
  bio and room, so a saved profile is visible to patients immediately. A test
  covers this.

## Decisions the team may want to revisit

- A role cannot be changed after the account is created; the edit page shows it
  read-only. Changing a role would leave the doctor row attached to a patient
  account, so the admin should create a new account instead.
- Accounts with clinic history are suspended rather than deleted, because the
  records must stay.
- Cancelling a `Requested` appointment is still out of scope (see the FR8 note).

## Files

- `src/models/services/user_service.py` - account rules and the doctor profile.
- `src/models/services/auth_service.py` - password validation moved to a shared
  `validate_password()` so both registration paths use the same rule.
- `src/models/repositories/user_repository.py` - `list_accounts()`,
  `count_active_admins()`, `get_specialty()`, `list_specialties()`.
- `src/controllers/admin_controller.py` - the four admin routes.
- `src/controllers/profile_controller.py` - the doctor profile route.
- `src/controllers/forms/admin_forms.py` - create, edit and delete forms.
- `src/controllers/forms/profile_forms.py` - the doctor profile form.
- `src/view/templates/admin/users.html` - the accounts table.
- `src/view/templates/admin/user_form.html` - the create/edit form.
- `src/view/templates/doctor/profile.html` - the doctor profile form.
- `src/view/templates/base.html`, `dashboard.html`, `components/badge.html` -
  navigation links, dashboard cards and the Active/Suspended badge colours.
- `src/__init__.py` - registers the two new blueprints.
- `tests/test_services/test_user_service.py` - 16 service tests.
- `tests/test_controllers/test_admin_routes.py` - 11 route tests.
- `tests/test_controllers/test_profile_routes.py` - 5 route tests.

No database migration is needed: `users.phone`, `doctors.bio`,
`doctors.clinic_room`, `doctors.consultation_minutes`, `specialties` and
`users.account_status` already exist.

## Tests

    PYTHONPATH=. pytest -q

184 passed, 1 skipped (the opt-in MySQL smoke test; see
`fr8_admin_cancel_reschedule.md` for how to run it against a MySQL server).
