from datetime import datetime, timedelta

from src.exceptions import IllegalTransition
from src.extensions import db

MAX_SLOT_MINUTES = 8 * 60


class AppointmentStatus:
    REQUESTED = "Requested"
    CONFIRMED = "Confirmed"
    RESCHEDULED = "Rescheduled"
    COMPLETED = "Completed"
    CANCELLED = "Cancelled"


BUSY_STATUSES = (
    AppointmentStatus.CONFIRMED,
    AppointmentStatus.RESCHEDULED,
    AppointmentStatus.COMPLETED,
)


ALLOWED_TRANSITIONS = {
    AppointmentStatus.REQUESTED: {
        AppointmentStatus.CONFIRMED,
        AppointmentStatus.CANCELLED,
    },
    AppointmentStatus.CONFIRMED: {
        AppointmentStatus.RESCHEDULED,
        AppointmentStatus.COMPLETED,
        AppointmentStatus.CANCELLED,
    },
    AppointmentStatus.RESCHEDULED: {
        AppointmentStatus.CONFIRMED,
        AppointmentStatus.CANCELLED,
    },
    AppointmentStatus.COMPLETED: set(),
    AppointmentStatus.CANCELLED: set(),
}


class WorkingHours(db.Model):
    __tablename__ = "working_hours"
    __table_args__ = (
        db.UniqueConstraint(
            "doctor_id", "weekday", name="uq_working_hours_doctor_weekday"
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    doctor_id = db.Column(
        db.Integer, db.ForeignKey("doctors.user_id"), nullable=False, index=True
    )
    weekday = db.Column(db.SmallInteger, nullable=False)
    start_time = db.Column(db.Time, nullable=False)
    end_time = db.Column(db.Time, nullable=False)

    doctor = db.relationship(
        "Doctor",
        backref=db.backref(
            "working_hours",
            cascade="all, delete-orphan",
            order_by="WorkingHours.weekday",
        ),
    )

    def contains_slot(self, start, end):
        if (
            start >= end
            or end.date() != start.date()
            or start.weekday() != self.weekday
        ):
            return False
        return self.start_time <= start.time() and end.time() <= self.end_time


class Appointment(db.Model):
    __tablename__ = "appointments"
    __table_args__ = (
        db.Index("ix_appointments_doctor_scheduled", "doctor_id", "scheduled_at"),
    )

    id = db.Column("appointment_id", db.Integer, primary_key=True)
    patient_id = db.Column(
        db.Integer, db.ForeignKey("users.id"), nullable=False, index=True
    )
    doctor_id = db.Column(db.Integer, db.ForeignKey("doctors.user_id"), nullable=False)
    admin_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)

    requested_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    scheduled_at = db.Column(db.DateTime, nullable=True)
    duration_minutes = db.Column(db.Integer, nullable=True)
    status = db.Column(
        db.String(20), nullable=False, default=AppointmentStatus.REQUESTED, index=True
    )
    reason = db.Column(db.String(500), nullable=True)
    updated_at = db.Column(
        db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    patient = db.relationship(
        "User",
        foreign_keys=[patient_id],
        backref=db.backref(
            "patient_appointments", order_by="Appointment.requested_at.desc()"
        ),
    )
    doctor = db.relationship(
        "Doctor", foreign_keys=[doctor_id], backref=db.backref("appointments")
    )
    admin = db.relationship("User", foreign_keys=[admin_id])

    @property
    def effective_duration_minutes(self):
        if self.duration_minutes:
            return self.duration_minutes
        return self.doctor.consultation_minutes if self.doctor else 30

    @property
    def end_at(self):
        if self.scheduled_at is None:
            return None
        return self.scheduled_at + timedelta(minutes=self.effective_duration_minutes)

    def blocks_slot(self):
        return self.scheduled_at is not None and self.status in BUSY_STATUSES

    def overlaps_interval(self, start, end):
        return self.blocks_slot() and start < self.end_at and self.scheduled_at < end

    def overlaps(self, other):
        if other is None or not other.blocks_slot() or other.end_at is None:
            return False
        return self.overlaps_interval(other.scheduled_at, other.end_at)

    def can_transition_to(self, new_status):
        return new_status in ALLOWED_TRANSITIONS.get(self.status, set())

    def transition_to(self, new_status):
        if not self.can_transition_to(new_status):
            raise IllegalTransition(
                f"Cannot move appointment from {self.status} to {new_status}."
            )
        self.status = new_status

    def confirm(self, scheduled_at, admin_id, duration_minutes):
        self.transition_to(AppointmentStatus.CONFIRMED)
        self.scheduled_at = scheduled_at
        self.admin_id = admin_id
        self.duration_minutes = duration_minutes

    def mark_completed(self):
        self.transition_to(AppointmentStatus.COMPLETED)

    def cancel(self):
        self.transition_to(AppointmentStatus.CANCELLED)

    def reschedule(self, scheduled_at, admin_id, duration_minutes):
        if self.status == AppointmentStatus.CONFIRMED:
            self.transition_to(AppointmentStatus.RESCHEDULED)
        self.transition_to(AppointmentStatus.CONFIRMED)
        self.scheduled_at = scheduled_at
        self.admin_id = admin_id
        self.duration_minutes = duration_minutes


class Notification(db.Model):
    __tablename__ = "notifications"

    TITLE_MAX_LENGTH = 120
    BODY_MAX_LENGTH = 255

    @classmethod
    def build(cls, user_id, title, body):
        """Build a notification that always fits the database columns."""
        return cls(
            user_id=user_id,
            title=str(title)[: cls.TITLE_MAX_LENGTH],
            body=str(body)[: cls.BODY_MAX_LENGTH],
        )

    id = db.Column("notification_id", db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id"), nullable=False, index=True
    )
    title = db.Column(db.String(TITLE_MAX_LENGTH), nullable=False)
    body = db.Column(db.String(BODY_MAX_LENGTH), nullable=False)
    is_read = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    user = db.relationship(
        "User",
        foreign_keys=[user_id],
        backref=db.backref("notifications", order_by="Notification.created_at.desc()"),
    )

    def mark_read(self):
        self.is_read = True
