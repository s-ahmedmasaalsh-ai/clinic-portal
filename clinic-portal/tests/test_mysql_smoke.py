"""Opt-in MySQL integration smoke test used by CI.

Set both TEST_MYSQL=1 and TEST_DATABASE_URL to a disposable test database.
The workflow creates a fresh database for this test; do not point it at a
production or shared database.
"""

import os
from datetime import datetime, time

import pytest
from flask_migrate import upgrade

from src import create_app
from src.config import TestConfig
from src.extensions import db
from src.models.entities.appointment import AppointmentStatus, Notification
from src.models.services.scheduling_service import SchedulingService
from tests.fixtures.scheduling import MONDAY, create_clinic, fixed_clock


TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")
RUN_MYSQL_TEST = (
    os.getenv("TEST_MYSQL") == "1"
    and bool(TEST_DATABASE_URL)
    and TEST_DATABASE_URL.startswith("mysql+")
)

pytestmark = pytest.mark.skipif(
    not RUN_MYSQL_TEST,
    reason="Set TEST_MYSQL=1 and TEST_DATABASE_URL for a disposable MySQL database",
)


def test_mysql_migrations_and_scheduling_lock_paths():
    class MySQLConfig(TestConfig):
        SQLALCHEMY_DATABASE_URI = TEST_DATABASE_URL

    app = create_app(MySQLConfig)
    with app.app_context():
        # CI supplies a newly created database. Keeping this opt-in also makes
        # the normal SQLite suite independent of any external service.
        upgrade()
        data = create_clinic()
        service = SchedulingService(clock=fixed_clock)
        request = service.create_request(
            patient_id=data["patient"].id,
            doctor_id=data["doctor"].user_id,
        )
        appointment = service.schedule(
            request_id=request.id,
            scheduled_at=datetime.combine(MONDAY, time(9)),
            admin_id=data["admin"].id,
        )

        assert appointment.status == AppointmentStatus.CONFIRMED
        assert db.session.scalar(db.select(db.func.count(Notification.id))) >= 2
        db.session.remove()
        db.engine.dispose()
