import threading
from datetime import date, datetime, time, timedelta, timezone

import pytest
from sqlalchemy.exc import IntegrityError, OperationalError
from werkzeug.exceptions import Forbidden

from src import create_app
from src.config import TestConfig
from src.controllers.appointment_controller import _follow_up_rows
from src.exceptions import (
    AccessDenied,
    Conflict,
    DuplicateRequest,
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
    WorkingHours,
)
from src.models.entities.user import AuditLog, ROLE_DOCTOR, ROLE_PATIENT, User
from src.models.repositories.appointment_repository import AppointmentRepository
from src.models.services.access_guard import AccessGuard
from src.models.services.scheduling_service import SchedulingService
from tests.fixtures.scheduling import (
    MONDAY,
    NOW,
    SUNDAY,
    create_clinic,
    create_doctor,
    create_request,
    create_specialty,
    create_user,
    fixed_clock,
)


def make_service():
    return SchedulingService(clock=fixed_clock)


def slot(hour, minute=0, day=MONDAY):
    return datetime.combine(day, time(hour, minute))


def test_appointment_state_machine_valid_and_illegal_transitions(app):
    with app.app_context():
        data = create_clinic()
        appt = create_request(data["patient"], data["doctor"])

        with pytest.raises(IllegalTransition):
            appt.mark_completed()

        assert appt.can_transition_to(AppointmentStatus.CONFIRMED)
        appt.confirm(
            scheduled_at=slot(9), admin_id=data["admin"].id, duration_minutes=30
        )
        assert appt.status == "Confirmed"
        assert appt.end_at == slot(9, 30)

        appt.transition_to(AppointmentStatus.RESCHEDULED)
        appt.transition_to("Confirmed")
        appt.mark_completed()
        assert appt.status == "Completed"
        for terminal_target in ("Confirmed", "Cancelled"):
            assert not appt.can_transition_to(terminal_target)
            with pytest.raises(IllegalTransition):
                appt.transition_to(terminal_target)

        other = create_request(data["patient"], data["doctor"])
        other.cancel()
        assert other.status == "Cancelled"
        with pytest.raises(IllegalTransition):
            other.cancel()


def test_appointment_overlaps_uses_half_open_intervals(app):
    with app.app_context():
        data = create_clinic()
        first = create_request(data["patient"], data["doctor"])
        first.confirm(
            scheduled_at=slot(10), admin_id=data["admin"].id, duration_minutes=30
        )
        second = create_request(data["patient"], data["doctor"])
        second.confirm(
            scheduled_at=slot(10, 30), admin_id=data["admin"].id, duration_minutes=30
        )

        assert not first.overlaps(second)
        assert not first.overlaps_interval(slot(9, 30), slot(10))
        assert first.overlaps_interval(slot(9, 45), slot(10, 15))
        assert first.overlaps_interval(slot(10, 10), slot(10, 20))
        assert first.overlaps_interval(slot(9, 0), slot(11, 0))
        assert not first.overlaps(None)

        unscheduled = create_request(data["patient"], data["doctor"])
        assert not unscheduled.blocks_slot()
        assert not first.overlaps(unscheduled)

        cancelled = create_request(data["patient"], data["doctor"])
        cancelled.confirm(
            scheduled_at=slot(10, 15), admin_id=data["admin"].id, duration_minutes=30
        )
        cancelled.cancel()
        assert not first.overlaps(cancelled)

        first.cancel()
        assert not first.blocks_slot()
        assert not first.overlaps_interval(slot(10), slot(10, 30))


def test_working_hours_contains_slot_boundaries():
    shift = WorkingHours(weekday=0, start_time=time(9), end_time=time(12))
    assert shift.contains_slot(slot(9), slot(9, 30))
    assert shift.contains_slot(slot(11, 30), slot(12))
    assert not shift.contains_slot(slot(8, 30), slot(9))
    assert not shift.contains_slot(slot(11, 45), slot(12, 15))
    assert not shift.contains_slot(slot(9, day=SUNDAY), slot(9, 30, day=SUNDAY))
    assert not shift.contains_slot(slot(10), slot(10))
    assert not shift.contains_slot(
        datetime(2026, 12, 7, 23, 30), datetime(2026, 12, 8, 0, 0)
    )


def test_get_specialties_returns_only_active_ordered(app):
    with app.app_context():
        create_specialty("Pediatrics")
        create_specialty("Cardiology")
        create_specialty("Retired", active=False)
        names = [s.name for s in make_service().get_specialties()]
        assert names == ["Cardiology", "Pediatrics"]


def test_get_doctors_filters_and_excludes_inactive_accounts_and_specialties(app):
    with app.app_context():
        cardio = create_specialty("Cardiology")
        derm = create_specialty("Dermatology")
        retired = create_specialty("Old", active=False)
        visible = create_doctor(specialty=cardio)
        derm_doc = create_doctor(specialty=derm)
        create_doctor(specialty=cardio, active=False)
        create_doctor(specialty=retired)

        service = make_service()
        assert {d.user_id for d in service.get_doctors()} == {
            visible.user_id,
            derm_doc.user_id,
        }
        assert [d.user_id for d in service.get_doctors(cardio.id)] == [visible.user_id]
        assert service.get_doctors(derm.id)[0].specialty_id == derm.id


def test_get_doctors_empty_specialty_and_missing_specialty(app):
    with app.app_context():
        empty = create_specialty("Empty Specialty")
        inactive = create_specialty("Inactive", active=False)
        service = make_service()

        assert service.get_doctors(empty.id) == []
        directory = service.get_directory(empty.id)
        assert directory["doctors"] == []
        assert directory["selected_specialty"].id == empty.id

        for bad_id in (99999, inactive.id):
            with pytest.raises(NotFound):
                service.get_doctors(bad_id)
            with pytest.raises(NotFound):
                service.get_directory(bad_id)


def test_get_directory_computes_next_available_day(app):
    with app.app_context():
        data = create_clinic()
        no_hours_doc = create_doctor(working_days=())
        service = make_service()

        directory = service.get_directory()

        assert directory["next_available"][data["doctor"].user_id] == NOW.date()
        assert directory["next_available"][no_hours_doc.user_id] is None

        patient = data["patient"]
        for hour in (9, 10, 11):
            for minute in (0, 30):
                appt = create_request(patient, data["doctor"])
                appt.confirm(
                    scheduled_at=datetime(2026, 12, 4, hour, minute),
                    admin_id=data["admin"].id,
                    duration_minutes=30,
                )
        db.session.commit()
        directory = service.get_directory()
        assert directory["next_available"][data["doctor"].user_id] == MONDAY


def test_create_request_saves_requested_and_notifies_admin_and_doctor(app):
    with app.app_context():
        data = create_clinic()
        appt = make_service().create_request(
            patient_id=data["patient"].id,
            doctor_id=data["doctor"].user_id,
            reason="  Chest tightness  ",
        )

        assert appt.id is not None
        assert appt.status == "Requested"
        assert appt.scheduled_at is None
        assert appt.reason == "Chest tightness"

        notifications = db.session.execute(db.select(Notification)).scalars().all()

        assert len(notifications) == 2
        recipients = {n.user_id for n in notifications}
        assert recipients == {data["admin"].id, data["doctor"].user_id}

        # Exercise the legacy appointment API through the real persistence adapter.
        repo = AppointmentRepository()
        doctor_notes = repo.list_notifications(data["doctor"].user_id)
        assert len(doctor_notes) == 1
        assert repo.count_unread(data["doctor"].user_id) == 1
        assert repo.get_notification(doctor_notes[0].id, data["doctor"].user_id) is doctor_notes[0]
        assert repo.get_notification(doctor_notes[0].id, data["admin"].id) is None

        audits = (
            db.session.execute(
                db.select(AuditLog).where(AuditLog.action == "appointment_requested")
            )
            .scalars()
            .all()
        )
        assert len(audits) == 1 and audits[0].entity_id == appt.id


def test_create_request_notifies_every_active_admin(app):
    with app.app_context():
        data = create_clinic()
        create_user("admin")
        create_user("admin", active=False)
        db.session.commit()

        make_service().create_request(
            patient_id=data["patient"].id, doctor_id=data["doctor"].user_id
        )
        assert (
            db.session.execute(db.select(db.func.count(Notification.id))).scalar_one()
            == 3
        )


def test_create_request_reason_validation(app):
    with app.app_context():
        data = create_clinic()
        service = make_service()
        appt = service.create_request(
            patient_id=data["patient"].id,
            doctor_id=data["doctor"].user_id,
            reason="   ",
        )
        assert appt.reason is None

        with pytest.raises(ValidationError):
            service.create_request(
                patient_id=data["patient"].id,
                doctor_id=data["doctor"].user_id,
                reason="x" * 501,
            )


def test_create_request_rejects_duplicate_open_request_with_existing_id(app):
    with app.app_context():
        data = create_clinic()
        service = make_service()
        first = service.create_request(
            patient_id=data["patient"].id, doctor_id=data["doctor"].user_id
        )

        with pytest.raises(DuplicateRequest) as exc_info:
            service.create_request(
                patient_id=data["patient"].id, doctor_id=data["doctor"].user_id
            )
        assert exc_info.value.existing_id == first.id
        assert f"#{first.id}" in str(exc_info.value)

        assert db.session.execute(db.select(Appointment)).scalars().all().__len__() == 1
        assert (
            db.session.execute(db.select(Notification)).scalars().all().__len__() == 2
        )


def test_create_request_allowed_for_other_pairs_or_after_not_requested(app):
    with app.app_context():
        data = create_clinic()
        other_doc = create_doctor(specialty=data["specialty"])
        other_patient = create_user(ROLE_PATIENT)
        service = make_service()

        first = service.create_request(
            patient_id=data["patient"].id, doctor_id=data["doctor"].user_id
        )
        service.create_request(
            patient_id=data["patient"].id, doctor_id=other_doc.user_id
        )
        service.create_request(
            patient_id=other_patient.id, doctor_id=data["doctor"].user_id
        )

        service.schedule(
            request_id=first.id, scheduled_at=slot(9), admin_id=data["admin"].id
        )
        again = service.create_request(
            patient_id=data["patient"].id, doctor_id=data["doctor"].user_id
        )
        again.cancel()
        db.session.commit()
        service.create_request(
            patient_id=data["patient"].id, doctor_id=data["doctor"].user_id
        )


def test_create_request_rejects_invalid_actors_and_doctors(app):
    with app.app_context():
        data = create_clinic()
        inactive_patient = create_user(ROLE_PATIENT, active=False)
        inactive_doc = create_doctor(active=False)
        db.session.commit()
        service = make_service()
        doc_id = data["doctor"].user_id
        pat_id = data["patient"].id

        with pytest.raises(NotFound):
            service.create_request(patient_id=99999, doctor_id=doc_id)
        with pytest.raises(AccessDenied):
            service.create_request(patient_id=data["admin"].id, doctor_id=doc_id)
        with pytest.raises(ValidationError):
            service.create_request(patient_id=inactive_patient.id, doctor_id=doc_id)
        with pytest.raises(NotFound):
            service.create_request(patient_id=pat_id, doctor_id=99999)
        with pytest.raises(NotFound):
            service.create_request(patient_id=pat_id, doctor_id=inactive_doc.user_id)


def test_schedule_confirms_without_doctor_approval_and_notifies_both(app):
    with app.app_context():
        data = create_clinic()
        service = make_service()
        appt = service.create_request(
            patient_id=data["patient"].id, doctor_id=data["doctor"].user_id
        )
        db.session.execute(db.delete(Notification))
        db.session.commit()

        confirmed = service.schedule(
            request_id=appt.id, scheduled_at=slot(10), admin_id=data["admin"].id
        )
        assert confirmed.status == "Confirmed"
        assert confirmed.scheduled_at == slot(10)
        assert confirmed.admin_id == data["admin"].id
        assert confirmed.duration_minutes == 30
        assert confirmed.end_at == slot(10, 30)

        notes = db.session.execute(db.select(Notification)).scalars().all()
        assert len(notes) == 2
        assert {n.user_id for n in notes} == {
            data["patient"].id,
            data["doctor"].user_id,
        }
        assert (
            db.session.execute(
                db.select(db.func.count(AuditLog.id)).where(
                    AuditLog.action == "appointment_scheduled"
                )
            ).scalar_one()
            == 1
        )


@pytest.mark.parametrize(
    ("hour", "minute"),
    [(10, 0), (10, 15), (9, 45)],
)
def test_schedule_rejects_overlapping_slots_and_rolls_back(app, hour, minute):
    with app.app_context():
        data = create_clinic()
        service = make_service()
        first = service.create_request(
            patient_id=data["patient"].id, doctor_id=data["doctor"].user_id
        )
        service.schedule(
            request_id=first.id, scheduled_at=slot(10), admin_id=data["admin"].id
        )
        second_patient = create_user(ROLE_PATIENT)
        second = service.create_request(
            patient_id=second_patient.id, doctor_id=data["doctor"].user_id
        )
        db.session.execute(db.delete(Notification))
        db.session.commit()

        with pytest.raises(SlotConflict):
            service.schedule(
                request_id=second.id,
                scheduled_at=slot(hour, minute),
                admin_id=data["admin"].id,
            )

        db.session.expire_all()
        refreshed = db.session.get(Appointment, second.id)
        assert refreshed.status == "Requested"
        assert refreshed.scheduled_at is None
        assert (
            db.session.execute(db.select(db.func.count(Notification.id))).scalar_one()
            == 0
        )


def test_schedule_allows_adjacent_slots_and_cancelled_slot_reuse(app):
    with app.app_context():
        data = create_clinic()
        service = make_service()
        p2 = create_user(ROLE_PATIENT)
        p3 = create_user(ROLE_PATIENT)
        db.session.commit()

        a1 = service.create_request(
            patient_id=data["patient"].id, doctor_id=data["doctor"].user_id
        )
        a2 = service.create_request(patient_id=p2.id, doctor_id=data["doctor"].user_id)
        service.schedule(
            request_id=a1.id, scheduled_at=slot(10), admin_id=data["admin"].id
        )
        service.schedule(
            request_id=a2.id, scheduled_at=slot(10, 30), admin_id=data["admin"].id
        )

        a1.cancel()
        db.session.commit()
        a3 = service.create_request(patient_id=p3.id, doctor_id=data["doctor"].user_id)
        service.schedule(
            request_id=a3.id, scheduled_at=slot(10), admin_id=data["admin"].id
        )
        assert a3.status == "Confirmed"


@pytest.mark.parametrize(
    "when",
    [
        datetime(2026, 12, 7, 8, 30),
        datetime(2026, 12, 7, 11, 45),
        datetime(2026, 12, 6, 10, 0),
    ],
)
def test_schedule_rejects_outside_working_hours(app, when):
    with app.app_context():
        data = create_clinic()
        service = make_service()
        appt = service.create_request(
            patient_id=data["patient"].id, doctor_id=data["doctor"].user_id
        )
        with pytest.raises(ValidationError, match="working hours"):
            service.schedule(
                request_id=appt.id, scheduled_at=when, admin_id=data["admin"].id
            )
        assert db.session.get(Appointment, appt.id).status == "Requested"


def test_schedule_rejects_past_or_invalid_datetime_and_bad_duration(app):
    with app.app_context():
        data = create_clinic()
        service = make_service()
        appt = service.create_request(
            patient_id=data["patient"].id, doctor_id=data["doctor"].user_id
        )
        with pytest.raises(ValidationError, match="past"):
            service.schedule(
                request_id=appt.id,
                scheduled_at=NOW - timedelta(minutes=1),
                admin_id=data["admin"].id,
            )
        with pytest.raises(ValidationError):
            service.schedule(
                request_id=appt.id, scheduled_at="2026-12-07", admin_id=data["admin"].id
            )

        from src.models.entities.user import Doctor

        doctor_row = db.session.get(Doctor, data["doctor"].user_id)
        doctor_row.consultation_minutes = -5
        # Keep the invalid value transient: the new DB check constraint
        # intentionally prevents persisting it.
        with db.session.no_autoflush:
            with pytest.raises(ValidationError, match="duration"):
                service.schedule(
                    request_id=appt.id, scheduled_at=slot(9), admin_id=data["admin"].id
                )
        db.session.rollback()


def test_schedule_normalizes_aware_datetime_and_seconds(app):
    with app.app_context():
        data = create_clinic()
        service = make_service()

        appt = service.create_request(
            patient_id=data["patient"].id,
            doctor_id=data["doctor"].user_id,
        )

        # 10:00 بتوقيت الجهاز المحلي، ثم نمثل نفس اللحظة
        # كتاريخ aware بتوقيت +02:00.
        aware = (
            slot(10, 0)
            .astimezone()
            .astimezone(timezone(timedelta(hours=2)))
            .replace(second=45, microsecond=123)
        )

        service.schedule(
            request_id=appt.id,
            scheduled_at=aware,
            admin_id=data["admin"].id,
        )

        # الخدمة تحوّل لتوقيت الجهاز المحلي وتحذف الثواني.
        assert appt.scheduled_at == slot(10, 0)


def test_schedule_rejects_non_requested_missing_records_and_non_admin(app):
    with app.app_context():
        data = create_clinic()
        inactive_admin = create_user("admin", active=False)
        db.session.commit()
        service = make_service()
        appt = service.create_request(
            patient_id=data["patient"].id, doctor_id=data["doctor"].user_id
        )

        with pytest.raises(NotFound):
            service.schedule(
                request_id=99999, scheduled_at=slot(9), admin_id=data["admin"].id
            )
        with pytest.raises(AccessDenied):
            service.schedule(
                request_id=appt.id, scheduled_at=slot(9), admin_id=data["patient"].id
            )
        with pytest.raises(AccessDenied):
            service.schedule(
                request_id=appt.id, scheduled_at=slot(9), admin_id=inactive_admin.id
            )
        with pytest.raises(NotFound):
            service.schedule(request_id=appt.id, scheduled_at=slot(9), admin_id=99999)

        service.schedule(
            request_id=appt.id, scheduled_at=slot(9), admin_id=data["admin"].id
        )
        with pytest.raises(IllegalTransition):
            service.schedule(
                request_id=appt.id, scheduled_at=slot(10), admin_id=data["admin"].id
            )


def test_available_slots_and_day_view_skip_booked_and_past(app):
    with app.app_context():
        data = create_clinic()
        service = make_service()
        appt = service.create_request(
            patient_id=data["patient"].id, doctor_id=data["doctor"].user_id
        )
        service.schedule(
            request_id=appt.id, scheduled_at=slot(10), admin_id=data["admin"].id
        )

        expected = [slot(9), slot(9, 30), slot(10, 30), slot(11), slot(11, 30)]
        assert service.available_slots(data["doctor"].user_id, MONDAY) == expected
        assert service.available_slots(data["doctor"].user_id, slot(0)) == expected

        view = service.get_doctor_day_view(data["doctor"].user_id, MONDAY)
        assert view["available_slots"] == expected
        assert [a.id for a in view["appointments"]] == [appt.id]
        assert view["working_hours"].start_time == time(9)

        midday_service = SchedulingService(clock=lambda: slot(10, 5))
        assert midday_service.available_slots(data["doctor"].user_id, MONDAY) == [
            slot(10, 30),
            slot(11),
            slot(11, 30),
        ]

        with pytest.raises(ValidationError):
            service.available_slots(data["doctor"].user_id, "not-a-date")
        with pytest.raises(NotFound):
            service.available_slots(99999, MONDAY)
        with pytest.raises(ValidationError):
            service.get_doctor_day_view(data["doctor"].user_id, "bad")


def _file_app(db_path):
    class FileTestConfig(TestConfig):
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{db_path}"
        SQLALCHEMY_ENGINE_OPTIONS = {"connect_args": {"timeout": 15}}

    file_app = create_app(FileTestConfig)
    with file_app.app_context():
        db.create_all()
    return file_app


def test_concurrent_schedule_same_slot_only_one_wins(tmp_path):
    file_app = _file_app(tmp_path / "race_schedule.db")
    with file_app.app_context():
        data = create_clinic()
        p2 = create_user(ROLE_PATIENT)
        db.session.commit()
        r1 = create_request(data["patient"], data["doctor"])
        r2 = create_request(p2, data["doctor"])
        db.session.commit()
        ids = (r1.id, r2.id)
        admin_id = data["admin"].id

    barrier = threading.Barrier(2)
    outcomes = []
    outcomes_lock = threading.Lock()

    def worker(request_id):
     with file_app.app_context():
        try:
            barrier.wait(timeout=10)
            SchedulingService(clock=fixed_clock).schedule(
                request_id=request_id,
                scheduled_at=slot(10),
                admin_id=admin_id,
            )
            result = "confirmed"
        except Conflict:
            result = "conflict"
        finally:
            db.session.remove()

        with outcomes_lock:
            outcomes.append(result)
    threads = [threading.Thread(target=worker, args=(rid,)) for rid in ids]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=15)

    assert sorted(outcomes) == ["confirmed", "conflict"]
    with file_app.app_context():
        statuses = [db.session.get(Appointment, rid).status for rid in ids]
        assert sorted(statuses) == ["Confirmed", "Requested"]
        db.session.remove()
        db.drop_all()


def test_concurrent_duplicate_request_only_one_created(tmp_path):
    file_app = _file_app(tmp_path / "race_request.db")
    with file_app.app_context():
        data = create_clinic()
        patient_id = data["patient"].id
        doctor_id = data["doctor"].user_id

    barrier = threading.Barrier(2)
    outcomes = []
    outcomes_lock = threading.Lock()

    def worker():
        with file_app.app_context():
            try:
                barrier.wait(timeout=10)
                SchedulingService().create_request(
                    patient_id=patient_id, doctor_id=doctor_id
                )
                result = "created"
            except DuplicateRequest:
                result = "duplicate"
            finally:
                db.session.remove()
            with outcomes_lock:
                outcomes.append(result)

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=15)

    assert sorted(outcomes) == ["created", "duplicate"]
    with file_app.app_context():
        assert (
            db.session.execute(db.select(db.func.count(Appointment.id))).scalar_one()
            == 1
        )
        db.session.remove()
        db.drop_all()


def test_patient_and_doctor_appointments_partition_sort_and_isolate(app):
    with app.app_context():
        data = create_clinic()
        other_patient = create_user(ROLE_PATIENT, name="Secret Other")
        other_doc = create_doctor(specialty=data["specialty"])
        service = make_service()

        pending_old = create_request(data["patient"], data["doctor"])
        pending_old.requested_at = NOW - timedelta(days=2)
        pending_new = create_request(data["patient"], other_doc)
        pending_new.requested_at = NOW - timedelta(days=1)

        upcoming_late = create_request(data["patient"], data["doctor"])
        upcoming_late.confirm(
            scheduled_at=slot(11, day=MONDAY + timedelta(days=1)),
            admin_id=data["admin"].id,
            duration_minutes=30,
        )
        upcoming_early = create_request(data["patient"], data["doctor"])
        upcoming_early.confirm(
            scheduled_at=slot(9), admin_id=data["admin"].id, duration_minutes=30
        )

        past_appt = create_request(data["patient"], data["doctor"])
        past_appt.confirm(
            scheduled_at=datetime(2026, 12, 2, 9),
            admin_id=data["admin"].id,
            duration_minutes=30,
        )
        past_appt.mark_completed()

        create_request(other_patient, other_doc)
        db.session.commit()

        p_view = service.get_patient_appointments(data["patient"].id)
        assert [a.id for a in p_view["pending"]] == [pending_old.id, pending_new.id]
        assert [a.id for a in p_view["upcoming"]] == [
            upcoming_early.id,
            upcoming_late.id,
        ]
        assert [a.id for a in p_view["past"]] == [past_appt.id]
        assert len(p_view["all"]) == 5

        d_view = service.get_doctor_appointments(data["doctor"].user_id)
        assert {a.id for a in d_view["all"]} == {
            pending_old.id,
            upcoming_early.id,
            upcoming_late.id,
            past_appt.id,
        }

        with pytest.raises(NotFound):
            service.get_patient_appointments(99999)
        with pytest.raises(AccessDenied):
            service.get_patient_appointments(data["doctor"].user_id)
        with pytest.raises(NotFound):
            service.get_doctor_appointments(data["patient"].id)
        with pytest.raises(NotFound):
            service.get_doctor_appointments(99999)


def test_open_follow_ups_empty_when_clinical_model_not_merged(app, monkeypatch):
    with app.app_context():
        monkeypatch.delattr(
            "src.models.entities.clinical.FollowUpRequest", raising=False
        )
        assert make_service().get_open_follow_ups() == []


def test_open_follow_ups_filters_closed_and_maps_display_rows(app):
    from src.models.entities.clinical import FollowUpRequest

    with app.app_context():
        data = create_clinic()
        for state in ("Pending", "Open", "Scheduled", "Cancelled"):
            appt = create_request(data["patient"], data["doctor"])
            db.session.add(FollowUpRequest(appointment_id=appt.id, interval_days=14, status=state))
        db.session.commit()

        open_items = make_service().get_open_follow_ups()
        assert sorted(item.status for item in open_items) == ["Open", "Pending"]
        rows = _follow_up_rows(open_items)
        assert rows[0]["patient_name"] == "Pat One"
        assert rows[0]["doctor_name"] == data["doctor"].user.name
        assert rows[0]["interval_days"] == 14

        class _BareItem:
            appointment_id = appt.id
            interval_days = None
            status = "Pending"

        bare_row = _follow_up_rows([_BareItem()])[0]
        assert bare_row["patient_name"] is None


def test_notifications_owner_scoped_read_and_unread_count(app):
    with app.app_context():
        data = create_clinic()
        other = create_user(ROLE_PATIENT)
        service = make_service()
        service.create_request(
            patient_id=data["patient"].id, doctor_id=data["doctor"].user_id
        )

        doc_id = data["doctor"].user_id
        assert service.unread_count(doc_id) == 1
        note = service.list_notifications(doc_id)[0]
        assert service.unread_count(doc_id) == 1

        with pytest.raises(NotFound):
            service.mark_notification_read(user_id=other.id, notification_id=note.id)

        service.mark_notification_read(user_id=doc_id, notification_id=note.id)
        assert service.unread_count(doc_id) == 0
        assert service.list_notifications(doc_id, unread_only=True) == []

        service.create_request(patient_id=other.id, doctor_id=doc_id, reason="Second")
        assert service.mark_all_notifications_read(user_id=doc_id) == 1
        assert service.unread_count(doc_id) == 0


def test_database_errors_translate_to_conflict_and_rollback(app, monkeypatch):
    with app.app_context():
        data = create_clinic()
        service = make_service()
        appt = service.create_request(
            patient_id=data["patient"].id, doctor_id=data["doctor"].user_id
        )

        def locked(*_args, **_kwargs):
            raise OperationalError("database is locked", {}, Exception())

        monkeypatch.setattr(service.repo, "find_overlapping_candidates", locked)
        with pytest.raises(Conflict, match="busy"):
            service.schedule(
                request_id=appt.id, scheduled_at=slot(9), admin_id=data["admin"].id
            )

        def boom(*_args, **_kwargs):
            raise IntegrityError("INSERT", {}, Exception("dup"))

        monkeypatch.setattr(service.repo, "add_notification", boom)
        other = create_user(ROLE_PATIENT)
        with pytest.raises(Conflict):
            service.create_request(
                patient_id=other.id, doctor_id=data["doctor"].user_id
            )


def test_access_guard_contract_with_appointment_rows(app, client):
    with app.app_context():
        data = create_clinic()
        unrelated = create_doctor(specialty=data["specialty"])
        appt = create_request(data["patient"], data["doctor"])
        db.session.commit()

        doctor_user = db.session.get(User, data["doctor"].user_id)
        assert AccessGuard.doctor_can_access_patient(doctor_user, data["patient"].id)
        assert not AccessGuard.doctor_can_access_patient(
            unrelated.user, data["patient"].id
        )
        assert not AccessGuard.doctor_can_access_patient(
            data["admin"], data["patient"].id
        )

        AccessGuard.require_doctor_patient_access(doctor_user, data["patient"].id)
        with pytest.raises(Forbidden):
            AccessGuard.require_doctor_patient_access(
                unrelated.user, data["patient"].id
            )

        actions = set(
            db.session.execute(
                db.select(AuditLog.action).where(
                    AuditLog.entity_id == data["patient"].id
                )
            ).scalars()
        )
        assert {"patient_history_opened", "patient_history_denied"} <= actions
        assert appt.doctor_id == doctor_user.id
