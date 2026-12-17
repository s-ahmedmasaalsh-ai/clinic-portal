"""
إضافة حسابات وتخصصات ودكاترة تجريبية.

التشغيل من root المشروع:

    python -m deployment.seed

مهم:
- السكريبت لا يمسح قاعدة البيانات.
- لو الحساب أو التخصص موجود، لا يكرره.
- كلمات المرور هنا للتجربة المحلية فقط.
- يضيف أصنافاً وهمية وموعد كشف تجريبياً دون تعديل المخزون الموجود.
"""

from datetime import datetime, time, timedelta

from src import create_app
from src.extensions import db
from src.models.entities.appointment import Appointment, AppointmentStatus, WorkingHours
from src.models.entities.pharmacy import Medicine
from src.models.entities.user import (
    ROLE_ADMIN,
    ROLE_DOCTOR,
    ROLE_EQUIPMENT_MANAGER,
    ROLE_LAB_TECHNICIAN,
    ROLE_PATIENT,
    ROLE_PHARMACIST,
    Doctor,
    Specialty,
    User,
)
from src.models.repositories.user_repository import UserRepository

DEMO_PASSWORD = "DemoPassword123!"
DEMO_VISIT_REASON = "Demo only: clinical workflow practice"
DEMO_VISIT_TIME = datetime(2025, 1, 15, 10, 0)


def get_or_create_specialty(name):
    statement = db.select(Specialty).where(Specialty.name == name)
    specialty = db.session.execute(statement).scalar_one_or_none()

    if specialty:
        return specialty

    specialty = Specialty(name=name, is_active=True)
    db.session.add(specialty)

    # flush يعطي التخصص ID بدون commit منفصل.
    db.session.flush()
    return specialty


def get_or_create_user(name, email, role):
    repository = UserRepository()
    user = repository.find_by_email(email)

    if user:
        return user

    user = User(
        name=name,
        email=email.lower(),
        role=role,
        account_status="active",
        failed_login_attempts=0,
    )

    user.set_password(DEMO_PASSWORD)
    db.session.add(user)
    db.session.flush()

    return user


def get_or_create_doctor(name, email, specialty, room):
    user = get_or_create_user(name, email, ROLE_DOCTOR)

    if user.role != ROLE_DOCTOR:
        raise ValueError(f"Existing account {email} is not a doctor.")

    doctor = db.session.get(Doctor, user.id)

    if doctor:
        return doctor

    doctor = Doctor(
        user_id=user.id,
        specialty_id=specialty.id,
        clinic_room=room,
        consultation_minutes=30,
        bio=f"Demo {specialty.name} doctor.",
    )

    db.session.add(doctor)
    db.session.flush()
    return doctor


def ensure_working_hours(doctor, weekdays=range(7), start=time(9, 0), end=time(17, 0)):
    existing = {
        row.weekday
        for row in db.session.execute(
            db.select(WorkingHours).where(WorkingHours.doctor_id == doctor.user_id)
        ).scalars()
    }
    for weekday in weekdays:
        if weekday not in existing:
            db.session.add(
                WorkingHours(
                    doctor_id=doctor.user_id,
                    weekday=weekday,
                    start_time=start,
                    end_time=end,
                )
            )


def ensure_clinical_demo(admin, patient, doctor):
    for name, quantity in (("Demo Medicine A", 40), ("Demo Medicine B", 0)):
        key = name.casefold()
        if (
            db.session.scalar(db.select(Medicine.id).where(Medicine.name_key == key))
            is None
        ):
            db.session.add(Medicine(name=name, name_key=key, stock_quantity=quantity))

    if admin.role != ROLE_ADMIN or patient.role != ROLE_PATIENT:
        raise ValueError("Demo admin/patient accounts must have their expected roles.")
    existing_visits = db.session.scalars(
        db.select(Appointment).where(
            Appointment.doctor_id == doctor.user_id,
            db.or_(
                Appointment.reason == DEMO_VISIT_REASON,
                db.func.date(Appointment.scheduled_at) == DEMO_VISIT_TIME.date(),
            ),
        )
    )
    end = DEMO_VISIT_TIME + timedelta(minutes=doctor.consultation_minutes)
    if any(
        (visit.patient_id == patient.id and visit.reason == DEMO_VISIT_REASON)
        or visit.overlaps_interval(DEMO_VISIT_TIME, end)
        for visit in existing_visits
    ):
        return
    visit = Appointment(
        patient_id=patient.id,
        doctor_id=doctor.user_id,
        reason=DEMO_VISIT_REASON,
        status=AppointmentStatus.REQUESTED,
    )
    visit.confirm(DEMO_VISIT_TIME, admin.id, doctor.consultation_minutes)
    db.session.add(visit)


def main():
    app = create_app()
    if not app.config.get("ALLOW_DEMO_SEED", False):
        raise RuntimeError(
            "Refusing to create demo accounts. Set ALLOW_DEMO_SEED=true only "
            "for an explicit local/demo database."
        )

    with app.app_context():
        cardiology = get_or_create_specialty("Cardiology")
        dermatology = get_or_create_specialty("Dermatology")
        pediatrics = get_or_create_specialty("Pediatrics")

        admin = get_or_create_user(
            "Demo Admin",
            "admin@clinic.test",
            ROLE_ADMIN,
        )

        get_or_create_user(
            "Demo Pharmacist",
            "pharmacist@clinic.test",
            ROLE_PHARMACIST,
        )
        get_or_create_user(
            "Demo Lab Technician",
            "lab-technician@clinic.test",
            ROLE_LAB_TECHNICIAN,
        )
        get_or_create_user(
            "Demo Equipment Manager",
            "equipment-manager@clinic.test",
            ROLE_EQUIPMENT_MANAGER,
        )

        patient = get_or_create_user(
            "Demo Patient", "patient@clinic.test", ROLE_PATIENT
        )

        doctor1 = get_or_create_doctor(
            "Dr. Ahmed", "doctor1@clinic.test", cardiology, "A101"
        )
        doctor2 = get_or_create_doctor(
            "Dr. Sara", "doctor2@clinic.test", dermatology, "A102"
        )
        doctor3 = get_or_create_doctor(
            "Dr. Mona", "doctor3@clinic.test", pediatrics, "A103"
        )

        for doctor in (doctor1, doctor2, doctor3):
            ensure_working_hours(doctor)

        ensure_clinical_demo(admin, patient, doctor1)
        db.session.commit()

        print("Demo users, specialties, and doctor working hours are ready.")
        print(f"Demo password: {DEMO_PASSWORD}")
        print("Demo medicine catalogue and clinical practice visit are ready.")
        print("Lab technician: lab-technician@clinic.test")
        print("Equipment manager: equipment-manager@clinic.test")


if __name__ == "__main__":
    main()
