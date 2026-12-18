from datetime import datetime, time

import pytest
from sqlalchemy.exc import IntegrityError

from src.exceptions import (
    AccessDenied,
    Conflict,
    IllegalTransition,
    NotFound,
    SlotConflict,
    ValidationError,
)
from src.extensions import db
from src.models.entities.appointment import (
    Appointment,
    AppointmentStatus,
    Notification,
)
from src.models.entities.user import AuditLog, ROLE_PATIENT
from src.models.services.scheduling_service import SchedulingService
from tests.fixtures.scheduling import (
    MONDAY,
    create_clinic,
    create_request,
    create_user,
    fixed_clock,
)


def make_service():
    return SchedulingService(clock=fixed_clock)


def slot(hour, minute=0, day=MONDAY):
    return datetime.combine(day, time(hour, minute))


def confirmed_appointment(service, data, when=None):
    appt = service.create_request(
        patient_id=data["patient"].id, doctor_id=data["doctor"].user_id
    )
    return service.schedule(
        request_id=appt.id,
        scheduled_at=when or slot(10),
        admin_id=data["admin"].id,
    )


def clear_notifications():
    db.session.execute(db.delete(Notification))
    db.session.commit()


def audit_count(action):
    return db.session.execute(
        db.select(db.func.count(AuditLog.id)).where(AuditLog.action == action)
    ).scalar_one()


def test_cancel_confirmed_appointment_notifies_both_and_audits(app):
    with app.app_context():
        data = create_clinic()
        service = make_service()
        appt = confirmed_appointment(service, data)
        clear_notifications()

        cancelled = service.cancel_appointment(
            appointment_id=appt.id, admin_id=data["admin"].id
        )

        assert cancelled.status == AppointmentStatus.CANCELLED
        assert cancelled.scheduled_at == slot(10)

        notes = db.session.execute(db.select(Notification)).scalars().all()
        assert {note.user_id for note in notes} == {
            data["patient"].id,
            data["doctor"].user_id,
        }
        assert all("cancelled" in note.title.lower() for note in notes)
        assert audit_count("appointment_cancelled") == 1


def test_cancel_rejects_completed_and_requested_appointments(app):
    with app.app_context():
        data = create_clinic()
        service = make_service()
        confirmed = confirmed_appointment(service, data)
        confirmed.mark_completed()
        db.session.commit()

        with pytest.raises(IllegalTransition, match="confirmed appointment"):
            service.cancel_appointment(
                appointment_id=confirmed.id, admin_id=data["admin"].id
            )

        requested = service.create_request(
            patient_id=data["patient"].id, doctor_id=data["doctor"].user_id
        )
        with pytest.raises(IllegalTransition, match="confirmed appointment"):
            service.cancel_appointment(
                appointment_id=requested.id, admin_id=data["admin"].id
            )

        with pytest.raises(NotFound):
            service.cancel_appointment(appointment_id=99999, admin_id=data["admin"].id)

        db.session.expire_all()
        assert db.session.get(Appointment, confirmed.id).status == "Completed"
        assert db.session.get(Appointment, requested.id).status == "Requested"


def test_cancel_requires_an_active_admin(app):
    with app.app_context():
        data = create_clinic()
        service = make_service()
        appt = confirmed_appointment(service, data)

        with pytest.raises(AccessDenied):
            service.cancel_appointment(
                appointment_id=appt.id, admin_id=data["patient"].id
            )
        with pytest.raises(NotFound):
            service.cancel_appointment(appointment_id=appt.id, admin_id=99999)

        db.session.expire_all()
        assert db.session.get(Appointment, appt.id).status == "Confirmed"


def test_cancel_frees_the_slot_for_another_patient(app):
    with app.app_context():
        data = create_clinic()
        service = make_service()
        appt = confirmed_appointment(service, data)
        service.cancel_appointment(appointment_id=appt.id, admin_id=data["admin"].id)

        other_patient = create_user(ROLE_PATIENT)
        db.session.commit()
        second = service.create_request(
            patient_id=other_patient.id, doctor_id=data["doctor"].user_id
        )
        booked = service.schedule(
            request_id=second.id, scheduled_at=slot(10), admin_id=data["admin"].id
        )

        assert booked.status == AppointmentStatus.CONFIRMED
        assert booked.scheduled_at == slot(10)


def test_reschedule_moves_confirmed_appointment_and_notifies_both(app):
    with app.app_context():
        data = create_clinic()
        service = make_service()
        appt = confirmed_appointment(service, data)
        clear_notifications()

        moved = service.reschedule_appointment(
            appointment_id=appt.id,
            scheduled_at=slot(11),
            admin_id=data["admin"].id,
        )

        assert moved.scheduled_at == slot(11)
        assert moved.end_at == slot(11, 30)
        assert moved.duration_minutes == 30
        assert moved.status == AppointmentStatus.CONFIRMED
        assert moved.admin_id == data["admin"].id

        notes = db.session.execute(db.select(Notification)).scalars().all()
        assert {note.user_id for note in notes} == {
            data["patient"].id,
            data["doctor"].user_id,
        }
        assert all("rescheduled" in note.title.lower() for note in notes)
        assert any("10:00" in note.body and "11:00" in note.body for note in notes)
        assert audit_count("appointment_rescheduled") == 1


def test_reschedule_frees_the_old_slot_and_blocks_the_new_one(app):
    with app.app_context():
        data = create_clinic()
        service = make_service()
        appt = confirmed_appointment(service, data)

        service.reschedule_appointment(
            appointment_id=appt.id,
            scheduled_at=slot(11),
            admin_id=data["admin"].id,
        )

        slots = service.available_slots(data["doctor"].user_id, MONDAY)
        assert slot(10) in slots
        assert slot(11) not in slots


def test_reschedule_can_happen_twice(app):
    with app.app_context():
        data = create_clinic()
        service = make_service()
        appt = confirmed_appointment(service, data)

        service.reschedule_appointment(
            appointment_id=appt.id, scheduled_at=slot(11), admin_id=data["admin"].id
        )
        again = service.reschedule_appointment(
            appointment_id=appt.id, scheduled_at=slot(9, 30), admin_id=data["admin"].id
        )

        assert again.scheduled_at == slot(9, 30)
        assert again.status == AppointmentStatus.CONFIRMED


def test_reschedule_rejects_a_conflicting_time_and_keeps_the_old_one(app):
    with app.app_context():
        data = create_clinic()
        service = make_service()
        first = confirmed_appointment(service, data)
        other_patient = create_user(ROLE_PATIENT)
        db.session.commit()
        second = service.create_request(
            patient_id=other_patient.id, doctor_id=data["doctor"].user_id
        )
        service.schedule(
            request_id=second.id, scheduled_at=slot(11), admin_id=data["admin"].id
        )
        clear_notifications()

        with pytest.raises(SlotConflict, match="Time already booked"):
            service.reschedule_appointment(
                appointment_id=first.id,
                scheduled_at=slot(11, 15),
                admin_id=data["admin"].id,
            )

        db.session.expire_all()
        refreshed = db.session.get(Appointment, first.id)
        assert refreshed.scheduled_at == slot(10)
        assert refreshed.status == "Confirmed"
        assert (
            db.session.execute(db.select(db.func.count(Notification.id))).scalar_one()
            == 0
        )


@pytest.mark.parametrize(
    ("when", "message"),
    [
        (datetime(2026, 12, 7, 8, 0), "working hours"),
        (datetime(2026, 12, 7, 11, 45), "working hours"),
        (datetime(2026, 12, 6, 10, 0), "working hours"),
        (datetime(2026, 12, 4, 7, 0), "past"),
        (datetime(2026, 12, 7, 10, 0), "same as the current time"),
    ],
)
def test_reschedule_rejects_invalid_new_times(app, when, message):
    with app.app_context():
        data = create_clinic()
        service = make_service()
        appt = confirmed_appointment(service, data)

        with pytest.raises(ValidationError, match=message):
            service.reschedule_appointment(
                appointment_id=appt.id,
                scheduled_at=when,
                admin_id=data["admin"].id,
            )

        db.session.expire_all()
        assert db.session.get(Appointment, appt.id).scheduled_at == slot(10)


def test_reschedule_rejects_a_missing_datetime(app):
    with app.app_context():
        data = create_clinic()
        service = make_service()
        appt = confirmed_appointment(service, data)

        with pytest.raises(ValidationError, match="valid date and time"):
            service.reschedule_appointment(
                appointment_id=appt.id,
                scheduled_at="2026-12-07 11:00",
                admin_id=data["admin"].id,
            )


def test_reschedule_rejects_completed_and_requested_appointments(app):
    with app.app_context():
        data = create_clinic()
        service = make_service()
        confirmed = confirmed_appointment(service, data)
        confirmed.mark_completed()
        db.session.commit()

        with pytest.raises(IllegalTransition, match="confirmed appointment"):
            service.reschedule_appointment(
                appointment_id=confirmed.id,
                scheduled_at=slot(11),
                admin_id=data["admin"].id,
            )

        requested = service.create_request(
            patient_id=data["patient"].id, doctor_id=data["doctor"].user_id
        )
        with pytest.raises(IllegalTransition, match="confirmed appointment"):
            service.reschedule_appointment(
                appointment_id=requested.id,
                scheduled_at=slot(11),
                admin_id=data["admin"].id,
            )

        with pytest.raises(NotFound):
            service.reschedule_appointment(
                appointment_id=99999,
                scheduled_at=slot(11),
                admin_id=data["admin"].id,
            )


def test_reschedule_requires_an_active_admin(app):
    with app.app_context():
        data = create_clinic()
        service = make_service()
        appt = confirmed_appointment(service, data)

        with pytest.raises(AccessDenied):
            service.reschedule_appointment(
                appointment_id=appt.id,
                scheduled_at=slot(11),
                admin_id=data["patient"].id,
            )

        db.session.expire_all()
        assert db.session.get(Appointment, appt.id).scheduled_at == slot(10)


def test_cancel_and_reschedule_show_up_in_the_patient_and_doctor_lists(app):
    with app.app_context():
        data = create_clinic()
        service = make_service()
        moved = confirmed_appointment(service, data)
        cancelled = confirmed_appointment(service, data, when=slot(9))

        service.reschedule_appointment(
            appointment_id=moved.id,
            scheduled_at=slot(11),
            admin_id=data["admin"].id,
        )
        service.cancel_appointment(
            appointment_id=cancelled.id, admin_id=data["admin"].id
        )

        patient_view = service.get_patient_appointments(data["patient"].id)
        doctor_view = service.get_doctor_appointments(data["doctor"].user_id)

        assert [appt.id for appt in patient_view["upcoming"]] == [moved.id]
        assert patient_view["upcoming"][0].scheduled_at == slot(11)
        assert [appt.id for appt in patient_view["past"]] == [cancelled.id]
        assert [appt.id for appt in doctor_view["upcoming"]] == [moved.id]
        assert [appt.id for appt in doctor_view["past"]] == [cancelled.id]


def test_scheduled_appointments_list_returns_only_confirmed_rows(app):
    with app.app_context():
        data = create_clinic()
        service = make_service()
        confirmed = confirmed_appointment(service, data)
        create_request(data["patient"], data["doctor"], reason="Still waiting")
        db.session.commit()

        scheduled = service.get_scheduled_appointments()

        assert [appt.id for appt in scheduled] == [confirmed.id]


def test_fr8_database_errors_translate_to_conflict_and_rollback(app, monkeypatch):
    with app.app_context():
        data = create_clinic()
        service = make_service()
        appt = confirmed_appointment(service, data)

        def boom(*_args, **_kwargs):
            raise IntegrityError("UPDATE", {}, Exception("deadlock"))

        monkeypatch.setattr(service.repo, "add_notification", boom)
        with pytest.raises(Conflict):
            service.cancel_appointment(
                appointment_id=appt.id, admin_id=data["admin"].id
            )
        with pytest.raises(Conflict):
            service.reschedule_appointment(
                appointment_id=appt.id,
                scheduled_at=slot(11),
                admin_id=data["admin"].id,
            )

        db.session.expire_all()
        refreshed = db.session.get(Appointment, appt.id)
        assert refreshed.status == "Confirmed"
        assert refreshed.scheduled_at == slot(10)
