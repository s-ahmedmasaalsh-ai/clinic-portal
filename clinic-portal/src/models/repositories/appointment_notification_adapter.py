"""Compatibility adapter from appointment notifications to the dedicated repository.

Scheduling's legacy repository contract predates NotificationRepository and uses
positional arguments plus the shorter ``list_notifications`` name. This adapter
keeps that active call shape stable while notification persistence and ownership
queries live in their dedicated repository.
"""

from src.models.repositories.notification_repository import NotificationRepository


class AppointmentNotificationAdapter:
    """Translate the appointment-facing notification API to its repository port."""

    def __init__(self, repository=None):
        self._repository = repository or NotificationRepository()

    def add_notification(self, user_id, title, body):
        return self._repository.create(user_id, title, body)

    def list_notifications(self, user_id, unread_only=False):
        return self._repository.list_for_user(user_id, unread_only=unread_only)

    def count_unread(self, user_id):
        return self._repository.count_unread(user_id)

    def get_notification(self, notification_id, user_id):
        return self._repository.get_for_user(notification_id, user_id)
