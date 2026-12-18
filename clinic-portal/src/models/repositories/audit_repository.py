from sqlalchemy import func, or_, select

from src.extensions import db
from src.models.entities.user import AuditLog, User


class AuditLogRepository:
    def list_entries(
        self,
        action=None,
        entity=None,
        actor=None,
        start=None,
        end=None,
        page=1,
        per_page=30,
    ):
        statement = select(AuditLog, User.name, User.email).outerjoin(
            User, AuditLog.user_id == User.id
        )
        filters = []
        if action:
            filters.append(AuditLog.action.ilike(f"%{action}%"))
        if entity:
            filters.append(AuditLog.entity.ilike(f"%{entity}%"))
        if actor:
            search = f"%{actor}%"
            filters.append(or_(User.name.ilike(search), User.email.ilike(search)))
        if start:
            filters.append(AuditLog.created_at >= start)
        if end:
            filters.append(AuditLog.created_at < end)
        if filters:
            statement = statement.where(*filters)

        count_statement = select(func.count(AuditLog.id)).outerjoin(
            User, AuditLog.user_id == User.id
        )
        if filters:
            count_statement = count_statement.where(*filters)
        total = db.session.execute(count_statement).scalar_one()

        statement = (
            statement.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
            .offset((page - 1) * per_page)
            .limit(per_page)
        )
        rows = db.session.execute(statement).all()
        return rows, total
