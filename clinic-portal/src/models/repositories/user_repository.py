from sqlalchemy.orm import joinedload

from src.extensions import db
from src.models.entities.user import AuditLog, Doctor, Specialty, User, ROLE_ADMIN
from src.models.repositories.base import BaseRepository


class UserRepository(BaseRepository):
    """استعلامات المستخدمين وسجل العمليات."""

    def __init__(self):
        super().__init__(User)

    def get_by_id(self, user_id, *, refresh=False):
        if not refresh:
            return super().get_by_id(user_id)
        statement = (
            db.select(User)
            .where(User.id == user_id)
            .execution_options(populate_existing=True)
        )
        return db.session.execute(statement).scalar_one_or_none()

    def lock_by_id(self, user_id):
        """Acquire the user lock and refresh it before a sensitive state change."""
        if db.session.get_bind().dialect.name == "sqlite":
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
        return db.session.execute(
            statement.execution_options(populate_existing=True)
        ).scalar_one_or_none()

    def list_accounts(self, role=None):
        statement = db.select(User).options(joinedload(User.doctor_profile)).order_by(User.name, User.id)
        if role:
            statement = statement.where(User.role == role)
        return db.session.execute(statement).unique().scalars().all()

    def list_specialties(self):
        statement = db.select(Specialty).order_by(Specialty.name, Specialty.id)
        return db.session.execute(statement).scalars().all()

    def get_specialty(self, specialty_id):
        if specialty_id is None:
            return None
        return db.session.get(Specialty, specialty_id)

    def count_active_admins(self):
        statement = db.select(db.func.count(User.id)).where(
            User.role == ROLE_ADMIN, User.account_status == "active"
        )
        return db.session.execute(statement).scalar_one()

    def find_by_email(self, email: str):
        statement = db.select(User).where(
            User.email == email.strip().lower()
        )
        return db.session.execute(statement).scalar_one_or_none()

    def get_doctor_profile(self, doctor_id):
        return db.session.get(Doctor, doctor_id)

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
