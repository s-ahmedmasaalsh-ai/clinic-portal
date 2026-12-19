from sqlalchemy.orm import joinedload

from src.extensions import db
from src.models.entities.appointment import Appointment
from src.models.entities.clinical import VisitReport
from src.models.entities.pharmacy import Prescription, PrescriptionItem


class ClinicalRepository:
    @staticmethod
    def get_appointment(appointment_id, *, lock_for_doctor_id=None):
        stmt = db.select(Appointment).where(Appointment.id == appointment_id)
        if lock_for_doctor_id is not None:
            if db.session.get_bind().dialect.name == "sqlite":
                # SQLite has no row locks. Acquire its write lock before refreshing the visit.
                db.session.execute(
                    db.update(Appointment)
                    .where(Appointment.id == appointment_id, Appointment.doctor_id == lock_for_doctor_id)
                    .values(updated_at=Appointment.updated_at)
                    .execution_options(synchronize_session=False)
                )
            else:
                stmt = stmt.with_for_update()
            stmt = stmt.execution_options(populate_existing=True)
        return db.session.scalar(stmt)

    @staticmethod
    def get_report(appointment_id):
        return db.session.scalar(db.select(VisitReport).where(VisitReport.appointment_id == appointment_id))

    @staticmethod
    def add_report(report):
        db.session.add(report)
        return report

    @staticmethod
    def add_follow_up(follow_up):
        db.session.add(follow_up)
        return follow_up

    @staticmethod
    def flush():
        db.session.flush()

    @staticmethod
    def list_reports(patient_id):
        stmt = (
            db.select(VisitReport)
            .join(VisitReport.appointment)
            .where(Appointment.patient_id == patient_id)
            .options(
                joinedload(VisitReport.appointment),
                joinedload(VisitReport.prescription)
                .selectinload(Prescription.items)
                .joinedload(PrescriptionItem.medicine),
            )
            .order_by(VisitReport.published_at.desc(), VisitReport.id.desc())
        )
        return db.session.scalars(stmt).all()
