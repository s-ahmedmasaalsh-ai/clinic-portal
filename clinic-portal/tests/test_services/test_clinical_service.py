from datetime import datetime
from unittest.mock import Mock

import pytest
from sqlalchemy import event
from sqlalchemy.exc import IntegrityError
from werkzeug.exceptions import Forbidden

from src.exceptions import AccessDenied, Conflict, ValidationError
from src.extensions import db
from src.models.entities.appointment import AppointmentStatus
from src.models.entities.clinical import FollowUpRequest, VisitReport
from src.models.services.clinical_service import ClinicalService, PublishedLabResult
from tests.fixtures.clinical import REPORT, clinical_data, issue, make_visit


def test_report_completes_only_owner_visit_and_cannot_be_duplicated(clinical_data):
    d = clinical_data
    svc = ClinicalService()
    for actor in (d.other_doctor, d.patient):
        with pytest.raises(AccessDenied):
            svc.save_report(actor, d.visit.id, **REPORT)
    report = svc.save_report(d.doctor, d.visit.id, **REPORT)
    assert (report.author_id, report.appointment_id, report.follow_up_needed) == (d.doctor.id, d.visit.id, False)
    assert d.visit.status == AppointmentStatus.COMPLETED
    assert db.session.scalar(db.select(FollowUpRequest)) is None
    with pytest.raises(Conflict):
        svc.save_report(d.doctor, d.visit.id, **REPORT)
    db.session.add(VisitReport(appointment_id=d.visit.id, author_id=d.doctor.id, follow_up_needed=False, **REPORT))
    with pytest.raises(IntegrityError):
        db.session.flush()
    db.session.rollback()
    assert len(db.session.scalars(db.select(VisitReport)).all()) == 1


@pytest.mark.parametrize('changes', [dict(severity='urgent'), dict(diagnosis='  '), dict(notes=''),
                                     dict(follow_up_needed=True), dict(follow_up_needed=True, interval_days=0)])
def test_invalid_report_leaves_visit_confirmed(clinical_data, changes):
    d = clinical_data
    with pytest.raises(ValidationError):
        ClinicalService().save_report(d.doctor, d.visit.id, **(REPORT | changes))
    assert d.visit.status == AppointmentStatus.CONFIRMED
    assert db.session.scalar(db.select(VisitReport)) is None
    assert db.session.scalar(db.select(FollowUpRequest)) is None


def test_follow_up_commit_and_rollback(clinical_data):
    d = clinical_data
    svc = ClinicalService()

    def fail_insert(*_):
        raise RuntimeError("simulated follow-up save failure")

    event.listen(FollowUpRequest, 'before_insert', fail_insert)
    try:
        with pytest.raises(RuntimeError, match='simulated'):
            svc.save_report(d.doctor, d.visit.id, follow_up_needed=True, interval_days=14, **REPORT)
    finally:
        event.remove(FollowUpRequest, 'before_insert', fail_insert)
    assert d.visit.status == AppointmentStatus.CONFIRMED
    assert db.session.scalar(db.select(VisitReport)) is None
    assert db.session.scalar(db.select(FollowUpRequest)) is None
    report = svc.save_report(d.doctor, d.visit.id, follow_up_needed=True, interval_days=14, **REPORT)
    fu = db.session.scalars(db.select(FollowUpRequest)).one()
    assert report.follow_up_needed and fu.appointment_id == report.appointment_id
    assert (fu.status, fu.interval_days, d.visit.status) == ('Pending', 14, AppointmentStatus.COMPLETED)


def test_history_checks_access_before_loading_and_patient_scope_is_implicit(clinical_data):
    d = clinical_data
    rx, _ = issue(d)
    other = make_visit(admin=d.admin, patient=d.other_patient, doctor=d.other_profile)
    ClinicalService().save_report(d.other_doctor, other.id, **(REPORT | {'notes': 'Unrelated notes'}))
    provider = Mock()
    provider.list_published_results.return_value = [
        PublishedLabResult('Older', 'Demo result', datetime(2025, 1, 1)),
        PublishedLabResult('Newer', 'Demo result', datetime(2025, 1, 2)),
    ]
    svc = ClinicalService(provider)
    svc.repo.list_reports = Mock(wraps=svc.repo.list_reports)
    with pytest.raises(Forbidden):
        svc.doctor_history(d.doctor, d.other_patient.id)
    svc.repo.list_reports.assert_not_called()
    provider.list_published_results.assert_not_called()
    result = svc.doctor_history(d.doctor, d.patient.id)
    assert [r.notes for r in result.records.reports] == [REPORT['notes']]
    assert result.records.prescriptions == (rx,)
    assert [r.test_name for r in result.lab_results] == ['Newer', 'Older']
    provider.list_published_results.assert_called_once_with(doctor=d.doctor, patient_id=d.patient.id)
    assert svc.patient_records(d.other_patient).prescriptions == ()
    assert svc.patient_records(d.patient).prescriptions == (rx,)
    assert ClinicalService().doctor_history(d.doctor, d.patient.id).lab_results is None
    with pytest.raises(AccessDenied):
        svc.patient_records(d.doctor)
