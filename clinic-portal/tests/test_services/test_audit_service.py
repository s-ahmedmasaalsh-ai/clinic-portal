from datetime import date, datetime, time, timedelta

import pytest

from src.exceptions import ValidationError
from src.extensions import db
from src.models.entities.user import AuditLog
from src.models.services.audit_service import AuditService
from tests.fixtures.support import create_support_clinic


def test_audit_filters_by_action_actor_and_date(app):
    with app.app_context():
        clinic = create_support_clinic()
        today = date.today()
        db.session.add_all(
            [
                AuditLog(
                    user_id=clinic["admin"].id,
                    action="lab_result_published",
                    entity="lab_request",
                    entity_id=3,
                    ip_address="127.0.0.1",
                    created_at=datetime.combine(today, time(10)),
                ),
                AuditLog(
                    user_id=clinic["doctor"].user_id,
                    action="equipment_requested",
                    entity="equipment_request",
                    entity_id=4,
                    created_at=datetime.combine(today - timedelta(days=2), time(9)),
                ),
            ]
        )
        db.session.commit()

        result = AuditService().list_entries(
            action="lab_result",
            actor="Admin One",
            start_date=today.isoformat(),
            end_date=today.isoformat(),
        )

        assert result["total"] == 1
        assert result["entries"][0]["action"] == "lab_result_published"
        assert result["entries"][0]["actor_email"] == clinic["admin"].email


def test_audit_pagination_and_bad_filters(app):
    with app.app_context():
        clinic = create_support_clinic()
        for number in range(5):
            db.session.add(
                AuditLog(
                    user_id=clinic["admin"].id,
                    action=f"action_{number}",
                    entity="test",
                    entity_id=number,
                    created_at=datetime(2026, 12, 1, 9, number),
                )
            )
        db.session.commit()

        result = AuditService(per_page=2).list_entries(page=2)
        assert result["total"] == 5
        assert result["page"] == 2
        assert len(result["entries"]) == 2
        assert AuditService(per_page=2).list_entries(page=99)["page"] == 3
        exported = AuditService(per_page=2).export_entries(max_rows=5)
        assert len(exported) == 5
        with pytest.raises(ValidationError, match="add filters"):
            AuditService(per_page=2).export_entries(max_rows=4)

        with pytest.raises(ValidationError):
            AuditService().list_entries(start_date="not-a-date")
        with pytest.raises(ValidationError):
            AuditService().list_entries(
                start_date="2026-12-02",
                end_date="2026-12-01",
            )
        with pytest.raises(ValidationError):
            AuditService().list_entries(page=0)


def test_audit_export_enforces_the_global_ten_thousand_row_ceiling():
    class OversizedRepository:
        def list_entries(self, **_kwargs):
            return [], 10_001

    with pytest.raises(ValidationError, match="at most 10000"):
        AuditService(repo=OversizedRepository()).export_entries(max_rows=20_000)
