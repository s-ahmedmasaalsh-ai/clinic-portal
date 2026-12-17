from src.extensions import db
from src.models.entities.pharmacy import Medicine
from src.models.repositories.base import BaseRepository


class MedicineRepository(BaseRepository):
    def __init__(self):
        super().__init__(Medicine)

    @staticmethod
    def list_all(*, active_only=False):
        stmt = db.select(Medicine).order_by(Medicine.name, Medicine.id)
        if active_only:
            stmt = stmt.where(Medicine.is_active.is_(True))
        return db.session.scalars(stmt).all()

    @staticmethod
    def lock_active_ids(ids):
        # On SQLite the caller already holds the write lock on the visit.
        stmt = db.select(Medicine.id).where(Medicine.id.in_(ids), Medicine.is_active.is_(True))
        return set(db.session.scalars(stmt.order_by(Medicine.id).with_for_update()).all())

    @staticmethod
    def debit(medicine_id, quantity):
        stmt = (
            db.update(Medicine)
            .where(
                Medicine.id == medicine_id, Medicine.is_active.is_(True),
                Medicine.stock_quantity >= quantity,
            )
            .values(stock_quantity=Medicine.stock_quantity - quantity, version=Medicine.version + 1)
            .execution_options(synchronize_session=False)
        )
        return db.session.execute(stmt).rowcount == 1

    @staticmethod
    def update_if_current(medicine_id, version, **values):
        stmt = (
            db.update(Medicine)
            .where(Medicine.id == medicine_id, Medicine.version == version, Medicine.is_active.is_(True))
            .values(**values, version=Medicine.version + 1)
            .execution_options(synchronize_session=False)
        )
        return db.session.execute(stmt).rowcount == 1
