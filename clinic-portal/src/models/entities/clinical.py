from datetime import datetime

from src.extensions import db

SEVERITIES = ("danger", "safe", "simple")


class VisitReport(db.Model):
    __tablename__ = "visit_reports"
    __table_args__ = (
        db.UniqueConstraint("appointment_id", name="uq_visit_reports_appointment"),
        db.CheckConstraint("severity IN ('danger', 'safe', 'simple')", name="ck_visit_severity"),
    )

    id = db.Column(db.Integer, primary_key=True)
    appointment_id = db.Column(db.Integer, db.ForeignKey("appointments.appointment_id"), nullable=False)
    author_id = db.Column(db.Integer, db.ForeignKey("doctors.user_id"), nullable=False)
    severity = db.Column(db.String(10), nullable=False)
    diagnosis = db.Column(db.String(500), nullable=False)
    notes = db.Column(db.Text, nullable=False)
    follow_up_needed = db.Column(db.Boolean, nullable=False)
    published_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    appointment = db.relationship("Appointment")
    prescription = db.relationship("Prescription", back_populates="report", uselist=False)


class FollowUpRequest(db.Model):
    __tablename__ = "follow_up_requests"
    __table_args__ = (
        db.UniqueConstraint("appointment_id", name="uq_follow_ups_appointment"),
        db.CheckConstraint("interval_days > 0", name="ck_follow_up_interval"),
    )

    id = db.Column(db.Integer, primary_key=True)
    appointment_id = db.Column(db.Integer, db.ForeignKey("appointments.appointment_id"), nullable=False)
    interval_days = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="Pending")

    appointment = db.relationship("Appointment")
