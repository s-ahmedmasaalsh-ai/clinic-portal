"""
Scheduling aggregate (FR4–FR7): WorkingHours, Appointment, Notification.

يمثل هذا الملف المخطط في SDD Figure 4.8 وFigure 4.14.
قواعد الكائن الواحد (حساب نهاية الموعد، التداخل، وآلة الحالات) موجودة هنا،
بينما القواعد العابرة للكيانات (ساعات العمل + قفل الجدولة) في SchedulingService.
"""

from datetime import datetime, timedelta
from enum import Enum

from src.exceptions import IllegalTransition
from src.extensions import db


DEFAULT_CONSULTATION_MINUTES = 30
MAX_CONSULTATION_MINUTES = 8 * 60


class AppointmentStatus(str, Enum):
    """قيم حالة الموعد كما في SRS 3.5 (Request lifecycle)."""

    REQUESTED = "Requested"
    CONFIRMED = "Confirmed"
    RESCHEDULED = "Rescheduled"
    COMPLETED = "Completed"
    CANCELLED = "Cancelled"


# الحالات التي تحجز فترة زمنية فعلية على جدول الدكتور.
# الموعد الملغي لا يمنع حجز مكانه، والطلب المبدئي ليس له وقت بعد.
SLOT_BLOCKING_STATUSES = (
    AppointmentStatus.CONFIRMED.value,
    AppointmentStatus.RESCHEDULED.value,
    AppointmentStatus.COMPLETED.value,
)

# الانتقالات المسموحة في دورة حياة الموعد (SRS 3.5).
ALLOWED_TRANSITIONS = {
    AppointmentStatus.REQUESTED.value: {
        AppointmentStatus.CONFIRMED.value,
        AppointmentStatus.CANCELLED.value,
    },
    AppointmentStatus.CONFIRMED.value: {
        AppointmentStatus.RESCHEDULED.value,
        AppointmentStatus.COMPLETED.value,
        AppointmentStatus.CANCELLED.value,
    },
    AppointmentStatus.RESCHEDULED.value: {
        AppointmentStatus.CONFIRMED.value,
        AppointmentStatus.CANCELLED.value,
    },
    AppointmentStatus.COMPLETED.value: set(),
    AppointmentStatus.CANCELLED.value: set(),
}


class WorkingHours(db.Model):
    """
    فترة الدوام الأسبوعية للدكتور.

    weekday يتبع Python date.weekday(): الاثنين = 0 ... الأحد = 6.
    """

    __tablename__ = "working_hours"
    __table_args__ = (
        db.UniqueConstraint(
            "doctor_id",
            "weekday",
            name="uq_working_hours_doctor_weekday",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)

    doctor_id = db.Column(
        db.Integer,
        db.ForeignKey("doctors.user_id"),
        nullable=False,
        index=True,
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

    def contains_slot(self, slot_start: datetime, slot_end: datetime) -> bool:
        """True فقط لو الفترة كاملة داخل الدوام وفي نفس اليوم."""
        if slot_start >= slot_end or slot_end.date() != slot_start.date():
            return False
        if slot_start.weekday() != self.weekday:
            return False
        return (
            self.start_time <= slot_start.time()
            and slot_end.time() <= self.end_time
        )


class Appointment(db.Model):
    """
    طلب الحجز / الموعد المحجوز.

    ملاحظة تكامل: العمود الفيزيائي اسمه appointment_id كما في الـ ER diagram،
    والخاصية في بايثون اسمها id لتتوافق مع AccessGuard وBaseRepository
    اللذين كتبهما الشخص الثاني.
    """

    __tablename__ = "appointments"
    __table_args__ = (
        db.Index(
            "ix_appointments_doctor_scheduled",
            "doctor_id",
            "scheduled_at",
        ),
    )

    id = db.Column("appointment_id", db.Integer, primary_key=True)

    patient_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False,
        index=True,
    )

    doctor_id = db.Column(
        db.Integer,
        db.ForeignKey("doctors.user_id"),
        nullable=False,
    )

    # الأدمن الذي وضع الموعد على الجدول؛ يظل فارغاً في حالة Requested.
    admin_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=True,
    )

    requested_at = db.Column(
        db.DateTime,
        nullable=False,
        default=datetime.utcnow,
    )

    scheduled_at = db.Column(db.DateTime, nullable=True)

    # لقطة من مدة الكشف وقت الجدولة حتى لا تتأثر الحجوزات القديمة لو تغيرت لاحقاً.
    duration_minutes = db.Column(db.Integer, nullable=True)

    status = db.Column(
        db.String(20),
        nullable=False,
        default=AppointmentStatus.REQUESTED.value,
        index=True,
    )

    reason = db.Column(db.String(500), nullable=True)

    updated_at = db.Column(
        db.DateTime,
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )

    patient = db.relationship(
        "User",
        foreign_keys=[patient_id],
        backref=db.backref(
            "patient_appointments",
            order_by="Appointment.requested_at.desc()",
        ),
    )

    doctor = db.relationship(
        "Doctor",
        foreign_keys=[doctor_id],
        backref=db.backref("appointments"),
    )

    admin = db.relationship("User", foreign_keys=[admin_id])

    @property
    def effective_duration_minutes(self) -> int:
        if self.duration_minutes:
            return self.duration_minutes
        if self.doctor is not None and self.doctor.consultation_minutes:
            return self.doctor.consultation_minutes
        return DEFAULT_CONSULTATION_MINUTES

    @property
    def end_at(self) -> datetime | None:
        """نهاية الموعد (النهاية غير مشمولة: 10:00–10:30 لا تتعارض مع 10:30–11:00)."""
        if self.scheduled_at is None:
            return None
        return self.scheduled_at + timedelta(
            minutes=self.effective_duration_minutes
        )

    def blocks_slot(self) -> bool:
        return (
            self.scheduled_at is not None
            and self.status in SLOT_BLOCKING_STATUSES
        )

    def overlaps_interval(self, start: datetime, end: datetime) -> bool:
        """فحص التداخل بنصف الفترة المفتوحة [start, end)."""
        if not self.blocks_slot():
            return False
        return start < self.end_at and self.scheduled_at < end

    def overlaps(self, other: "Appointment") -> bool:
        """الدالة المنصوص عليها في Figure 4.8: Appointment.overlaps(other)."""
        if other is None or other.end_at is None:
            return False
        return self.overlaps_interval(other.scheduled_at, other.end_at)

    def can_transition_to(self, new_status: AppointmentStatus | str) -> bool:
        target = (
            new_status.value
            if isinstance(new_status, AppointmentStatus)
            else new_status
        )
        return target in ALLOWED_TRANSITIONS.get(self.status, set())

    def transition_to(self, new_status: AppointmentStatus | str) -> None:
        target = (
            new_status.value
            if isinstance(new_status, AppointmentStatus)
            else new_status
        )
        if not self.can_transition_to(target):
            raise IllegalTransition(
                f"Cannot move appointment from {self.status} to {target}."
            )
        self.status = target

    def confirm(
        self,
        *,
        scheduled_at: datetime,
        admin_id: int,
        duration_minutes: int,
    ) -> None:
        self.transition_to(AppointmentStatus.CONFIRMED)
        self.scheduled_at = scheduled_at
        self.admin_id = admin_id
        self.duration_minutes = duration_minutes

    def mark_completed(self) -> None:
        """يناديها ClinicalService (شخص 4) بعد حفظ تقرير الزيارة (FR9)."""
        self.transition_to(AppointmentStatus.COMPLETED)

    def cancel(self) -> None:
        self.transition_to(AppointmentStatus.CANCELLED)


class Notification(db.Model):
    """إشعار داخلي محفوظ في قاعدة البيانات بدلاً من خدمة خارجية."""

    __tablename__ = "notifications"

    id = db.Column("notification_id", db.Integer, primary_key=True)

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False,
        index=True,
    )

    title = db.Column(db.String(120), nullable=False)
    body = db.Column(db.String(255), nullable=False)

    is_read = db.Column(
        db.Boolean,
        nullable=False,
        default=False,
    )

    created_at = db.Column(
        db.DateTime,
        nullable=False,
        default=datetime.utcnow,
    )

    user = db.relationship(
        "User",
        foreign_keys=[user_id],
        backref=db.backref(
            "notifications",
            order_by="Notification.created_at.desc()",
        ),
    )

    def mark_read(self) -> None:
        self.is_read = True
