# Architecture Bonus — Flask Clinic Portal

This document describes the implemented architecture and the merged scheduling, clinical/pharmacy, Lab, Equipment, patient-records and audit workflows. Existing migrations, tests and demo seed behavior are retained; the workflows from `origin/main` add their own reviewed schema migrations.

## Scope and domain boundaries

The application factory mounts the implemented domain Blueprints:

| Blueprint | Current responsibility | Existing path behavior |
|---|---|---|
| `auth` | Registration, login, logout | `/auth/...` |
| `appointment` | Patient requests, admin scheduling, patient/doctor appointment views, notifications | Existing paths such as `/appointments/book`, `/admin/schedule`, `/patient/appointments`, and `/notifications` |
| `clinical` | Doctor consultation, visit history and prescriptions | `/clinical/...` |
| `pharmacy` | Prescription queue, dispensing and medicine inventory | `/pharmacy/...` |
| `lab` | Test requests, specimen custody, publishing results and lab queue | `/doctor/labs/...`, `/lab/requests/...` |
| `equipment` | Equipment requests, asset tracking and maintenance | `/doctor/equipment/...`, `/equipment/...` |
| `audit` | Admin audit log and bounded export | `/admin/audit-log...` |
| `patient_records` | Authenticated patient records view and export | `/patient/records...` |

The appointment queue remains in the appointment Blueprint because its admin actions are scheduling operations. The root and dashboard routes remain application-shell routes so their existing `index` and `dashboard` endpoint names do not change. The Lab, Equipment, Audit and patient-records controllers are active merged feature modules, not placeholders.

`src/controllers.register_blueprints()` owns registration. Endpoint names and URL paths are asserted in `tests/test_application_factory.py` in addition to the existing route tests.

## Application factory and environment configuration

`create_app(config_name=None, *, config_object=None)` selects Development, Testing or Production by name (defaulting to `APP_ENV`) and preserves configuration-class/object and mapping overrides through backward-compatible aliases. The extension objects (`db`, CSRF and Flask-Login) are initialized per app; database engines, email policy objects, configuration and routes are verified not to leak between two factory-created app instances. The Flask-Login loader refreshes active users through `UserRepository`, and a request hook invalidates sessions for accounts suspended since login.

| Profile | Defaults | Intended use |
|---|---|---|
| `DevelopmentConfig` | SQLite file, debug enabled, demo `.test` domains allowed; demo seed opt-in | Local development only |
| `TestingConfig` / compatibility alias `TestConfig` | In-memory SQLite, `TESTING=True`, CSRF disabled for route test clients, demo seed enabled for fixtures | Automated tests |
| `ProductionConfig` | Debug/testing and demo seed off, secure/HTTP-only cookies, CSRF on, `.test` domains rejected; no SQLite or secret fallback | Deployment; must provide explicit secret and database URL |

All profiles require a non-empty `SECRET_KEY`. Production additionally fails closed unless the key is at least 32 bytes and is not an obvious placeholder, `DATABASE_URL` is present with a loadable driver, host, database name and non-placeholder credentials, and uses a non-SQLite backend; `DEBUG` and `TESTING` must be false, cookies must be `Secure` and `HttpOnly` with `SameSite=Lax` or `Strict`, CSRF must remain enabled, and reserved test-domain email addresses must be disabled. A MySQL URL in a configuration test verifies validation and app construction only; the suite does not claim to connect to a live production database.

Example production environment values (use a secret manager and a separately provisioned database in deployment):

```text
APP_ENV=production
SECRET_KEY=<at-least-32-bytes-of-random-secret>
DATABASE_URL=mysql+pymysql://<user>:<password>@<host>:3306/<database>
```

Do not commit real credentials. `ProductionConfig` validates the final loaded values, including overrides, before extensions or routes are initialized.

## Repository pattern and transaction/locking boundary

SQLAlchemy reads, query construction and persistence operations are held in domain repositories:

- `BaseRepository`: shared get/add/delete/flush primitives, plus `get_for_update`.
- `UserRepository`: user/email/doctor lookups and audit writes.
- `AppointmentRepository`: scheduling queries, overlap candidates and row locks.
- `ClinicalRepository`: report/follow-up and clinical history persistence/queries.
- `MedicineRepository`: catalogue, version-checked inventory updates and conditional stock debit.
- `PrescriptionRepository`: prescription details, atomic `New`-status claim and stock-movement writes.
- `NotificationRepository`: user-scoped notification reads and writes. The former notification methods on `AppointmentRepository` remain compatibility facades and delegate to this repository.

Services keep business rules and transaction boundaries; repositories do **not** commit. `SchedulingService` commits/rolls back request and scheduling commands. `atomic_command` owns clinical/pharmacy command transactions. This preserves a single transaction for appointment state, audit/notifications, prescription state, stock debits, stock movements and outcome notifications.

Concurrency safeguards are deliberately unchanged:

- Appointment requests lock the patient row before checking for a duplicate open request. Scheduling locks the doctor first, then refreshes/locks the request, checks working hours and overlaps, and commits once. On row-locking databases this uses `FOR UPDATE`; SQLite's no-op update obtains its write lock because SQLite does not implement row-level `FOR UPDATE`.
- Clinical write operations lock the owned appointment before checking/changing visit state.
- Pharmacy uses a conditional `UPDATE ... WHERE status = 'New'` as a single-winner prescription claim. Medicine debits are conditional on active status and sufficient stock and run in medicine-ID order. A failed debit raises before commit and rolls the whole command back. Inventory edits use the submitted version to reject stale writes.

The existing two-thread SQLite scheduling and pharmacy concurrency tests remain part of the suite. Live MySQL concurrency is not claimed or tested here.

## Additional patterns selected

### Strategy — email validation policy

`EmailValidationStrategy` has two concrete strategies:

- `DemoEmailValidationStrategy` accepts reserved domains such as `clinic.test` for seeded local/demo users.
- `PublicEmailValidationStrategy` rejects reserved test domains for production use.

The factory creates a strategy per Flask app and stores it in `app.extensions`; the existing WTForms `PortalEmail` validator delegates to it. This is an active variation point already implied by `ALLOW_RESERVED_TLD_EMAILS`, and tests cover both policies and app-level selection.

**Benefit:** the form no longer owns environment-policy branching; policy is explicit and can be tested independently. **Alternative:** keep an `if`/`else` in `PortalEmail`. That is smaller today but couples form validation to the environment toggle and grows awkward if another policy is needed. **Trade-off:** two small classes and an interface are extra indirection for only two current modes; adding a new strategy is warranted only for a real policy, not per field.

### Adapter — appointment notifications to the dedicated repository

The merged Lab module is now a concrete provider: the clinical history controller passes `LabService` to `ClinicalService`, and `LabService.list_published_results` reads published `LabRequest`/`LabResult` records through `SupportRepository` after verifying the doctor's patient access. `PublishedLabResultsAdapter` normalizes the provider DTO's timestamp and display fields while retaining critical-result and specimen-custody metadata. The patient-history route uses this real data path; workflow/controller tests cover published results and the rendered critical and custody information. No mock is used to claim this integration is complete.

`AppointmentNotificationAdapter` remains a second, live compatibility Adapter. Scheduling uses the appointment repository's older notification API (`add_notification`, `list_notifications`, `get_notification`, `count_unread`), while notification persistence and ownership-scoped queries belong to `NotificationRepository`. The adapter translates between these concrete interfaces and is exercised by the real appointment-request transaction: it writes persisted admin/doctor notifications and reads them back through the legacy API, including its user-ownership check.

**Benefit:** the scheduling use case and existing callers keep their stable API while notification storage remains in the correct repository; this makes the separation incremental instead of a breaking rewrite. **Alternative:** change all scheduling callers to depend directly on `NotificationRepository`; that is reasonable for a deliberate API migration, but couples scheduling to the new repository interface and removes the compatibility boundary. **Trade-off:** the adapter is small but adds one delegation layer; remove it after all callers migrate, rather than growing it into another notification service.

### Why no Singleton was added

A process-wide domain-service Singleton would make app-factory configuration and tests harder to isolate. Flask extensions are created once as reusable extension objects and then bound with `init_app`; they are not used as a global mutable registry for environment-specific policies. The email Strategy and notification compatibility Adapter solve actual variation/interface needs without introducing another global lifetime.

## UML diagrams

PlantUML sources are kept in `docs/diagrams/`. The exported SVG files are rendered from the checked-in class and appointment-scheduling sequence sources; the class diagram distinguishes the unbound lab contract from the implemented notification compatibility Adapter. These two diagrams reflect current code paths and transaction behavior:

- [Class architecture source](diagrams/class_architecture.puml) · rendered [SVG](diagrams/images/class_architecture.svg) / [PNG](diagrams/images/class_architecture.png)
- [Appointment scheduling sequence source](diagrams/appointment_scheduling_sequence.puml) · rendered [SVG](diagrams/images/appointment_scheduling_sequence.svg) / [PNG](diagrams/images/appointment_scheduling_sequence.png)
- [Pharmacy dispensing sequence source](diagrams/pharmacy_dispensing_sequence.puml)
- [Clinical history / optional lab contract sequence](diagrams/clinical_history_adapter_sequence.puml)

## Discussion / presentation notes

1. **Why keep a factory?** One code path builds Development, Testing and Production apps, while dependencies/policies are app-scoped and configuration can be validated before serving requests.
2. **How does a Blueprint help?** It gives each implemented domain its own route namespace and controller boundary without changing URL paths or endpoint identifiers.
3. **Where should `commit()` live?** The service coordinates a business transaction spanning multiple repositories; putting `commit()` in each repository would break atomicity.
4. **What prevents two admins booking one empty slot?** Lock the doctor row before querying overlap candidates; locking only existing appointments cannot serialize an empty slot. SQLite requires the explicit write-lock path.
5. **What prevents duplicate dispensing?** The conditional status update claims `New`; conditional stock updates and a single transaction protect stock, ledger and notifications.
6. **Why Strategy and Adapter, not Singleton?** Email policy actually varies by environment, and the appointment-notification Adapter preserves a live legacy repository interface. The lab provider port remains unbound until a real source exists. A global singleton would undermine multi-app isolation and has no justified domain use.
7. **What is verified locally versus in CI?** The complete local test suite and controller/repository coverage are measured below. GitHub Actions separately runs SQLite plus a MySQL migration/scheduling smoke test; no CI success is claimed until its run completes.

## Verification

The GitHub Actions workflow runs the full suite and then two `pytest-cov` runs, one scoped to controllers and one to repositories. To reproduce locally, change into the inner project directory (`clinic-portal/` in this checkout), create the environment there, and run:

```bash
python -m venv .venv
.venv/bin/pip install -r deployment/requirements.txt
PYTHONPATH=. .venv/bin/python -m pytest -q
PYTHONPATH=. .venv/bin/python -m pytest -q --cov=src.controllers --cov-report=term-missing
PYTHONPATH=. .venv/bin/python -m pytest -q --cov=src.models.repositories --cov-report=term-missing
```

`deployment/requirements.txt` constrains SQLAlchemy to the tested 2.0 line: the newer 2.1 release caused ORM cache-key errors when this full suite ran under pytest-cov. CI status is reported separately from local test results.
