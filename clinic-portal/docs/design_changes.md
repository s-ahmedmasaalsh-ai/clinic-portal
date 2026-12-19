# Design changes and audited structure

This document records audit corrections that preserve the existing product
behavior and keep the MVC boundaries explicit.

- Application creation accepts a config class, mapping, or named environment;
  production values are validated before initializing extensions. The database
  alias `DATABASE_URL` is normalized into `SQLALCHEMY_DATABASE_URI`.
- The factory registers every implemented blueprint, including admin/profile,
  patient records, audit, lab and equipment, and installs app-scoped email/result
  adapters.
- `UserRepository` owns user/specialty lookups used by `UserService`; controller
  modules and Jinja templates contain no direct database queries.
- Clinical report and prescription actions are audited inside their service
  transactions. Appointment and role state are refreshed for requests, including
  when an account is suspended during an active session.
- The seed script now enforces its opt-in setting, is repeatable, and creates
  demo accounts for patient, doctor, admin, pharmacist, lab technician and
  equipment manager.
- The dashboard has direct working links for all six roles. Published clinical
  history renders critical status and safe specimen-event labels.

No approved requirement beyond FR1–FR20 was introduced. The optional FR5
attachment behavior is not present and is listed as a scope decision in
[`implementation_scope.md`](implementation_scope.md).
