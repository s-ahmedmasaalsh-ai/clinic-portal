from datetime import datetime

from sqlalchemy import false

from src.exceptions import IllegalTransition
from src.extensions import db

LAB_URGENCIES = ("Routine", "Urgent")
EQUIPMENT_URGENCIES = ("Low", "Normal", "Urgent")
# Use the same application quantity ceiling as pharmacy inventory requests.
MAX_EQUIPMENT_QUANTITY = 1_000_000_000


class LabStatus:
    REQUESTED = "Requested"
    SAMPLE_COLLECTED = "Sample Collected"
    IN_PROGRESS = "In Progress"
    COMPLETED = "Completed"


LAB_TRANSITIONS = {
    LabStatus.REQUESTED: {LabStatus.SAMPLE_COLLECTED},
    LabStatus.SAMPLE_COLLECTED: {LabStatus.IN_PROGRESS},
    LabStatus.IN_PROGRESS: {LabStatus.COMPLETED},
    LabStatus.COMPLETED: set(),
}


class EquipmentStatus:
    PENDING = "Pending"
    PREPARED = "Prepared"
    UNAVAILABLE = "Unavailable"


EQUIPMENT_TRANSITIONS = {
    EquipmentStatus.PENDING: {
        EquipmentStatus.PREPARED,
        EquipmentStatus.UNAVAILABLE,
    },
    EquipmentStatus.PREPARED: set(),
    EquipmentStatus.UNAVAILABLE: set(),
}


class LabRequest(db.Model):
    __tablename__ = "lab_requests"
    __table_args__ = (
        db.Index("ix_lab_requests_patient_status", "patient_id", "status"),
        db.Index("ix_lab_requests_doctor_status", "doctor_id", "status"),
        db.Index("ix_lab_requests_status_created", "status", "created_at"),
        db.Index("uq_lab_requests_specimen_id", "specimen_id", unique=True),
    )

    id = db.Column("lab_request_id", db.Integer, primary_key=True)
    patient_id = db.Column(
        db.Integer, db.ForeignKey("users.id"), nullable=False, index=True
    )
    doctor_id = db.Column(
        db.Integer, db.ForeignKey("doctors.user_id"), nullable=False, index=True
    )
    appointment_id = db.Column(
        db.Integer,
        db.ForeignKey("appointments.appointment_id"),
        nullable=False,
        index=True,
    )
    test_name = db.Column(db.String(120), nullable=False)
    notes = db.Column(db.String(500), nullable=True)
    specimen_id = db.Column(db.String(64), nullable=True)
    urgency = db.Column(db.String(16), nullable=False, default="Routine")
    status = db.Column(
        db.String(24), nullable=False, default=LabStatus.REQUESTED, index=True
    )
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(
        db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    patient = db.relationship(
        "User",
        foreign_keys=[patient_id],
        backref=db.backref("lab_requests", order_by="LabRequest.created_at.desc()"),
    )
    doctor = db.relationship(
        "Doctor",
        foreign_keys=[doctor_id],
        backref=db.backref("lab_requests", order_by="LabRequest.created_at.desc()"),
    )
    appointment = db.relationship(
        "Appointment",
        foreign_keys=[appointment_id],
        backref=db.backref("lab_requests", order_by="LabRequest.created_at.desc()"),
    )
    result = db.relationship(
        "LabResult",
        back_populates="lab_request",
        uselist=False,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    specimen_events = db.relationship(
        "LabSpecimenEvent",
        back_populates="lab_request",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="LabSpecimenEvent.created_at, LabSpecimenEvent.id",
    )

    def transition_to(self, new_status):
        if new_status not in LAB_TRANSITIONS.get(self.status, set()):
            raise IllegalTransition(
                f"Cannot move lab request from {self.status} to {new_status}."
            )
        self.status = new_status


class LabResult(db.Model):
    __tablename__ = "lab_results"

    id = db.Column("lab_result_id", db.Integer, primary_key=True)
    lab_request_id = db.Column(
        db.Integer,
        db.ForeignKey("lab_requests.lab_request_id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    values_json = db.Column(db.JSON, nullable=False)
    is_critical = db.Column(
        db.Boolean, nullable=False, default=False, server_default=false()
    )
    comments = db.Column(db.String(1000), nullable=True)
    entered_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    published_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    lab_request = db.relationship("LabRequest", back_populates="result")
    technician = db.relationship("User", foreign_keys=[entered_by])


class LabSpecimenEvent(db.Model):
    __tablename__ = "lab_specimen_events"
    __table_args__ = (
        db.Index("ix_lab_specimen_events_request_time", "lab_request_id", "created_at"),
    )

    id = db.Column(db.Integer, primary_key=True)
    lab_request_id = db.Column(
        db.Integer,
        db.ForeignKey("lab_requests.lab_request_id", ondelete="CASCADE"),
        nullable=False,
    )
    event_type = db.Column(db.String(32), nullable=False)
    actor_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    notes = db.Column(db.String(500), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    lab_request = db.relationship("LabRequest", back_populates="specimen_events")
    actor = db.relationship("User", foreign_keys=[actor_id])


class EquipmentRequest(db.Model):
    __tablename__ = "equipment_requests"
    __table_args__ = (
        db.CheckConstraint("quantity > 0", name="ck_equipment_quantity_positive"),
        db.CheckConstraint(
            f"quantity <= {MAX_EQUIPMENT_QUANTITY}",
            name="ck_equipment_quantity_upper",
        ),
        db.Index("ix_equipment_requests_status_urgency", "status", "urgency"),
        db.Index("ix_equipment_requests_doctor_created", "doctor_id", "created_at"),
    )

    id = db.Column("equipment_request_id", db.Integer, primary_key=True)
    doctor_id = db.Column(
        db.Integer, db.ForeignKey("doctors.user_id"), nullable=False, index=True
    )
    patient_id = db.Column(
        db.Integer, db.ForeignKey("users.id"), nullable=True, index=True
    )
    item_name = db.Column(db.String(120), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    urgency = db.Column(db.String(16), nullable=False, default="Normal")
    status = db.Column(
        db.String(24), nullable=False, default=EquipmentStatus.PENDING, index=True
    )
    manager_note = db.Column(db.String(500), nullable=True)
    expected_date = db.Column(db.Date, nullable=True)
    manager_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(
        db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    doctor = db.relationship(
        "Doctor",
        foreign_keys=[doctor_id],
        backref=db.backref(
            "equipment_requests", order_by="EquipmentRequest.created_at.desc()"
        ),
    )
    patient = db.relationship("User", foreign_keys=[patient_id])
    manager = db.relationship("User", foreign_keys=[manager_id])

    def transition_to(self, new_status):
        if new_status not in EQUIPMENT_TRANSITIONS.get(self.status, set()):
            raise IllegalTransition(
                f"Cannot move equipment request from {self.status} to {new_status}."
            )
        self.status = new_status


class EquipmentAsset(db.Model):
    __tablename__ = "equipment_assets"
    __table_args__ = (
        db.Index("ix_equipment_assets_maintenance_due", "next_maintenance_date"),
        db.Index("ix_equipment_assets_calibration_due", "calibration_due_date"),
    )

    id = db.Column(db.Integer, primary_key=True)
    asset_tag = db.Column(db.String(64), nullable=False, unique=True)
    name = db.Column(db.String(120), nullable=False)
    next_maintenance_date = db.Column(db.Date, nullable=True)
    calibration_due_date = db.Column(db.Date, nullable=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(
        db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    creator = db.relationship("User", foreign_keys=[created_by])
    maintenance_entries = db.relationship(
        "EquipmentMaintenance",
        back_populates="asset",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="EquipmentMaintenance.performed_on.desc(), EquipmentMaintenance.id.desc()",
    )


class EquipmentMaintenance(db.Model):
    __tablename__ = "equipment_maintenance"
    __table_args__ = (
        db.CheckConstraint(
            "maintenance_type IN ('Maintenance', 'Calibration')",
            name="ck_equipment_maintenance_type",
        ),
        db.Index("ix_equipment_maintenance_asset_date", "asset_id", "performed_on"),
    )

    id = db.Column(db.Integer, primary_key=True)
    asset_id = db.Column(
        db.Integer,
        db.ForeignKey("equipment_assets.id", ondelete="CASCADE"),
        nullable=False,
    )
    maintenance_type = db.Column(db.String(24), nullable=False)
    performed_on = db.Column(db.Date, nullable=False)
    next_due_date = db.Column(db.Date, nullable=True)
    manager_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    note = db.Column(db.String(500), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    asset = db.relationship("EquipmentAsset", back_populates="maintenance_entries")
    manager = db.relationship("User", foreign_keys=[manager_id])
