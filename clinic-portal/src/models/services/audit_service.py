from datetime import date, datetime, time, timedelta

from src.exceptions import ValidationError
from src.models.repositories.audit_repository import AuditLogRepository

MAX_EXPORT_ROWS = 10_000


class AuditService:
    def __init__(self, repo=None, per_page=30):
        self.repo = repo or AuditLogRepository()
        self.per_page = per_page

    @staticmethod
    def _clean_date(value, label):
        if not value:
            return None
        try:
            return date.fromisoformat(value)
        except (TypeError, ValueError) as exc:
            raise ValidationError(f"Enter a valid {label} date.") from exc

    def list_entries(
        self,
        action=None,
        entity=None,
        actor=None,
        start_date=None,
        end_date=None,
        page=1,
    ):
        action = (action or "").strip() or None
        entity = (entity or "").strip() or None
        actor = (actor or "").strip() or None
        if action and len(action) > 60:
            raise ValidationError("Action filter is too long.")
        if entity and len(entity) > 40:
            raise ValidationError("Entity filter is too long.")
        if actor and len(actor) > 160:
            raise ValidationError("User filter is too long.")

        start = self._clean_date(start_date, "start")
        finish = self._clean_date(end_date, "end")
        if start and finish and start > finish:
            raise ValidationError("Start date must not be after end date.")
        start_at = datetime.combine(start, time.min) if start else None
        end_at = (
            datetime.combine(finish + timedelta(days=1), time.min) if finish else None
        )

        try:
            page = int(page)
        except (TypeError, ValueError) as exc:
            raise ValidationError("Page must be a positive number.") from exc
        if page < 1:
            raise ValidationError("Page must be a positive number.")

        rows, total = self.repo.list_entries(
            action=action,
            entity=entity,
            actor=actor,
            start=start_at,
            end=end_at,
            page=page,
            per_page=self.per_page,
        )
        pages = max(1, (total + self.per_page - 1) // self.per_page)
        if page > pages:
            page = pages
            rows, total = self.repo.list_entries(
                action=action,
                entity=entity,
                actor=actor,
                start=start_at,
                end=end_at,
                page=page,
                per_page=self.per_page,
            )

        entries = []
        for row in rows:
            item = row[0]
            entries.append(
                {
                    "id": item.id,
                    "user_id": item.user_id,
                    "actor_name": row[1] or "Unknown account",
                    "actor_email": row[2] or "",
                    "action": item.action,
                    "entity": item.entity,
                    "entity_id": item.entity_id,
                    "ip_address": item.ip_address,
                    "created_at": item.created_at,
                }
            )

        return {
            "entries": entries,
            "total": total,
            "page": page,
            "pages": pages,
            "filters": {
                "action": action or "",
                "entity": entity or "",
                "actor": actor or "",
                "start_date": start_date or "",
                "end_date": end_date or "",
            },
        }

    def export_entries(self, *, max_rows=MAX_EXPORT_ROWS, **filters):
        if type(max_rows) is not int or max_rows < 1:
            raise ValidationError("Export row limit must be a positive integer.")
        max_rows = min(max_rows, MAX_EXPORT_ROWS)
        first_page = self.list_entries(**filters, page=1)
        if first_page["total"] > max_rows:
            raise ValidationError(
                f"Export matches {first_page['total']} entries; add filters to export at most {max_rows}."
            )

        entries = list(first_page["entries"])
        for page in range(2, first_page["pages"] + 1):
            entries.extend(self.list_entries(**filters, page=page)["entries"])
        return entries
