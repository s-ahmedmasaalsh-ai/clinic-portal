from src.extensions import db


class BaseRepository:
    """
    عمليات قاعدة بيانات مشتركة.

    ملاحظة:
    الـ repository لا يعمل commit بنفسه.
    الـ service هي اللي تقرر حدود العملية وتعمل commit أو rollback.
    """

    def __init__(self, model):#لجدول اللي هيتعامل معاه
        self.model = model

    def get_by_id(self, entity_id):# سيرش باستخدام الid
        return db.session.get(self.model, entity_id)

    def add(self, entity):
        db.session.add(entity)
        return entity

    def delete(self, entity):
        db.session.delete(entity)

    def list_all(self):
        return db.session.execute(
            db.select(self.model)
        ).scalars().all()
