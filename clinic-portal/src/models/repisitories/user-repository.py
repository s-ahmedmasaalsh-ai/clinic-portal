from src.extensions import db
from src.models.entities.user import AuditLog, User
from src.models.repositories.base import BaseRepository


class UserRepository(BaseRepository):    #BaseRepository يورث من ال
    """استعلامات المستخدمين وسجل العمليات."""

    def __init__(self):
        super().__init__(User)

    def find_by_email(self, email: str):
        statement = db.select(User).where(
            User.email == email.strip().lower() #.strip() تحذف أي مسافات زائدة في البداية أو النهاية \ .lower() تحول الحروف إلى صغيرة
        )

        return db.session.execute(statement).scalar_one_or_none()

    def add_audit(      # تسجل اي حدث امني log in sucess \ filed \ chang password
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
