"""Stable clinical-facing contract and adapter for optional lab integrations.

This module only adapts already-published results supplied by another module. It
contains no lab workflow, persistence, or FR21–FR25 functionality.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Protocol


@dataclass(frozen=True)
class PublishedLabResult:
    """Display-only result DTO consumed by a patient's clinical history."""

    test_name: str
    summary: str
    published_at: datetime
    is_critical: bool = False
    specimen_id: str | None = None
    specimen_timeline: tuple[dict[str, object], ...] = ()


class LabResultsProvider(Protocol):
    """External provider boundary; its record types belong to the Lab module."""

    def list_published_results(
        self, *, doctor, patient_id: int
    ) -> Sequence[object]: ...


class PublishedLabResults(Protocol):
    """Stable clinical-facing port returned by the adapter."""

    def list_published_results(
        self, *, doctor, patient_id: int
    ) -> Sequence[PublishedLabResult]: ...


class PublishedLabResultsAdapter:
    """Adapt provider records into a stable, UTC-normalized clinical DTO.

    Lab integrations may return dictionaries, ORM objects, or their own DTO
    instances. Clinical history receives only these three display fields and
    never depends on a provider's persistence model.
    """

    def __init__(self, provider: LabResultsProvider):
        if not callable(getattr(provider, "list_published_results", None)):
            raise TypeError("Lab result provider must implement list_published_results().")
        self._provider = provider

    def list_published_results(self, *, doctor, patient_id: int) -> tuple[PublishedLabResult, ...]:
        records = self._provider.list_published_results(
            doctor=doctor,
            patient_id=patient_id,
        )
        if records is None:
            raise TypeError("Lab result provider must return a sequence, not None.")
        return tuple(self._adapt_record(record) for record in records)

    @classmethod
    def _adapt_record(cls, record) -> PublishedLabResult:
        test_name = cls._field(record, "test_name")
        summary = cls._field(record, "summary")
        published_at = cls._field(record, "published_at")
        if not isinstance(test_name, str) or not test_name.strip():
            raise ValueError("Published lab results require a non-empty test_name.")
        if not isinstance(summary, str):
            raise ValueError("Published lab results require a text summary.")
        return PublishedLabResult(
            test_name=test_name.strip(),
            summary=summary,
            published_at=cls._utc_datetime(published_at),
            is_critical=cls._optional_field(record, "is_critical", False),
            specimen_id=cls._optional_field(record, "specimen_id", None),
            specimen_timeline=tuple(
                cls._optional_field(record, "specimen_timeline", ()) or ()
            ),
        )

    @staticmethod
    def _optional_field(record, name, default):
        if isinstance(record, Mapping):
            return record.get(name, default)
        return getattr(record, name, default)

    @staticmethod
    def _field(record, name):
        if isinstance(record, Mapping):
            try:
                return record[name]
            except KeyError as exc:
                raise ValueError(f"Published lab result is missing {name!r}.") from exc
        try:
            return getattr(record, name)
        except AttributeError as exc:
            raise ValueError(f"Published lab result is missing {name!r}.") from exc

    @staticmethod
    def _utc_datetime(value) -> datetime:
        if isinstance(value, str):
            iso_value = value[:-1] + "+00:00" if value.endswith("Z") else value
            try:
                value = datetime.fromisoformat(iso_value)
            except ValueError as exc:
                raise ValueError("published_at must be an ISO-8601 datetime.") from exc
        if not isinstance(value, datetime):
            raise ValueError("published_at must be a datetime or ISO-8601 string.")
        if value.tzinfo is None:
            # The integration contract defines naive provider timestamps as UTC.
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
