from datetime import datetime, time

import pytest

from src.exceptions import AccessDenied, Conflict, NotFound, ValidationError
from src.extensions import db
from src.models.entities.user import (
    ROLE_ADMIN,
    ROLE_DOCTOR,
    ROLE_PATIENT,
    ROLE_PHARMACIST,
    AuditLog,
    Doctor,
    User,
)
from src.models.services.scheduling_service import SchedulingService
from src.models.services.user_service import UserService
from tests.fixtures.scheduling import (
    MONDAY,
    PASSWORD,
    create_clinic,
    create_specialty,
    create_user,
    fixed_clock,
)


def make_service():
    return UserService(clock=fixed_clock)


def audit_actions():
    rows = db.session.execute(db.select(AuditLog)).scalars().all()
    return [row.action for row in rows]


def test_admin_creates_accounts_for_every_role(app):
    with app.app_context():
        data = create_clinic()
        service = make_service()

        patient = service.create_account(
            admin_id=data["admin"].id,
            name="New Patient",
            email="New.Patient@Clinic.Test",
            password=PASSWORD,
            role=ROLE_PATIENT,
            phone="0100 000 0000",
        )

        assert patient.role == ROLE_PATIENT
        assert patient.email == "new.patient@clinic.test"
        assert patient.account_status == "active"
        assert patient.check_password(PASSWORD)
        assert patient.doctor_profile is None

        pharmacist = service.create_account(
            admin_id=data["admin"].id,
            name="New Pharmacist",
            email="new.pharmacist@clinic.test",
            password=PASSWORD,
            role=ROLE_PHARMACIST,
        )
        assert pharmacist.role == ROLE_PHARMACIST

        doctor = service.create_account(
            admin_id=data["admin"].id,
            name="Dr. New",
            email="new.doctor@clinic.test",
            password=PASSWORD,
            role=ROLE_DOCTOR,
            specialty_id=data["specialty"].id,
            clinic_room="C3",
            consultation_minutes=45,
        )

        assert doctor.doctor_profile.specialty_id == data["specialty"].id
        assert doctor.doctor_profile.clinic_room == "C3"
        assert doctor.doctor_profile.consultation_minutes == 45
        assert audit_actions().count("account_created") == 3


def test_create_doctor_needs_an_active_specialty(app):
    with app.app_context():
        data = create_clinic()
        service = make_service()
        hidden = create_specialty("Closed Specialty", active=False)
        db.session.commit()

        with pytest.raises(ValidationError, match="active specialty"):
            service.create_account(
                admin_id=data["admin"].id,
                name="Dr. No Specialty",
                email="no.specialty@clinic.test",
                password=PASSWORD,
                role=ROLE_DOCTOR,
            )

        with pytest.raises(ValidationError, match="active specialty"):
            service.create_account(
                admin_id=data["admin"].id,
                name="Dr. Hidden Specialty",
                email="hidden.specialty@clinic.test",
                password=PASSWORD,
                role=ROLE_DOCTOR,
                specialty_id=hidden.id,
            )


def test_create_account_rejects_bad_input(app):
    with app.app_context():
        data = create_clinic()
        service = make_service()

        with pytest.raises(Conflict, match="already registered"):
            service.create_account(
                admin_id=data["admin"].id,
                name="Copy",
                email=data["patient"].email,
                password=PASSWORD,
                role=ROLE_PATIENT,
            )

        with pytest.raises(ValidationError, match="at least 8"):
            service.create_account(
                admin_id=data["admin"].id,
                name="Short Password",
                email="short@clinic.test",
                password="short",
                role=ROLE_PATIENT,
            )

        with pytest.raises(ValidationError, match="valid role"):
            service.create_account(
                admin_id=data["admin"].id,
                name="Wizard",
                email="wizard@clinic.test",
                password=PASSWORD,
                role="wizard",
            )

        with pytest.raises(ValidationError, match="Name is required"):
            service.create_account(
                admin_id=data["admin"].id,
                name="   ",
                email="no.name@clinic.test",
                password=PASSWORD,
                role=ROLE_PATIENT,
            )

        with pytest.raises(ValidationError, match="Consultation length"):
            service.create_account(
                admin_id=data["admin"].id,
                name="Dr. Zero",
                email="zero@clinic.test",
                password=PASSWORD,
                role=ROLE_DOCTOR,
                specialty_id=data["specialty"].id,
                consultation_minutes=0,
            )


def test_account_changes_require_an_active_admin(app):
    with app.app_context():
        data = create_clinic()
        service = make_service()

        with pytest.raises(AccessDenied):
            service.create_account(
                admin_id=data["patient"].id,
                name="Not Allowed",
                email="not.allowed@clinic.test",
                password=PASSWORD,
                role=ROLE_PATIENT,
            )

        with pytest.raises(NotFound):
            service.create_account(
                admin_id=99999,
                name="Not Allowed",
                email="not.allowed2@clinic.test",
                password=PASSWORD,
                role=ROLE_PATIENT,
            )

        with pytest.raises(AccessDenied):
            service.delete_account(
                user_id=data["patient"].id,
                admin_id=data["patient"].id,
            )


def test_update_account_changes_details_and_status(app):
    with app.app_context():
        data = create_clinic()
        service = make_service()
        patient_id = data["patient"].id

        service.update_account(
            user_id=patient_id,
            admin_id=data["admin"].id,
            name="Renamed Patient",
            email="renamed@clinic.test",
            phone="0111 111 1111",
            account_status="suspended",
        )

        refreshed = db.session.get(User, patient_id)
        assert refreshed.name == "Renamed Patient"
        assert refreshed.email == "renamed@clinic.test"
        assert refreshed.phone == "0111 111 1111"
        assert refreshed.account_status == "suspended"
        assert "account_updated" in audit_actions()


def test_update_account_rejects_taken_email_and_bad_status(app):
    with app.app_context():
        data = create_clinic()
        service = make_service()

        with pytest.raises(Conflict, match="already registered"):
            service.update_account(
                user_id=data["patient"].id,
                admin_id=data["admin"].id,
                name=data["patient"].name,
                email=data["doctor"].user.email,
                phone=None,
                account_status="active",
            )

        with pytest.raises(ValidationError, match="active or suspended"):
            service.update_account(
                user_id=data["patient"].id,
                admin_id=data["admin"].id,
                name=data["patient"].name,
                email=data["patient"].email,
                phone=None,
                account_status="deleted",
            )


def test_update_doctor_details(app):
    with app.app_context():
        data = create_clinic()
        service = make_service()
        dermatology = create_specialty("Dermatology")
        db.session.commit()
        doctor_id = data["doctor"].user_id

        service.update_account(
            user_id=doctor_id,
            admin_id=data["admin"].id,
            name="Dr. Renamed",
            email=data["doctor"].user.email,
            phone=None,
            account_status="active",
            specialty_id=dermatology.id,
            clinic_room="D9",
            consultation_minutes=60,
        )

        doctor = db.session.get(Doctor, doctor_id)
        assert doctor.specialty_id == dermatology.id
        assert doctor.clinic_room == "D9"
        assert doctor.consultation_minutes == 60
        assert db.session.get(User, doctor_id).name == "Dr. Renamed"


def test_last_active_admin_cannot_be_suspended(app):
    with app.app_context():
        data = create_clinic()
        service = make_service()

        with pytest.raises(ValidationError, match="last active admin"):
            service.update_account(
                user_id=data["admin"].id,
                admin_id=data["admin"].id,
                name=data["admin"].name,
                email=data["admin"].email,
                phone=None,
                account_status="suspended",
            )


def test_admin_can_suspend_a_second_admin(app):
    with app.app_context():
        data = create_clinic()
        service = make_service()
        second = service.create_account(
            admin_id=data["admin"].id,
            name="Second Admin",
            email="second.admin@clinic.test",
            password=PASSWORD,
            role=ROLE_ADMIN,
        )

        service.update_account(
            user_id=second.id,
            admin_id=data["admin"].id,
            name=second.name,
            email=second.email,
            phone=None,
            account_status="suspended",
        )

        assert db.session.get(User, second.id).account_status == "suspended"


def test_delete_removes_a_fresh_account(app):
    with app.app_context():
        data = create_clinic()
        service = make_service()
        account = service.create_account(
            admin_id=data["admin"].id,
            name="Temporary",
            email="temporary@clinic.test",
            password=PASSWORD,
            role=ROLE_PHARMACIST,
        )
        account_id = account.id

        service.delete_account(user_id=account_id, admin_id=data["admin"].id)

        assert db.session.get(User, account_id) is None
        assert "account_deleted" in audit_actions()


def test_admin_cannot_delete_their_own_account(app):
    with app.app_context():
        data = create_clinic()
        service = make_service()

        with pytest.raises(ValidationError, match="your own account"):
            service.delete_account(
                user_id=data["admin"].id,
                admin_id=data["admin"].id,
            )


def test_delete_refuses_a_doctor_with_open_appointments(app):
    with app.app_context():
        data = create_clinic()
        service = make_service()
        SchedulingService(clock=fixed_clock).create_request(
            patient_id=data["patient"].id,
            doctor_id=data["doctor"].user_id,
        )

        with pytest.raises(ValidationError, match="open or upcoming"):
            service.delete_account(
                user_id=data["doctor"].user_id,
                admin_id=data["admin"].id,
            )

        assert db.session.get(User, data["doctor"].user_id) is not None


def test_delete_refuses_an_account_with_clinic_history(app):
    with app.app_context():
        data = create_clinic()
        service = make_service()
        SchedulingService(clock=fixed_clock).create_request(
            patient_id=data["patient"].id,
            doctor_id=data["doctor"].user_id,
        )

        with pytest.raises(ValidationError, match="Suspend it instead"):
            service.delete_account(
                user_id=data["patient"].id,
                admin_id=data["admin"].id,
            )

        assert db.session.get(User, data["patient"].id) is not None


def test_doctor_updates_their_own_profile(app):
    with app.app_context():
        data = create_clinic()
        service = make_service()
        dermatology = create_specialty("Dermatology")
        db.session.commit()
        doctor_id = data["doctor"].user_id

        service.update_doctor_profile(
            doctor_id=doctor_id,
            name="Dr. Renamed",
            phone="0100 555 5555",
            bio="Fifteen years of clinical practice.",
            specialty_id=dermatology.id,
        )

        doctor = db.session.get(Doctor, doctor_id)
        assert doctor.bio == "Fifteen years of clinical practice."
        assert doctor.specialty_id == dermatology.id
        assert db.session.get(User, doctor_id).phone == "0100 555 5555"
        assert "doctor_profile_updated" in audit_actions()


def test_doctor_profile_rejects_bad_input(app):
    with app.app_context():
        data = create_clinic()
        service = make_service()

        with pytest.raises(ValidationError, match="active specialty"):
            service.update_doctor_profile(
                doctor_id=data["doctor"].user_id,
                name=data["doctor"].user.name,
                phone=None,
                bio=None,
                specialty_id=None,
            )

        with pytest.raises(ValidationError, match="at most 2000"):
            service.update_doctor_profile(
                doctor_id=data["doctor"].user_id,
                name=data["doctor"].user.name,
                phone=None,
                bio="x" * 2001,
                specialty_id=data["specialty"].id,
            )

        with pytest.raises(NotFound):
            service.update_doctor_profile(
                doctor_id=data["patient"].id,
                name="Not A Doctor",
                phone=None,
                bio=None,
                specialty_id=data["specialty"].id,
            )


def test_list_accounts_filters_by_role(app):
    with app.app_context():
        data = create_clinic()
        service = make_service()

        doctors = service.list_accounts(ROLE_DOCTOR)
        assert [account.id for account in doctors] == [data["doctor"].user_id]

        everyone = service.list_accounts()
        assert {account.role for account in everyone} == {ROLE_ADMIN, ROLE_DOCTOR, ROLE_PATIENT}

        with pytest.raises(ValidationError, match="Unknown role"):
            service.list_accounts("wizard")
