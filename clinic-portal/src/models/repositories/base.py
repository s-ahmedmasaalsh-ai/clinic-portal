from src.extensions import db


class BaseRepository:
    """Small shared persistence primitives; domain queries stay in subclasses."""

    def __init__(self, model):
        self.model = model

    def get_by_id(self, record_id):
        return db.session.get(self.model, record_id)

    def get_for_update(self, record_id):
        """Load a row with a database lock where the dialect supports it."""
        return db.session.get(self.model, record_id, with_for_update=True)

    def get_all(self):
        return db.session.execute(db.select(self.model)).scalars().all()

    def add(self, instance):
        db.session.add(instance)
        return instance

    def delete(self, instance):
        db.session.delete(instance)

    def flush(self):
        """Write pending changes without committing the caller's transaction."""
        db.session.flush()
