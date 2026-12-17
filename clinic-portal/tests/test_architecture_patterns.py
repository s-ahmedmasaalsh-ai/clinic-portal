from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import email_validator

from src import create_app
from src.config import TestingConfig
from src.controllers.forms.auth_forms import LoginForm
from src.models.services.clinical_service import ClinicalService
from src.models.services.email_validation import (
    DemoEmailValidationStrategy,
    PublicEmailValidationStrategy,
)
from src.models.services.lab_results import PublishedLabResultsAdapter


def test_email_validation_strategy_accepts_demo_domains_only_when_selected():
    demo_policy = DemoEmailValidationStrategy()
    production_policy = PublicEmailValidationStrategy()

    demo_policy.validate("patient@clinic.test")
    with pytest.raises(email_validator.EmailNotValidError):
        production_policy.validate("patient@clinic.test")
    production_policy.validate("patient@example.com")


def test_portal_email_form_uses_the_app_scoped_strategy():
    demo_app = create_app(TestingConfig)
    production_like_app = create_app(
        {
            "APP_ENV": "testing",
            "TESTING": True,
            "SECRET_KEY": "public-policy-test-key",
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "WTF_CSRF_ENABLED": False,
            "ALLOW_RESERVED_TLD_EMAILS": False,
        }
    )

    with demo_app.test_request_context("/auth/login"):
        form = LoginForm(data={"email": "patient@clinic.test", "password": "x"})
        assert form.email.validate(form)
    with production_like_app.test_request_context("/auth/login"):
        form = LoginForm(data={"email": "patient@clinic.test", "password": "x"})
        assert not form.email.validate(form)
        assert "email" in form.email.errors[0].lower() or "domain" in form.email.errors[0].lower()


def test_lab_results_adapter_normalizes_provider_records_to_stable_utc_dtos():
    provider = Mock()
    provider.list_published_results.return_value = [
        {
            "test_name": "  CBC  ",
            "summary": "Normal",
            "published_at": "2026-12-17T15:30:00+03:00",
        },
        SimpleNamespace(
            test_name="Chemistry",
            summary="No abnormal values",
            published_at=datetime(2026, 12, 17, 12, 0),
        ),
    ]
    doctor = object()
    adapter = PublishedLabResultsAdapter(provider)

    results = adapter.list_published_results(doctor=doctor, patient_id=42)

    assert [(result.test_name, result.summary) for result in results] == [
        ("CBC", "Normal"),
        ("Chemistry", "No abnormal values"),
    ]
    assert results[0].published_at == datetime(2026, 12, 17, 12, 30, tzinfo=timezone.utc)
    assert results[1].published_at == datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc)
    assert all(result.published_at.tzinfo == timezone.utc for result in results)
    provider.list_published_results.assert_called_once_with(doctor=doctor, patient_id=42)


def test_clinical_service_wraps_external_lab_provider_with_the_adapter():
    provider = Mock()
    provider.list_published_results.return_value = [
        {"test_name": "CBC", "summary": "Published", "published_at": "2026-12-17T12:00:00Z"}
    ]

    service = ClinicalService(lab_results=provider)

    assert isinstance(service.lab_results, PublishedLabResultsAdapter)
    results = service.lab_results.list_published_results(
        doctor="doctor",
        patient_id=7,
    )
    assert results[0].test_name == "CBC"
