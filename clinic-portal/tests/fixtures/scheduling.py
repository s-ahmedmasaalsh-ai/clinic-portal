"""مصانع بيانات اختبارات الجدولة (SDD 4.4.2: tests/fixtures)."""

import bcrypt
import itertools
from datetime import date, datetime, time

from src.extensions import db
from src.models.entities.appointment import (
    Appointment,
    AppointmentStatus,
    WorkingHours,
)
from src.models.entities.user import (
    Doctor,
    ROLE_ADMIN,
    ROLE_DOCTOR,
    ROLE_PATIENT,
    Specialty,
    User,
)


PASSWORD = "StrongPassword123!"

# مرجع زمني ثابت: الجمعة 2026-12-04 08:00، والاثنين التالي 2026-12-07.
NOW = datetime(2026, 12, 4, 8, 0, 0)
MONDAY = date(2026, 12, 7)  # weekday() == 0
SUNDAY = date(2026, 12, 6)  # weekday() == 6

_counter = itertools.count(1)


def fixed_clock() -> datetime:
    return NOW


def next_id() -> int:
    return next(_counter)


def create_user(role=ROLE_PATIENT, *, name=None, email=None, active=True) -> User:
    n = next_id()
    user = User(
        name=name or f"{role.title()} {n}",
        email=email or f"{role}{n}@clinic.test",
        role=role,
        account_status="active" if active else "suspended",
        failed_login_attempts=0,
    )
    # نفس خوارزمية bcrypt لكن بتكلفة 4 في مصانع الاختبار لتسريع الـ suite.
    user.password_hash = bcrypt.hashpw(
        PASSWORD.encode("utf-8"), bcrypt.gensalt(rounds=4)
    ).decode("utf-8")
    db.session.add(user)
    db.session.flush()
    return user


def create_specialty(name=None, *, active=True) -> Specialty:
    n = next_id()
    specialty = Specialty(name=name or f"Specialty {n}", is_active=active)
    db.session.add(specialty)
    db.session.flush()
    return specialty


def create_doctor(
    specialty=None,
    *,
    active=True,
    minutes=30,
    working_days=range(5),
    start=time(9, 0),
    end=time(12, 0),
) -> Doctor:
    specialty = specialty or create_specialty()
    user = create_user(
        ROLE_DOCTOR, name=f"Dr. Test {next_id()}", active=active
    )
    doctor = Doctor(
        user_id=user.id,
        specialty_id=specialty.id,
        clinic_room="B201",
        consultation_minutes=minutes,
        bio="Experienced test physician.",
    )
    db.session.add(doctor)
    db.session.flush()
    for weekday in working_days:
        db.session.add(
            WorkingHours(
                doctor_id=user.id,
                weekday=weekday,
                start_time=start,
                end_time=end,
            )
        )
    db.session.flush()
    return doctor


def create_clinic() -> dict:
    admin = create_user(ROLE_ADMIN, name="Admin One")
    specialty = create_specialty("Cardiology")
    doctor = create_doctor(specialty=specialty)
    patient = create_user(ROLE_PATIENT, name="Pat One")
    db.session.commit()
    # حمّل الخصائص المطلوبة ثم افصل الكائنات حتى تُقرأ بأمان خارج app_context في الاختبارات.
    _ = (
        admin.id, admin.email, admin.name, admin.role,
        specialty.id, specialty.name,
        doctor.user_id, doctor.specialty_id, doctor.consultation_minutes,
        doctor.clinic_room, doctor.user.name, doctor.specialty.name,
        patient.id, patient.email, patient.name, patient.role,
    )
    db.session.expunge_all()
    return {
        "admin": admin,
        "specialty": specialty,
        "doctor": doctor,
        "patient": patient,
    }


def create_request(patient, doctor, *, reason="Checkup", status=None) -> Appointment:
    appt = Appointment(
        patient_id=patient.id,
        doctor_id=doctor.user_id,
        reason=reason,
        status=status or AppointmentStatus.REQUESTED.value,
    )
    db.session.add(appt)
    db.session.flush()
    return appt


def login(client, user_or_email):
    email = (
        user_or_email
        if isinstance(user_or_email, str)
        else user_or_email.email
    )
    return client.post(
        "/auth/login",
        data={"email": email, "password": PASSWORD},
        follow_redirects=False,
    )
