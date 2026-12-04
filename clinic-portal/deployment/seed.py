"""
إضافة حسابات وتخصصات ودكاترة وساعات عمل تجريبية.

التشغيل من root المشروع:

    python -m deployment.seed

مهم:
- السكريبت لا يمسح قاعدة البيانات.
- لو الحساب أو التخصص أو ساعات العمل موجودة، لا يكررها.
- كلمات المرور هنا للتجربة المحلية فقط.
- الأدوية تعتمد على موديلات الشخص الرابع، لذلك تُضاف بعد دمج شغله.
"""

from datetime import time

from src import create_app
from src.extensions import db
from src.models.entities.appointment import WorkingHours
from src.models.entities.user import (
    Doctor,
    ROLE_ADMIN,
    ROLE_DOCTOR,
    ROLE_PATIENT,
    ROLE_PHARMACIST,
    Specialty,
    User,
)
from src.models.repositories.user_repository import UserRepository


DEMO_PASSWORD = "DemoPassword123!"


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
        raise ValueError(
            f"Existing account {email} is not a doctor."
        )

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
    """
    إضافة ساعات العمل للدكتور بدون تكرار (شخص 3 — FR6).

    نستخدم 09:00–17:00 طوال أيام الأسبوع في البيانات التجريبية حتى يتمكن
    المعيد من تجربة الجدولة في أي يوم، مع إمكانية تعديلها من قاعدة البيانات.
    """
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


def main():
    app = create_app()

    with app.app_context():
        cardiology = get_or_create_specialty("Cardiology")
        dermatology = get_or_create_specialty("Dermatology")
        pediatrics = get_or_create_specialty("Pediatrics")

        get_or_create_user(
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
            "Demo Patient",
            "patient@clinic.test",
            ROLE_PATIENT,
        )

        doctors = [
            get_or_create_doctor(
                "Dr. Ahmed",
                "doctor1@clinic.test",
                cardiology,
                "A101",
            ),
            get_or_create_doctor(
                "Dr. Sara",
                "doctor2@clinic.test",
                dermatology,
                "A102",
            ),
            get_or_create_doctor(
                "Dr. Mona",
                "doctor3@clinic.test",
                pediatrics,
                "A103",
            ),
        ]

        for doctor in doctors:
            ensure_working_hours(doctor)

        db.session.commit()

        print("Demo users, specialties, and doctor working hours are ready.")
        print(f"Demo password: {DEMO_PASSWORD}")
        print("Add medicines after merging the pharmacy module.")


if __name__ == "__main__":
    main()
