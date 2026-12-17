from dataclasses import replace

import pytest
from sqlalchemy.exc import IntegrityError

from src.exceptions import AccessDenied, Conflict, NotFound, ValidationError
from src.extensions import db
from src.models.entities.appointment import Notification
from src.models.entities.pharmacy import Prescription, PrescriptionStatus, StockMovement
from src.models.services.clinical_service import ClinicalService
from src.models.services.dispensing_service import DispensingService, PrescriptionLine
from tests.fixtures.clinical import REPORT, clinical_data, issue


def test_issue_validation_and_ownership(clinical_data):
    d = clinical_data
    svc = DispensingService()
    active = svc.add_medicine(d.pharmacist, name='Active Demo', stock_quantity=0)
    inactive = svc.add_medicine(d.pharmacist, name='Inactive Demo', stock_quantity=7)
    svc.deactivate_medicine(d.pharmacist, inactive.id, version=inactive.version)
    line = PrescriptionLine(active.id, 'Demo dose', 4, 7)
    with pytest.raises(Conflict):
        svc.issue_prescription(d.doctor, d.visit.id, [line])
    ClinicalService().save_report(d.doctor, d.visit.id, **REPORT)
    for actor in (d.other_doctor, d.patient, d.pharmacist):
        with pytest.raises(AccessDenied):
            svc.issue_prescription(actor, d.visit.id, [line])
    for lines in ([], [line, line], [replace(line, medicine_id=999999)], [replace(line, medicine_id=inactive.id)],
                  [replace(line, dose=' ')], [replace(line, duration_days=0)], [replace(line, quantity=-1)]):
        with pytest.raises(ValidationError):
            svc.issue_prescription(d.doctor, d.visit.id, lines)
    assert db.session.scalar(db.select(Prescription)) is None
    assert svc.catalogue(d.doctor) == [active]
    rx = svc.issue_prescription(d.doctor, d.visit.id, [line])
    assert rx.status == PrescriptionStatus.NEW
    assert svc.queue(d.pharmacist) == [rx]
    assert active.stock_quantity == 0
    with pytest.raises(Conflict):
        svc.issue_prescription(d.doctor, d.visit.id, [line])


@pytest.mark.parametrize('quantities, status', [((5, 5), PrescriptionStatus.DISPENSED),
                                                ((2, 0), PrescriptionStatus.PARTIAL),
                                                ((0, 0), PrescriptionStatus.UNAVAILABLE)])
def test_dispensing_dispositions_and_replay(clinical_data, quantities, status):
    d = clinical_data
    rx, medicines = issue(d, (10, 10))
    svc = DispensingService()
    amounts = dict(zip([item.id for item in rx.items], quantities))
    with pytest.raises(AccessDenied):
        svc.process_prescription(d.doctor, rx.id, amounts)
    svc.process_prescription(d.pharmacist, rx.id, amounts)
    assert rx.status == status and rx.dispensed_by == d.pharmacist.id and rx.processed_at
    assert [item.dispensed_quantity for item in rx.items] == list(quantities)
    assert [m.stock_quantity for m in medicines] == [10 - q for q in quantities]
    with pytest.raises(Conflict):
        svc.process_prescription(d.pharmacist, rx.id, amounts)
    assert [m.stock_quantity for m in medicines] == [10 - q for q in quantities]
    movements = db.session.scalars(db.select(StockMovement).order_by(StockMovement.id)).all()
    assert [m.quantity for m in movements] == [q for q in quantities if q]
    note = db.session.scalar(db.select(Notification))
    if status == PrescriptionStatus.DISPENSED:
        assert note is None
    else:
        assert note.user_id == d.doctor.id and status in note.title
    assert ClinicalService().patient_records(d.patient).prescriptions[0].status == status


def test_late_shortage_rolls_back_first_debit_and_all_writes(clinical_data):
    d = clinical_data
    rx, medicines = issue(d, (12, 1))
    svc = DispensingService()
    first, second = [item.id for item in rx.items]
    for amounts in ({}, {first: -1, second: 0}, {first: 6, second: 0}, {first: 1, second: 0, 999: 0}):
        with pytest.raises(ValidationError):
            svc.process_prescription(d.pharmacist, rx.id, amounts)
    with pytest.raises(Conflict, match='Insufficient stock'):
        svc.process_prescription(d.pharmacist, rx.id, {first: 5, second: 5})
    assert [m.stock_quantity for m in medicines] == [12, 1]
    assert rx.status == PrescriptionStatus.NEW and rx.processed_at is None
    assert all(item.dispensed_quantity == 0 for item in rx.items)
    assert db.session.scalar(db.select(StockMovement)) is None
    assert db.session.scalar(db.select(Notification)) is None
    svc.deactivate_medicine(d.pharmacist, medicines[1].id, version=medicines[1].version)
    with pytest.raises(Conflict, match='inactive medicine'):
        svc.process_prescription(d.pharmacist, rx.id, {first: 5, second: 1})
    svc.process_prescription(d.pharmacist, rx.id, {first: 5, second: 0})
    assert [m.stock_quantity for m in medicines] == [7, 1]
    assert rx.status == PrescriptionStatus.PARTIAL


def test_inventory_validation_stale_updates_and_preserved_relationship(clinical_data):
    d = clinical_data
    svc = DispensingService()
    rx, [medicine] = issue(d)
    for actor in (d.patient, d.doctor):
        with pytest.raises(AccessDenied):
            svc.inventory(actor)
        with pytest.raises(AccessDenied):
            svc.change_stock(actor, medicine.id, version=medicine.version, stock_quantity=5)
    with pytest.raises(ValidationError):
        svc.add_medicine(d.pharmacist, name='Test', stock_quantity=-1)
    with pytest.raises(Conflict):
        svc.add_medicine(d.pharmacist, name=medicine.name.upper(), stock_quantity=2)
    with pytest.raises(ValidationError):
        svc.change_stock(d.pharmacist, medicine.id, version=medicine.version, stock_quantity=-1)
    with pytest.raises(NotFound):
        svc.change_stock(d.pharmacist, 999999, version=1, stock_quantity=0)
    old = medicine.version
    svc.change_stock(d.pharmacist, medicine.id, version=old, stock_quantity=8)
    with pytest.raises(Conflict):
        svc.change_stock(d.pharmacist, medicine.id, version=old, stock_quantity=9)
    assert medicine.stock_quantity == 8
    svc.deactivate_medicine(d.pharmacist, medicine.id, version=medicine.version)
    assert svc.catalogue(d.doctor) == []
    assert svc.inventory(d.pharmacist) == [medicine]
    assert rx.items[0].medicine.name == medicine.name
    db.session.delete(medicine)
    with pytest.raises(IntegrityError):
        db.session.flush()
    db.session.rollback()
