from dataclasses import dataclass
from datetime import datetime

from src.exceptions import Conflict, IllegalTransition, NotFound, ValidationError
from src.models.entities.appointment import AppointmentStatus
from src.models.entities.pharmacy import Medicine, Prescription, PrescriptionItem, PrescriptionStatus
from src.models.entities.user import ROLE_DOCTOR, ROLE_PHARMACIST
from src.models.repositories.clinical_repository import ClinicalRepository
from src.models.repositories.medicine_repository import MedicineRepository
from src.models.repositories.notification_repository import NotificationRepository
from src.models.repositories.prescription_repository import PrescriptionRepository
from src.models.repositories.user_repository import UserRepository
from src.models.services.clinical_service import ClinicalService
from src.models.services.clinical_transactions import (
    MAX_DURATION_DAYS,
    MAX_ITEMS,
    MAX_QUANTITY,
    atomic_command,
    require_actor,
    validated_int,
    validated_text,
)


@dataclass(frozen=True)
class PrescriptionLine:
    medicine_id: int
    dose: str
    duration_days: int
    quantity: int


class DispensingService:
    def __init__(self):
        self.medicines = MedicineRepository()
        self.prescriptions = PrescriptionRepository()
        self.notifications = NotificationRepository()
        self.users = UserRepository()
        self.clinical = ClinicalService()

    def catalogue(self, doctor):
        require_actor(doctor, ROLE_DOCTOR)
        return self.medicines.list_all(active_only=True)

    def prescribing_visit(self, doctor, appointment_id, *, lock=False):
        appointment = self.clinical.owned_appointment(doctor, appointment_id, lock=lock)
        report = ClinicalRepository.get_report(appointment.id)
        if report is None or appointment.status != AppointmentStatus.COMPLETED or report.author_id != doctor.id:
            raise IllegalTransition("A completed visit with your report is required.")
        if report.prescription is not None:
            raise Conflict("This visit already has a prescription.")
        return appointment, report

    @atomic_command
    def issue_prescription(self, doctor, appointment_id, lines):
        require_actor(doctor, ROLE_DOCTOR)
        if not 1 <= len(lines) <= MAX_ITEMS:
            raise ValidationError(f"Enter between 1 and {MAX_ITEMS} medicine lines.")
        items = []
        ids = set()
        for line in lines:
            medicine_id = validated_int(line.medicine_id, "Medicine ID", 1, 2_147_483_647)
            if medicine_id in ids:
                raise ValidationError("Select each medicine only once.")
            ids.add(medicine_id)
            items.append(PrescriptionItem(
                medicine_id=medicine_id,
                dose=validated_text(line.dose, "Dose", 120),
                duration_days=validated_int(line.duration_days, "Duration", 1, MAX_DURATION_DAYS),
                quantity=validated_int(line.quantity, "Quantity", 1, MAX_QUANTITY),
            ))
        _, report = self.prescribing_visit(doctor, appointment_id, lock=True)
        if self.medicines.lock_active_ids(ids) != ids:
            raise ValidationError("Select only active medicines from the catalogue.")
        prescription = Prescription(report_id=report.id, items=items)
        self.prescriptions.add(prescription)
        self.prescriptions.flush()
        self.users.add_audit(
            user_id=doctor.id,
            action="prescription_issued",
            entity="prescription",
            entity_id=prescription.id,
        )
        return prescription

    def queue(self, pharmacist):
        require_actor(pharmacist, ROLE_PHARMACIST)
        return self.prescriptions.list_queue()

    def get_prescription(self, pharmacist, prescription_id):
        require_actor(pharmacist, ROLE_PHARMACIST)
        prescription = self.prescriptions.get(prescription_id)
        if prescription is None:
            raise NotFound("Prescription not found.")
        return prescription

    @atomic_command
    def process_prescription(self, pharmacist, prescription_id, quantities):
        prescription = self.get_prescription(pharmacist, prescription_id)
        if prescription.status != PrescriptionStatus.NEW:
            raise IllegalTransition("This prescription has already been processed.")
        if not prescription.items or set(quantities) != {item.id for item in prescription.items}:
            raise ValidationError("Enter the dispensed quantity for every prescription line.")
        for item in prescription.items:
            validated_int(quantities[item.id], "Dispensed quantity", 0, item.quantity)

        if all(quantities[item.id] == item.quantity for item in prescription.items):
            status = PrescriptionStatus.DISPENSED
        elif any(quantities.values()):
            status = PrescriptionStatus.PARTIAL
        else:
            status = PrescriptionStatus.UNAVAILABLE

        # The conditional UPDATE claims the New row before any stock can be debited.
        if not self.prescriptions.close_if_new(
            prescription.id, status=status, processed_at=datetime.utcnow(), dispensed_by=pharmacist.id,
        ):
            raise IllegalTransition("This prescription has already been processed.")
        for item in sorted(prescription.items, key=lambda line: line.medicine_id):
            quantity = quantities[item.id]
            if not quantity:
                continue
            if not self.medicines.debit(item.medicine_id, quantity):
                raise Conflict(f"Insufficient stock or inactive medicine: {item.medicine.name}. "
                               "Review the available stock and enter only what was dispensed.")
            item.dispensed_quantity = quantity
            self.prescriptions.add_stock_movement(item.id, quantity)
        if status != PrescriptionStatus.DISPENSED:
            self.notifications.create(
                user_id=prescription.report.author_id,
                title=f"Prescription #{prescription.id}: {status}",
                body="Review the dispensing outcome in the patient's history.",
            )
        self.users.add_audit(
            user_id=pharmacist.id,
            action="prescription_processed",
            entity="prescription",
            entity_id=prescription.id,
        )
        return prescription

    def inventory(self, pharmacist):
        require_actor(pharmacist, ROLE_PHARMACIST)
        return self.medicines.list_all()

    @atomic_command
    def add_medicine(self, pharmacist, *, name, stock_quantity):
        require_actor(pharmacist, ROLE_PHARMACIST)
        name = validated_text(name, "Medicine name", 120)
        name_key = validated_text(name.casefold(), "Normalized medicine name", 255)
        quantity = validated_int(stock_quantity, "Stock quantity", 0, MAX_QUANTITY)
        medicine = Medicine(name=name, name_key=name_key, stock_quantity=quantity)
        self.medicines.add(medicine)
        self.medicines.flush()
        self.users.add_audit(
            user_id=pharmacist.id,
            action="medicine_added",
            entity="medicine",
            entity_id=medicine.id,
        )
        return medicine

    @atomic_command
    def change_stock(self, pharmacist, medicine_id, *, version, stock_quantity):
        require_actor(pharmacist, ROLE_PHARMACIST)
        quantity = validated_int(stock_quantity, "Stock quantity", 0, MAX_QUANTITY)
        self._update_inventory(medicine_id, version, stock_quantity=quantity)
        self.users.add_audit(
            user_id=pharmacist.id,
            action="medicine_stock_changed",
            entity="medicine",
            entity_id=medicine_id,
        )

    @atomic_command
    def deactivate_medicine(self, pharmacist, medicine_id, *, version):
        require_actor(pharmacist, ROLE_PHARMACIST)
        self._update_inventory(medicine_id, version, is_active=False)
        self.users.add_audit(
            user_id=pharmacist.id,
            action="medicine_deactivated",
            entity="medicine",
            entity_id=medicine_id,
        )

    def _update_inventory(self, medicine_id, version, **values):
        validated_int(version, "Inventory version", 1, 2_147_483_647)
        if not self.medicines.update_if_current(medicine_id, version, **values):
            if self.medicines.get_by_id(medicine_id) is None:
                raise NotFound("Medicine not found.")
            raise Conflict("The medicine changed or was deactivated. Refresh and try again.")
