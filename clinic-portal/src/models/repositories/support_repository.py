from sqlalchemy import case, func
from sqlalchemy.orm import joinedload, selectinload

from src.extensions import db
from src.models.entities.appointment import (
    BUSY_STATUSES,
    Appointment,
    AppointmentStatus,
    Notification,
)
from src.models.entities.support import (
    EquipmentAsset,
    EquipmentMaintenance,
    EquipmentRequest,
    EquipmentStatus,
    LabRequest,
    LabResult,
    LabSpecimenEvent,
    LabStatus,
)
from src.models.entities.user import ROLE_PATIENT, Doctor, User


class SupportRepository:
    @staticmethod
    def flush():
        db.session.flush()

    @staticmethod
    def _is_sqlite():
        return db.session.get_bind().dialect.name == "sqlite"

    def _lock_id(self, model, value):
        primary_key = next(iter(model.__table__.primary_key.columns))
        statement = db.select(primary_key).where(primary_key == value)
        if not self._is_sqlite():
            statement = statement.with_for_update()
        return db.session.execute(statement).scalar_one_or_none()

    def lock_patient(self, patient_id):
        if self._is_sqlite():
            db.session.execute(
                db.update(User)
                .where(User.id == patient_id)
                .values(failed_login_attempts=User.failed_login_attempts)
            )
        else:
            self._lock_id(User, patient_id)

    def lock_lab_request(self, request_id):
        if self._is_sqlite():
            db.session.execute(
                db.update(LabRequest)
                .where(LabRequest.id == request_id)
                .values(updated_at=LabRequest.updated_at)
            )
        else:
            self._lock_id(LabRequest, request_id)

    def lock_equipment_request(self, request_id):
        if self._is_sqlite():
            db.session.execute(
                db.update(EquipmentRequest)
                .where(EquipmentRequest.id == request_id)
                .values(updated_at=EquipmentRequest.updated_at)
            )
        else:
            self._lock_id(EquipmentRequest, request_id)

    def lock_equipment_asset(self, asset_id):
        if self._is_sqlite():
            db.session.execute(
                db.update(EquipmentAsset)
                .where(EquipmentAsset.id == asset_id)
                .values(updated_at=EquipmentAsset.updated_at)
            )
        else:
            self._lock_id(EquipmentAsset, asset_id)

    def get_doctor_appointment(self, appointment_id, doctor_id):
        statement = (
            db.select(Appointment)
            .where(
                Appointment.id == appointment_id,
                Appointment.doctor_id == doctor_id,
                Appointment.status.in_(BUSY_STATUSES),
                Appointment.scheduled_at.is_not(None),
            )
            .options(joinedload(Appointment.patient))
        )
        return db.session.execute(statement).scalar_one_or_none()

    def list_doctor_appointments(self, doctor_id):
        statement = (
            db.select(Appointment)
            .where(
                Appointment.doctor_id == doctor_id,
                Appointment.status.in_(BUSY_STATUSES),
                Appointment.scheduled_at.is_not(None),
            )
            .options(joinedload(Appointment.patient))
            .order_by(Appointment.scheduled_at.desc(), Appointment.id.desc())
        )
        return db.session.execute(statement).scalars().all()

    def doctor_has_patient_appointment(self, doctor_id, patient_id):
        statement = (
            db.select(Appointment.id)
            .where(
                Appointment.doctor_id == doctor_id,
                Appointment.patient_id == patient_id,
                Appointment.status.in_(BUSY_STATUSES),
                Appointment.scheduled_at.is_not(None),
            )
            .limit(1)
        )
        return db.session.execute(statement).scalar_one_or_none() is not None

    def doctor_can_access_patient(self, doctor_id, patient_id):
        statement = (
            db.select(Appointment.id)
            .where(
                Appointment.doctor_id == doctor_id,
                Appointment.patient_id == patient_id,
                Appointment.status != AppointmentStatus.CANCELLED,
            )
            .limit(1)
        )
        return db.session.execute(statement).scalar_one_or_none() is not None

    def add_lab_request(self, request):
        db.session.add(request)
        return request

    def find_open_lab_request(self, patient_id, test_name):
        statement = (
            db.select(LabRequest)
            .where(
                LabRequest.patient_id == patient_id,
                func.lower(LabRequest.test_name) == test_name.strip().lower(),
                LabRequest.status != LabStatus.COMPLETED,
            )
            .order_by(LabRequest.created_at.desc(), LabRequest.id.desc())
            .limit(1)
        )
        return db.session.execute(statement).scalar_one_or_none()

    def get_lab_request_by_specimen_id(self, specimen_id):
        statement = db.select(LabRequest).where(
            func.lower(LabRequest.specimen_id) == specimen_id.strip().lower()
        )
        return db.session.execute(statement).scalar_one_or_none()

    def get_lab_request(self, request_id):
        statement = (
            db.select(LabRequest)
            .where(LabRequest.id == request_id)
            .options(
                joinedload(LabRequest.patient),
                joinedload(LabRequest.doctor).joinedload(Doctor.user),
                joinedload(LabRequest.appointment),
                joinedload(LabRequest.result),
                selectinload(LabRequest.specimen_events).joinedload(
                    LabSpecimenEvent.actor
                ),
            )
            .execution_options(populate_existing=True)
        )
        return db.session.execute(statement).scalar_one_or_none()

    def list_lab_requests(self, *, include_completed=False):
        statement = db.select(LabRequest)
        if not include_completed:
            statement = statement.where(LabRequest.status != LabStatus.COMPLETED)
        statement = statement.options(
            joinedload(LabRequest.patient),
            joinedload(LabRequest.doctor).joinedload(Doctor.user),
            joinedload(LabRequest.appointment),
            joinedload(LabRequest.result),
            selectinload(LabRequest.specimen_events).joinedload(
                LabSpecimenEvent.actor
            ),
        ).order_by(LabRequest.created_at, LabRequest.id)
        return db.session.execute(statement).scalars().all()

    def list_lab_requests_for_doctor(self, doctor_id):
        statement = (
            db.select(LabRequest)
            .where(LabRequest.doctor_id == doctor_id)
            .options(
                joinedload(LabRequest.patient),
                joinedload(LabRequest.result),
                selectinload(LabRequest.specimen_events).joinedload(
                    LabSpecimenEvent.actor
                ),
            )
            .order_by(LabRequest.created_at.desc(), LabRequest.id.desc())
        )
        return db.session.execute(statement).scalars().all()

    def add_lab_result(self, result):
        db.session.add(result)
        return result

    def add_specimen_event(self, event):
        db.session.add(event)
        return event

    def list_lab_results_for_patient(self, patient_id):
        statement = (
            db.select(LabRequest, LabResult)
            .join(LabRequest.result)
            .where(
                LabRequest.patient_id == patient_id,
                LabRequest.status == LabStatus.COMPLETED,
            )
            .options(
                joinedload(LabRequest.doctor).joinedload(Doctor.user),
                selectinload(LabRequest.specimen_events),
            )
            .order_by(LabResult.published_at.desc(), LabResult.id.desc())
        )
        return db.session.execute(statement).all()

    def list_doctor_patients(self, doctor_id):
        statement = (
            db.select(User)
            .join(Appointment, Appointment.patient_id == User.id)
            .where(
                Appointment.doctor_id == doctor_id,
                Appointment.status.in_(BUSY_STATUSES),
                Appointment.scheduled_at.is_not(None),
                User.role == ROLE_PATIENT,
                User.account_status == "active",
            )
            .distinct()
            .order_by(User.name)
        )
        return db.session.execute(statement).scalars().all()

    def add_equipment_request(self, request):
        db.session.add(request)
        return request

    def get_equipment_request(self, request_id):
        statement = (
            db.select(EquipmentRequest)
            .where(EquipmentRequest.id == request_id)
            .options(
                joinedload(EquipmentRequest.doctor).joinedload(Doctor.user),
                joinedload(EquipmentRequest.patient),
            )
            .execution_options(populate_existing=True)
        )
        return db.session.execute(statement).scalar_one_or_none()

    def list_equipment_requests(self):
        urgency_order = case(
            (EquipmentRequest.urgency == "Urgent", 0),
            (EquipmentRequest.urgency == "Normal", 1),
            else_=2,
        )
        status_order = case(
            (EquipmentRequest.status == EquipmentStatus.PENDING, 0),
            else_=1,
        )
        statement = (
            db.select(EquipmentRequest)
            .options(
                joinedload(EquipmentRequest.doctor).joinedload(Doctor.user),
                joinedload(EquipmentRequest.patient),
            )
            .order_by(
                urgency_order,
                status_order,
                EquipmentRequest.created_at,
                EquipmentRequest.id,
            )
        )
        return db.session.execute(statement).scalars().all()

    def list_equipment_requests_for_doctor(self, doctor_id):
        statement = (
            db.select(EquipmentRequest)
            .where(EquipmentRequest.doctor_id == doctor_id)
            .options(joinedload(EquipmentRequest.patient))
            .order_by(EquipmentRequest.created_at.desc(), EquipmentRequest.id.desc())
        )
        return db.session.execute(statement).scalars().all()

    def add_equipment_asset(self, asset):
        db.session.add(asset)
        return asset

    def get_equipment_asset_by_tag(self, asset_tag):
        statement = db.select(EquipmentAsset).where(
            func.lower(EquipmentAsset.asset_tag) == asset_tag.strip().lower()
        )
        return db.session.execute(statement).scalar_one_or_none()

    def get_equipment_asset(self, asset_id):
        statement = (
            db.select(EquipmentAsset)
            .where(EquipmentAsset.id == asset_id)
            .options(
                selectinload(EquipmentAsset.maintenance_entries).joinedload(
                    EquipmentMaintenance.manager
                )
            )
            .execution_options(populate_existing=True)
        )
        return db.session.execute(statement).scalar_one_or_none()

    def list_equipment_assets(self):
        statement = (
            db.select(EquipmentAsset)
            .where(EquipmentAsset.is_active.is_(True))
            .options(
                selectinload(EquipmentAsset.maintenance_entries).joinedload(
                    EquipmentMaintenance.manager
                )
            )
            .order_by(EquipmentAsset.asset_tag, EquipmentAsset.id)
        )
        return db.session.execute(statement).scalars().all()

    def add_equipment_maintenance(self, entry):
        db.session.add(entry)
        return entry

    def list_active_users_with_role(self, role):
        statement = db.select(User.id).where(
            User.role == role,
            User.account_status == "active",
        )
        return list(db.session.execute(statement).scalars().all())

    def get_user(self, user_id):
        return db.session.get(User, user_id)

    def get_doctor(self, doctor_id):
        return db.session.get(Doctor, doctor_id)

    def add_notification(self, user_id, title, body):
        notification = Notification.build(
            user_id=user_id, title=title, body=body
        )
        db.session.add(notification)
        return notification
