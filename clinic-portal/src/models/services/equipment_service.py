from datetime import date, datetime, timedelta

from sqlalchemy.exc import IntegrityError, OperationalError

from src.exceptions import AccessDenied, Conflict, NotFound, ValidationError
from src.extensions import db
from src.models.entities.support import (
    EQUIPMENT_URGENCIES,
    MAX_EQUIPMENT_QUANTITY,
    EquipmentAsset,
    EquipmentMaintenance,
    EquipmentRequest,
    EquipmentStatus,
)
from src.models.entities.user import (
    ROLE_DOCTOR,
    ROLE_EQUIPMENT_MANAGER,
    ROLE_PATIENT,
)
from src.models.repositories.support_repository import SupportRepository
from src.models.repositories.user_repository import UserRepository


class EquipmentService:
    def __init__(self, repo=None):
        self.repo = repo or SupportRepository()
        self.users = UserRepository()

    def _check_doctor(self, doctor_id):
        doctor = self.repo.get_user(doctor_id)
        if (
            doctor is None
            or doctor.role != ROLE_DOCTOR
            or doctor.account_status != "active"
        ):
            raise AccessDenied("An active doctor account is required.")
        if self.repo.get_doctor(doctor_id) is None:
            raise NotFound("Doctor profile not found.")
        return doctor

    def _check_manager(self, manager_id):
        manager = self.repo.get_user(manager_id)
        if (
            manager is None
            or manager.role != ROLE_EQUIPMENT_MANAGER
            or manager.account_status != "active"
        ):
            raise AccessDenied("An active equipment manager account is required.")
        return manager

    def get_doctor_patients(self, doctor_id):
        self._check_doctor(doctor_id)
        return self.repo.list_doctor_patients(doctor_id)

    def list_for_doctor(self, doctor_id):
        self._check_doctor(doctor_id)
        return self.repo.list_equipment_requests_for_doctor(doctor_id)

    def get_manager_queue(self, manager_id):
        self._check_manager(manager_id)
        return self.repo.list_equipment_requests()

    @staticmethod
    def _clean_today(today):
        if today is None:
            return date.today()
        if not isinstance(today, date) or isinstance(today, datetime):
            raise ValidationError("Enter a valid calendar date.")
        return today

    @staticmethod
    def _asset_due_summary(asset, today):
        due_dates = [
            ("Calibration", asset.calibration_due_date),
            ("Maintenance", asset.next_maintenance_date),
        ]
        due_dates = [(kind, due) for kind, due in due_dates if due is not None]
        if not due_dates:
            due_type, due_date, status = None, None, "Unscheduled"
        else:
            due_type, due_date = min(due_dates, key=lambda item: item[1])
            if due_date < today:
                status = "Overdue"
            elif due_date == today:
                status = "Due today"
            elif due_date <= today + timedelta(days=30):
                status = "Due soon"
            else:
                status = "Scheduled"
        return {
            "asset": asset,
            "due_type": due_type,
            "due_date": due_date,
            "status": status,
        }

    @staticmethod
    def _sort_asset_rows(rows):
        status_order = {
            "Overdue": 0,
            "Due today": 1,
            "Due soon": 2,
            "Scheduled": 3,
            "Unscheduled": 4,
        }
        return sorted(
            rows,
            key=lambda row: (
                status_order[row["status"]],
                row["due_date"] or date.max,
                row["asset"].asset_tag,
            ),
        )

    def get_asset_queue(self, manager_id, *, today=None):
        self._check_manager(manager_id)
        today = self._clean_today(today)
        rows = [
            self._asset_due_summary(asset, today)
            for asset in self.repo.list_equipment_assets()
        ]
        return self._sort_asset_rows(rows)

    def get_asset_availability(self, doctor_id, *, today=None):
        self._check_doctor(doctor_id)
        today = self._clean_today(today)
        rows = self._sort_asset_rows(
            [
                self._asset_due_summary(asset, today)
                for asset in self.repo.list_equipment_assets()
            ]
        )
        return [
            {
                "asset_tag": row["asset"].asset_tag,
                "name": row["asset"].name,
                "due_type": row["due_type"],
                "due_date": row["due_date"],
                "status": row["status"],
            }
            for row in rows
        ]

    def register_asset(
        self,
        manager_id,
        asset_tag,
        name,
        next_maintenance_date=None,
        calibration_due_date=None,
    ):
        manager = self._check_manager(manager_id)
        tag = " ".join((asset_tag or "").split()).upper()
        name = " ".join((name or "").split())
        if not tag or len(tag) > 64:
            raise ValidationError("Enter an asset tag of 1 to 64 characters.")
        if not name or len(name) > 120:
            raise ValidationError("Enter an equipment name of 1 to 120 characters.")
        for due_date in (next_maintenance_date, calibration_due_date):
            if due_date is not None and (
                not isinstance(due_date, date) or isinstance(due_date, datetime)
            ):
                raise ValidationError("Enter valid equipment due dates.")
        if self.repo.get_equipment_asset_by_tag(tag) is not None:
            raise Conflict("An equipment asset with this tag already exists.")

        asset = EquipmentAsset(
            asset_tag=tag,
            name=name,
            next_maintenance_date=next_maintenance_date,
            calibration_due_date=calibration_due_date,
            created_by=manager.id,
        )
        try:
            self.repo.add_equipment_asset(asset)
            db.session.flush()
            self.users.add_audit(
                user_id=manager.id,
                action="equipment_asset_registered",
                entity="equipment_asset",
                entity_id=asset.id,
            )
            db.session.commit()
            return asset
        except (IntegrityError, OperationalError) as exc:
            db.session.rollback()
            raise Conflict("The equipment asset could not be saved.") from exc
        except Exception:
            db.session.rollback()
            raise

    def record_maintenance(
        self,
        manager_id,
        asset_id,
        maintenance_type,
        performed_on,
        next_due_date=None,
        note=None,
    ):
        manager = self._check_manager(manager_id)
        if maintenance_type not in {"Maintenance", "Calibration"}:
            raise ValidationError("Choose Maintenance or Calibration.")
        if not isinstance(performed_on, date) or isinstance(performed_on, datetime):
            raise ValidationError("Enter a valid completion date.")
        if performed_on > date.today():
            raise ValidationError("A maintenance action cannot be dated in the future.")
        if next_due_date is not None and (
            not isinstance(next_due_date, date)
            or isinstance(next_due_date, datetime)
            or next_due_date < performed_on
        ):
            raise ValidationError("Next due date must be on or after the action date.")
        note = (note or "").strip() or None
        if note and len(note) > 500:
            raise ValidationError(
                "The maintenance note must be at most 500 characters."
            )

        try:
            self.repo.lock_equipment_asset(asset_id)
            asset = self.repo.get_equipment_asset(asset_id)
            if asset is None:
                raise NotFound("Equipment asset not found.")
            db.session.refresh(asset)
            entry = EquipmentMaintenance(
                asset_id=asset.id,
                maintenance_type=maintenance_type,
                performed_on=performed_on,
                next_due_date=next_due_date,
                manager_id=manager.id,
                note=note,
            )
            self.repo.add_equipment_maintenance(entry)
            if maintenance_type == "Calibration":
                asset.calibration_due_date = next_due_date
            else:
                asset.next_maintenance_date = next_due_date
            db.session.flush()
            self.users.add_audit(
                user_id=manager.id,
                action="equipment_maintenance_recorded",
                entity="equipment_asset",
                entity_id=asset.id,
            )
            db.session.commit()
            return entry
        except (IntegrityError, OperationalError) as exc:
            db.session.rollback()
            raise Conflict("The maintenance entry could not be saved.") from exc
        except Exception:
            db.session.rollback()
            raise

    def create_request(
        self,
        doctor_id,
        item_name,
        quantity,
        urgency="Normal",
        patient_id=None,
    ):
        doctor = self._check_doctor(doctor_id)
        name = " ".join((item_name or "").split())
        if not name or len(name) > 120:
            raise ValidationError("Enter an equipment name of 1 to 120 characters.")
        if type(quantity) is not int or not 1 <= quantity <= MAX_EQUIPMENT_QUANTITY:
            raise ValidationError(
                f"Quantity must be between 1 and {MAX_EQUIPMENT_QUANTITY}."
            )
        if urgency not in EQUIPMENT_URGENCIES:
            raise ValidationError("Choose a valid urgency.")

        patient = None
        if patient_id:
            patient = self.repo.get_user(patient_id)
            if (
                patient is None
                or patient.role != ROLE_PATIENT
                or patient.account_status != "active"
            ):
                raise NotFound("Patient not found or unavailable.")
            if not self.repo.doctor_has_patient_appointment(doctor.id, patient.id):
                raise AccessDenied(
                    "You can only request equipment for your own patient."
                )

        try:
            equipment_request = EquipmentRequest(
                doctor_id=doctor.id,
                patient_id=patient.id if patient else None,
                item_name=name,
                quantity=quantity,
                urgency=urgency,
                status=EquipmentStatus.PENDING,
            )
            self.repo.add_equipment_request(equipment_request)
            db.session.flush()

            body = (
                f"Dr. {doctor.name} needs {quantity} × {name} "
                f"(request #{equipment_request.id})."
            )[:255]
            for manager_id in self.repo.list_active_users_with_role(
                ROLE_EQUIPMENT_MANAGER
            ):
                self.repo.add_notification(
                    manager_id,
                    "New equipment request",
                    body,
                )
            self.users.add_audit(
                user_id=doctor.id,
                action="equipment_requested",
                entity="equipment_request",
                entity_id=equipment_request.id,
            )
            db.session.commit()
            return equipment_request
        except (IntegrityError, OperationalError) as exc:
            db.session.rollback()
            raise Conflict(
                "The equipment request could not be saved. Please try again."
            ) from exc
        except Exception:
            db.session.rollback()
            raise

    def update_status(
        self,
        manager_id,
        request_id,
        new_status,
        expected_date=None,
        manager_note=None,
    ):
        manager = self._check_manager(manager_id)
        if new_status not in (EquipmentStatus.PREPARED, EquipmentStatus.UNAVAILABLE):
            raise ValidationError("Choose a valid equipment status.")
        if expected_date is not None and (
            not isinstance(expected_date, date) or isinstance(expected_date, datetime)
        ):
            raise ValidationError("Enter a valid expected date.")
        if expected_date is not None and expected_date < date.today():
            raise ValidationError("Expected availability cannot be in the past.")
        note = (manager_note or "").strip() or None
        if note and len(note) > 500:
            raise ValidationError("The note must be at most 500 characters.")

        try:
            self.repo.lock_equipment_request(request_id)
            equipment_request = self.repo.get_equipment_request(request_id)
            if equipment_request is None:
                raise NotFound("Equipment request not found.")
            db.session.refresh(equipment_request)
            equipment_request.transition_to(new_status)
            equipment_request.manager_id = manager.id
            equipment_request.expected_date = expected_date
            equipment_request.manager_note = note
            self.repo.add_notification(
                equipment_request.doctor_id,
                "Equipment request updated",
                f"Request #{equipment_request.id} for {equipment_request.item_name} is {new_status}.",
            )
            self.users.add_audit(
                user_id=manager.id,
                action="equipment_request_status_updated",
                entity="equipment_request",
                entity_id=equipment_request.id,
            )
            db.session.commit()
            return equipment_request
        except (IntegrityError, OperationalError) as exc:
            db.session.rollback()
            raise Conflict(
                "The equipment request could not be updated. Please try again."
            ) from exc
        except Exception:
            db.session.rollback()
            raise
