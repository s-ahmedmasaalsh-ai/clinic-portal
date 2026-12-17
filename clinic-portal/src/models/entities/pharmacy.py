from datetime import datetime

from src.extensions import db


class PrescriptionStatus:
    NEW = "New"
    DISPENSED = "Dispensed"
    PARTIAL = "Partially Dispensed"
    UNAVAILABLE = "Unavailable"


class Medicine(db.Model):
    __tablename__ = "medicines"
    __table_args__ = (
        db.UniqueConstraint("name_key", name="uq_medicines_name_key"),
        db.CheckConstraint("stock_quantity >= 0", name="ck_medicine_stock"),
        db.CheckConstraint("unit_price >= 0", name="ck_medicine_price"),
        db.CheckConstraint("low_stock_threshold >= 0", name="ck_medicine_threshold"),
    )

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    name_key = db.Column(db.String(255), nullable=False)
    stock_quantity = db.Column(db.Integer, nullable=False)
    unit_price = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    low_stock_threshold = db.Column(db.Integer, nullable=False, default=0)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    version = db.Column(db.Integer, nullable=False, default=1)


class Prescription(db.Model):
    __tablename__ = "prescriptions"
    __table_args__ = (
        db.UniqueConstraint("report_id", name="uq_prescriptions_report"),
        db.CheckConstraint(
            "status IN ('New', 'Dispensed', 'Partially Dispensed', 'Unavailable')",
            name="ck_prescription_status",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    report_id = db.Column(db.Integer, db.ForeignKey("visit_reports.id"), nullable=False)
    dispensed_by = db.Column(db.Integer, db.ForeignKey("users.id"))
    status = db.Column(db.String(24), nullable=False, default=PrescriptionStatus.NEW)
    issued_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    processed_at = db.Column(db.DateTime)

    report = db.relationship("VisitReport", back_populates="prescription")
    items = db.relationship(
        "PrescriptionItem", back_populates="prescription", cascade="all, delete-orphan",
        order_by="PrescriptionItem.id",
    )


class PrescriptionItem(db.Model):
    __tablename__ = "prescription_items"
    __table_args__ = (
        db.UniqueConstraint("prescription_id", "medicine_id", name="uq_prescription_item_medicine"),
        db.CheckConstraint("duration_days > 0 AND quantity > 0", name="ck_prescription_item_amounts"),
        db.CheckConstraint(
            "dispensed_quantity >= 0 AND dispensed_quantity <= quantity", name="ck_item_dispensed",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    prescription_id = db.Column(
        db.Integer, db.ForeignKey("prescriptions.id", ondelete="CASCADE"), nullable=False,
    )
    medicine_id = db.Column(
        db.Integer, db.ForeignKey("medicines.id", ondelete="RESTRICT"), nullable=False, index=True,
    )
    dose = db.Column(db.String(120), nullable=False)
    duration_days = db.Column(db.Integer, nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    dispensed_quantity = db.Column(db.Integer, nullable=False, default=0)

    prescription = db.relationship("Prescription", back_populates="items")
    medicine = db.relationship("Medicine")


class StockMovement(db.Model):
    """Immutable record of the debit for a single dispensed prescription line."""

    __tablename__ = "stock_movements"
    __table_args__ = (
        db.UniqueConstraint("prescription_item_id", name="uq_stock_movement_item"),
        db.CheckConstraint("quantity > 0", name="ck_stock_movement_quantity"),
    )

    id = db.Column(db.Integer, primary_key=True)
    prescription_item_id = db.Column(db.Integer, db.ForeignKey("prescription_items.id"), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
