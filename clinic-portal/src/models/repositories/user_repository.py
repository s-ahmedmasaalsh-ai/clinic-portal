from src.extensions import db
from src.models.entities.user import AuditLog, Doctor, User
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
