from flask_migrate import check, downgrade, upgrade
from sqlalchemy import inspect, text

from deployment import seed
from src import create_app
from src.config import TestConfig
from src.extensions import db
from src.models.entities.appointment import Appointment
from src.models.entities.pharmacy import Medicine
from src.models.entities.user import ROLE_ADMIN, Doctor, User
from src.models.services.clinical_service import ClinicalService
from src.models.services.dispensing_service import DispensingService, PrescriptionLine
from tests.fixtures.clinical import REPORT, make_visit
from tests.fixtures.scheduling import create_clinic, create_doctor, create_user


def test_migration_preserves_existing_rows_and_seed_is_repeatable(tmp_path, monkeypatch):
    class FileConfig(TestConfig):
        SQLALCHEMY_DATABASE_URI = f'sqlite:///{tmp_path / "migration.sqlite"}'

    app = create_app(FileConfig)
    with app.app_context():
        upgrade(revision='c8b1b9eeea4e')
        admin = create_user(ROLE_ADMIN, email='admin@clinic.test')
        old_visit = make_visit(admin=admin, patient=create_user(), doctor=create_doctor())
        old_id, admin_id, password_hash = old_visit.id, admin.id, admin.password_hash
        assert 'visit_reports' not in inspect(db.engine).get_table_names()
        upgrade()
        check()
        assert db.session.get(Appointment, old_id).status == 'Confirmed'
        db.session.remove()
        monkeypatch.setattr(seed, 'create_app', lambda: app)
        seed.main()
        stocks = {m.name: m for m in db.session.scalars(db.select(Medicine)).all()}
        stocks['Demo Medicine A'].stock_quantity = 6
        demo_visit = db.session.scalar(db.select(Appointment).where(Appointment.reason == seed.DEMO_VISIT_REASON))
        db.session.commit()
        # A repeat after completing the demo visit must not add a fresh second visit.
        doctor = demo_visit.doctor.user
        pharmacy = DispensingService()
        ClinicalService().save_report(doctor, demo_visit.id, follow_up_needed=True, interval_days=14, **REPORT)
        rx = pharmacy.issue_prescription(doctor, demo_visit.id, [
            PrescriptionLine(stocks['Demo Medicine A'].id, 'Demo dose', 2, 4),
        ])
        pharmacist = db.session.scalar(db.select(User).where(User.email == 'pharmacist@clinic.test'))
        pharmacy.process_prescription(pharmacist, rx.id, {rx.items[0].id: 1})
        seed.main()
        assert len(db.session.scalars(db.select(Medicine)).all()) == 2
        assert stocks['Demo Medicine A'].stock_quantity == 5
        assert len(db.session.scalars(db.select(Appointment)).all()) == 2
        assert db.session.get(User, admin_id).password_hash == password_hash
        db.session.remove()
        downgrade(revision='c8b1b9eeea4e')
        assert 'prescriptions' not in inspect(db.engine).get_table_names()
        assert db.session.get(Appointment, old_id).status == 'Confirmed'
        assert db.session.get(User, admin_id).password_hash == password_hash
        db.session.remove()
        upgrade()
        check()


def test_new_checks_normalize_invalid_legacy_rows_without_changing_valid_rows(tmp_path):
    class FileConfig(TestConfig):
        SQLALCHEMY_DATABASE_URI = f'sqlite:///{tmp_path / "legacy.sqlite"}'

    app = create_app(FileConfig)
    with app.app_context():
        upgrade(revision="7fa2c91d5e30")
        data = create_clinic()
        valid_doctor = create_doctor(minutes=45)
        invalid_doctor_id = data["doctor"].user_id
        valid_doctor_id = valid_doctor.user_id
        db.session.execute(
            text("UPDATE doctors SET consultation_minutes = 0 WHERE user_id = :id"),
            {"id": invalid_doctor_id},
        )
        for request_id, doctor_id, quantity in (
            (1, invalid_doctor_id, 1_000_000_001),
            (2, valid_doctor_id, 2),
        ):
            db.session.execute(
                text(
                    "INSERT INTO equipment_requests "
                    "(equipment_request_id, doctor_id, item_name, quantity, urgency, "
                    "status, created_at, updated_at) "
                    "VALUES (:request_id, :doctor_id, 'Legacy item', :quantity, "
                    "'Normal', 'Pending', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
                ),
                {
                    "request_id": request_id,
                    "doctor_id": doctor_id,
                    "quantity": quantity,
                },
            )
        db.session.commit()

        upgrade()
        db.session.remove()

        assert db.session.get(Doctor, invalid_doctor_id).consultation_minutes == 30
        assert db.session.get(Doctor, valid_doctor_id).consultation_minutes == 45
        quantities = db.session.execute(
            text("SELECT quantity FROM equipment_requests ORDER BY equipment_request_id")
        ).scalars().all()
        assert quantities == [1_000_000_000, 2]
        db.session.remove()
