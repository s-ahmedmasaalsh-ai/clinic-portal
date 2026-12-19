# Test evidence

Verification performed in a fresh Python 3.11 virtual environment with
`deployment/requirements.txt`, against SQLite.

## Commands and results

```bash
python -m pytest -q -p no:cacheprovider
python -m pytest -q -p no:cacheprovider --cov=src.controllers --cov-report=term --cov-fail-under=80
python -m pytest -q -p no:cacheprovider --cov=src.models.repositories --cov-report=term --cov-fail-under=80
```

Latest local run: **216 passed, 1 skipped**. The skipped case is the opt-in MySQL
smoke test (no disposable MySQL service was available locally).

- Controller coverage: **91.30%** (minimum enforced at 80%).
- Repository coverage: **94.18%** (minimum enforced at 80%).
- Tests include role-page smoke checks (correct role gets 200, a wrong role gets
  403), auth and CSRF checks, migrations, support workflows, and a combined
  appointment-to-patient-record service journey including conflict rejection
  and stock depletion.

A clean SQLite database was upgraded with `flask --app src.app db upgrade`.
`python -m deployment.seed` ran twice with `ALLOW_DEMO_SEED=true`; the second
run reused existing demo rows without duplicating them. The six role demo users
were confirmed present.

Coverage numbers are from the separately scoped coverage commands above, not
whole-project coverage. SQLite is not evidence of production MySQL concurrency.
The optional MySQL test should run in CI against its disposable MySQL service.

## CI evidence

CI runs the complete suite plus independent controller and repository coverage
jobs in `.github/workflows/tests.yml`. The current branch CI runs are listed on the [GitHub Actions page](https://github.com/s-ahmedmasaalsh-ai/clinic-portal/actions). They validate the SQLite suite, MySQL smoke path, and scoped coverage gates.
