from datetime import timedelta

from src.extensions import db
from src.models.entities.appointment import Appointment, AppointmentStatus
from src.models.entities.user import ROLE_EQUIPMENT_MANAGER, ROLE_LAB_TECHNICIAN
from tests.fixtures.scheduling import NOW, create_clinic, create_user


def create_support_clinic():
    clinic = create_clinic()
    lab_technician = create_user(ROLE_LAB_TECHNICIAN, name="Lab Tech One")
    equipment_manager = create_user(
        ROLE_EQUIPMENT_MANAGER, name="Equipment Manager One"
    )
    appointment = Appointment(
        patient_id=clinic["patient"].id,
        doctor_id=clinic["doctor"].user_id,
        scheduled_at=NOW + timedelta(days=1),
        duration_minutes=30,
        status=AppointmentStatus.CONFIRMED,
    )
    db.session.add(appointment)
    db.session.commit()
    return {
        **clinic,
        "lab_technician": lab_technician,
        "equipment_manager": equipment_manager,
        "appointment": appointment,
    }
