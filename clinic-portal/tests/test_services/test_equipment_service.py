from datetime import date, timedelta

import pytest

from src.exceptions import AccessDenied, Conflict, IllegalTransition, ValidationError
from src.extensions import db
from src.models.entities.appointment import Notification
from src.models.entities.support import EquipmentMaintenance, EquipmentStatus
from src.models.entities.user import ROLE_PATIENT
from src.models.services.equipment_service import EquipmentService
from tests.fixtures.scheduling import create_user
from tests.fixtures.support import create_support_clinic


def test_doctor_request_is_saved_and_sent_to_manager(app):
    with app.app_context():
        clinic = create_support_clinic()
        service = EquipmentService()
        request = service.create_request(
            doctor_id=clinic["doctor"].user_id,
            item_name="ECG machine",
            quantity=2,
            urgency="Urgent",
            patient_id=clinic["patient"].id,
        )

        assert request.status == EquipmentStatus.PENDING
        assert request.patient_id == clinic["patient"].id
        assert request.quantity == 2
        assert (
            db.session.execute(
                db.select(Notification).where(
                    Notification.user_id == clinic["equipment_manager"].id,
                    Notification.title == "New equipment request",
                )
            ).scalar_one_or_none()
            is not None
        )


def test_equipment_queue_is_urgent_first_and_manager_updates_request(app):
    with app.app_context():
        clinic = create_support_clinic()
        service = EquipmentService()
        low = service.create_request(
            clinic["doctor"].user_id,
            "Wheelchair",
            1,
            urgency="Low",
        )
        urgent = service.create_request(
            clinic["doctor"].user_id,
            "ECG machine",
            1,
            urgency="Urgent",
        )

        queue = service.get_manager_queue(clinic["equipment_manager"].id)
        assert queue[0].id == urgent.id
        assert queue[1].id == low.id

        updated = service.update_status(
            clinic["equipment_manager"].id,
            urgent.id,
            EquipmentStatus.UNAVAILABLE,
            expected_date=date.today() + timedelta(days=3),
            manager_note="Expected next week",
        )
        assert updated.manager_note == "Expected next week"
        assert updated.status == EquipmentStatus.UNAVAILABLE
        assert (
            db.session.execute(
                db.select(Notification).where(
                    Notification.user_id == clinic["doctor"].user_id,
                    Notification.title == "Equipment request updated",
                )
            ).scalar_one_or_none()
            is not None
        )

        with pytest.raises(IllegalTransition):
            service.update_status(
                clinic["equipment_manager"].id,
                urgent.id,
                EquipmentStatus.PREPARED,
            )


def test_equipment_request_validates_quantity_patient_and_role(app):
    with app.app_context():
        clinic = create_support_clinic()
        other_patient = create_user(ROLE_PATIENT)
        service = EquipmentService()

        with pytest.raises(ValidationError):
            service.create_request(
                clinic["doctor"].user_id,
                "ECG machine",
                0,
            )

        with pytest.raises(AccessDenied):
            service.create_request(
                clinic["doctor"].user_id,
                "ECG machine",
                1,
                patient_id=other_patient.id,
            )

        with pytest.raises(AccessDenied):
            service.get_manager_queue(clinic["doctor"].user_id)


def test_asset_due_queue_and_maintenance_history_are_manager_controlled(app):
    with app.app_context():
        clinic = create_support_clinic()
        service = EquipmentService()
        today = date.today()
        overdue = service.register_asset(
            clinic["equipment_manager"].id,
            "ecg-001",
            "ECG machine",
            next_maintenance_date=today - timedelta(days=1),
            calibration_due_date=today + timedelta(days=60),
        )
        due_soon = service.register_asset(
            clinic["equipment_manager"].id,
            "LAB-002",
            "Lab centrifuge",
            calibration_due_date=today + timedelta(days=5),
        )

        queue = service.get_asset_queue(clinic["equipment_manager"].id, today=today)
        assert [row["asset"].id for row in queue] == [overdue.id, due_soon.id]
        assert [row["status"] for row in queue] == ["Overdue", "Due soon"]
        assert queue[0]["due_type"] == "Maintenance"
        with pytest.raises(Conflict):
            service.register_asset(
                clinic["equipment_manager"].id, "ECG-001", "Duplicate machine"
            )
        with pytest.raises(AccessDenied):
            service.get_asset_queue(clinic["doctor"].user_id)

        entry = service.record_maintenance(
            manager_id=clinic["equipment_manager"].id,
            asset_id=overdue.id,
            maintenance_type="Maintenance",
            performed_on=today,
            next_due_date=today + timedelta(days=90),
            note="Safety inspection passed",
        )
        db.session.refresh(overdue)
        assert entry.manager_id == clinic["equipment_manager"].id
        assert overdue.next_maintenance_date == today + timedelta(days=90)
        assert db.session.get(EquipmentMaintenance, entry.id) is not None
        assert (
            service.get_asset_queue(clinic["equipment_manager"].id, today=today)[0][
                "asset"
            ].id
            == due_soon.id
        )

        with pytest.raises(ValidationError):
            service.record_maintenance(
                manager_id=clinic["equipment_manager"].id,
                asset_id=overdue.id,
                maintenance_type="Calibration",
                performed_on=today + timedelta(days=1),
            )
