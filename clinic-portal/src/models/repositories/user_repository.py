from src.extensions import db
from src.models.entities.user import AuditLog, User
from src.models.repositories.base import BaseRepository


class UserRepository(BaseRepository):
    """استعلامات المستخدمين وسجل العمليات."""

    def __init__(self):
        super().__init__(User)

    def find_by_email(self, email: str):
        statement = db.select(User).where(
            User.email == email.strip().lower()
        )
        return db.session.execute(statement).scalar_one_or_none()

    def lock_by_id(self, user_id):
        """Lock and refresh a user before authentication state is changed."""
        if db.session.get_bind().dialect.name == "sqlite":
            # SQLite has no row locks; a no-op write takes its write lock.
            db.session.execute(
                db.update(User)
                .where(User.id == user_id)
                .values(failed_login_attempts=User.failed_login_attempts)
                .execution_options(synchronize_session=False)
            )
            statement = db.select(User).where(User.id == user_id)
        else:
            statement = (
                db.select(User).where(User.id == user_id).with_for_update()
            )
        statement = statement.execution_options(populate_existing=True)
        return db.session.execute(statement).scalar_one_or_none()

    def add_audit(
        self,
        *,
        user_id,
        action,
        entity=None,
        entity_id=None,
        ip_address=None,
    ):
        audit = AuditLog(
            user_id=user_id,
            action=action,
            entity=entity,
            entity_id=entity_id,
            ip_address=ip_address,
        )
        db.session.add(audit)
        return audit
