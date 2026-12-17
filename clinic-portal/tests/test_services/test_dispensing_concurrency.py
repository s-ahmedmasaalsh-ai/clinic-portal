"""Exercise the write predicates using two real SQLite connections and transactions."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from flask_migrate import upgrade

from src import create_app
from src.config import TestConfig
from src.exceptions import Conflict
from src.extensions import db
from src.models.entities.pharmacy import Medicine, Prescription, PrescriptionStatus, StockMovement
from src.models.entities.user import ROLE_ADMIN, ROLE_PHARMACIST, User
from src.models.repositories.prescription_repository import PrescriptionRepository
from src.models.services.clinical_service import ClinicalService
from src.models.services.dispensing_service import DispensingService, PrescriptionLine
from tests.fixtures.clinical import REPORT, make_visit
from tests.fixtures.scheduling import create_doctor, create_user


@pytest.mark.parametrize('same_prescription', [True, False])
def test_concurrent_dispensing_has_one_winner(tmp_path, monkeypatch, same_prescription):
    class FileConfig(TestConfig):
        SQLALCHEMY_DATABASE_URI = f'sqlite:///{tmp_path / "race.sqlite"}'

    app = create_app(FileConfig)
    with app.app_context():
        upgrade()
        doctor = create_doctor()
        admin, patient = create_user(ROLE_ADMIN), create_user()
        pharmacists = [create_user(ROLE_PHARMACIST), create_user(ROLE_PHARMACIST)]
        db.session.commit()
        medicine = DispensingService().add_medicine(pharmacists[0], name='Concurrent Demo', stock_quantity=5)
        medicine_id = medicine.id
        actors = [p.id for p in pharmacists]
        commands = []
        for _ in range(1 if same_prescription else 2):
            visit = make_visit(admin=admin, patient=patient, doctor=doctor)
            ClinicalService().save_report(doctor.user, visit.id, **REPORT)
            rx = DispensingService().issue_prescription(doctor.user, visit.id, [
                PrescriptionLine(medicine_id, 'Demo dose', 2, 4),
            ])
            commands.append((rx.id, rx.items[0].id))
        if same_prescription:
            commands *= 2

    # Both requests see a New prescription before either tries to claim it.
    barrier = Barrier(2, timeout=5)
    claim = PrescriptionRepository.close_if_new

    def racing_claim(*args, **kwargs):
        barrier.wait()
        return claim(*args, **kwargs)

    monkeypatch.setattr(PrescriptionRepository, 'close_if_new', staticmethod(racing_claim))

    def process(actor_id, command):
        with app.app_context():
            actor = db.session.get(User, actor_id)
            rx_id, item_id = command
            try:
                DispensingService().process_prescription(actor, rx_id, {item_id: 4})
            except Conflict:
                return False
            return True

    with ThreadPoolExecutor(max_workers=2) as workers:
        assert sorted(workers.map(process, actors, commands)) == [False, True]

    with app.app_context():
        assert db.session.get(Medicine, medicine_id).stock_quantity == 1
        [movement] = db.session.scalars(db.select(StockMovement)).all()
        assert movement.quantity == 4
        statuses = db.session.scalars(db.select(Prescription.status)).all()
        assert statuses.count(PrescriptionStatus.DISPENSED) == 1
        assert statuses.count(PrescriptionStatus.NEW) == (0 if same_prescription else 1)
