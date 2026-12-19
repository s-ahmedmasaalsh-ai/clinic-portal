from sqlalchemy import func

from src.extensions import db
from src.models.entities.appointment import Notification
from src.models.repositories.base import BaseRepository


class NotificationRepository(BaseRepository):
    """Persistence operations for user-owned in-app notifications."""

    def __init__(self):
        super().__init__(Notification)

    def create(self, user_id, title, body):
        return self.add(Notification.build(user_id=user_id, title=title, body=body))

    def list_for_user(self, user_id, *, unread_only=False):
        statement = (
            db.select(Notification)
            .where(Notification.user_id == user_id)
            .order_by(Notification.created_at.desc(), Notification.id.desc())
        )
        if unread_only:
            statement = statement.where(Notification.is_read.is_(False))
        return db.session.scalars(statement).all()

    def count_unread(self, user_id):
        statement = db.select(func.count(Notification.id)).where(
            Notification.user_id == user_id,
            Notification.is_read.is_(False),
        )
        return db.session.scalar(statement)

    def get_for_user(self, notification_id, user_id):
        statement = db.select(Notification).where(
            Notification.id == notification_id,
            Notification.user_id == user_id,
        )
        return db.session.scalar(statement)
