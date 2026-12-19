from sqlalchemy.orm import joinedload

from src.extensions import db
from src.models.entities.user import (
    ROLE_ADMIN,
    AuditLog,
    Doctor,
    Specialty,
    User,
)
from src.models.repositories.base import BaseRepository


class UserRepository(BaseRepository):
    """استعلامات المستخدمين وسجل العمليات."""

    def __init__(self):
        super().__init__(User)

    def list_accounts(self, role=None):
        statement = (
            db.select(User)
            .options(joinedload(User.doctor_profile).joinedload(Doctor.specialty))
            .order_by(User.role, User.name)
        )
        if role:
            statement = statement.where(User.role == role)
        return db.session.execute(statement).scalars().all()

    def count_active_admins(self):
        statement = db.select(db.func.count(User.id)).where(
            User.role == ROLE_ADMIN,
            User.account_status == "active",
        )
        return db.session.execute(statement).scalar_one()

    def get_specialty(self, specialty_id):
        if not specialty_id:
            return None
        return db.session.get(Specialty, specialty_id)

    def list_specialties(self):
        statement = db.select(Specialty).order_by(Specialty.name)
        return db.session.execute(statement).scalars().all()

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
