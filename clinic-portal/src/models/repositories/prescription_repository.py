from sqlalchemy.orm import joinedload, selectinload

from src.extensions import db
from src.models.entities.appointment import Appointment
from src.models.entities.clinical import VisitReport
from src.models.entities.pharmacy import (
    Prescription,
    PrescriptionItem,
    PrescriptionStatus,
    StockMovement,
)
from src.models.repositories.base import BaseRepository


class PrescriptionRepository(BaseRepository):
    def __init__(self):
        super().__init__(Prescription)

    def add_stock_movement(self, prescription_item_id, quantity):
        movement = StockMovement(
            prescription_item_id=prescription_item_id,
            quantity=quantity,
        )
        return self.add(movement)

    @staticmethod
    def _details():
        return db.select(Prescription).options(
            selectinload(Prescription.items).joinedload(PrescriptionItem.medicine),
            joinedload(Prescription.report).joinedload(VisitReport.appointment).joinedload(Appointment.patient),
        )

    def get(self, prescription_id):
        return db.session.scalar(self._details().where(Prescription.id == prescription_id))

    def list_queue(self):
        return db.session.scalars(self._details().order_by(
            (Prescription.status == PrescriptionStatus.NEW).desc(),
            Prescription.issued_at.desc(), Prescription.id.desc(),
        )).all()

    @staticmethod
    def close_if_new(prescription_id, **values):
        stmt = (
            db.update(Prescription)
            .where(Prescription.id == prescription_id, Prescription.status == PrescriptionStatus.NEW)
            .values(**values)
            .execution_options(synchronize_session=False)
        )
        return db.session.execute(stmt).rowcount == 1
