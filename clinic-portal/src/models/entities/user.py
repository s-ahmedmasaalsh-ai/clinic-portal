from datetime import datetime

import bcrypt
from flask_login import UserMixin

from src.extensions import db


# نحفظ القيم كـ strings واضحة في قاعدة البيانات.
ROLE_PATIENT = "patient"
ROLE_DOCTOR = "doctor"
ROLE_ADMIN = "admin"
ROLE_PHARMACIST = "pharmacist"
ROLE_LAB_TECHNICIAN = "lab_technician"
ROLE_EQUIPMENT_MANAGER = "equipment_manager"

ALL_ROLES = {
    ROLE_PATIENT,
    ROLE_DOCTOR,
    ROLE_ADMIN,
    ROLE_PHARMACIST,
    ROLE_LAB_TECHNICIAN,
    ROLE_EQUIPMENT_MANAGER,
}


class User(UserMixin, db.Model): #: إضافة جاهزة من مكتبة Flask-Login
    """
    حساب المستخدم الأساسي.

    التصميم يمثل الأدوار كأنواع مستخدمين.
    هنا بنخزنهم في جدول users واحد مع عمود role،
    والدكتور له بيانات إضافية في جدول doctors.=
    """

    __tablename__ = "users" #تحدد اسم الجدول الفعلي داخل قاعدة البيانات ليكون users

    id = db.Column(db.Integer, primary_key=True) #الid لكل يوزر زي مفتاح لوصول ليه

    name = db.Column(db.String(120), nullable=False)#اسم المستخدم  120 حرفاً، و nullable=False مينفعش يبقي فاضي

    email = db.Column(
        db.String(160),
        nullable=False,#لازم يتملي
        unique=True,#يمنع تسجيل حسابين بنفس الإيميل
        index=True,#يعمل index عشان وقت السيرش
    )

    password_hash = db.Column(db.String(255), nullable=False)#يخزن كلمة المرور مشفرة

    role = db.Column(db.String(32), nullable=False)

    account_status = db.Column(
        db.String(20),
        nullable=False,
        default="active",
    )

    # حقول إضافية نحتاجها لتنفيذ قفل الحساب الموجود في SDD.
    failed_login_attempts = db.Column(
        db.Integer,
        nullable=False,
        default=0,
    )

    locked_until = db.Column(db.DateTime, nullable=True)# to user secuirity from gess

    # بيانات إضافية للمريض مطلوبة في use case التسجيل.
    phone = db.Column(db.String(30), nullable=True)
    date_of_birth = db.Column(db.Date, nullable=True)

    created_at = db.Column(  #يسجل تاريخ ووقت إنشاء الحساب تلقائياً بتوقيت غرينتش
        db.DateTime,
        nullable=False,
        default=datetime.utcnow,
    )

    # علاقة اختيارية: لو المستخدم دكتور يكون له صف في doctors.
    doctor_profile = db.relationship(    #يربط جدول users بجدول آخر اسمه doctors
        "Doctor",
        back_populates="user",
        uselist=False,  #1:1
    )

    @property
    def is_active(self):
        """
        Flask-Login يستخدم الخاصية دي لمنع دخول الحسابات غير النشطة.

        القفل المؤقت له فحص منفصل في AuthService.
        """
        return self.account_status == "active"

    def set_password(self, raw_password: str) -> None:
        """تحويل كلمة المرور إلى bcrypt hash قبل التخزين."""
        password_bytes = raw_password.encode("utf-8")

        # bcrypt يقبل حتى 72 بايت؛ الفورم والخدمة يتحققان قبل الاستدعاء.
        hashed = bcrypt.hashpw(password_bytes, bcrypt.gensalt())

        self.password_hash = hashed.decode("utf-8")

    def check_password(self, raw_password: str) -> bool:
        """مقارنة كلمة المرور مع الـ hash بدون تخزين النص الأصلي."""
        try:
            return bcrypt.checkpw(
                raw_password.encode("utf-8"),
                self.password_hash.encode("utf-8"),
            )
        except (ValueError, TypeError):
            return False


class Specialty(db.Model):
    """التخصصات المتاحة في العيادة."""

    __tablename__ = "specialties"

    id = db.Column(db.Integer, primary_key=True)

    name = db.Column(
        db.String(80),
        nullable=False,
        unique=True,
    )

    is_active = db.Column(
        db.Boolean,
        nullable=False,
        default=True,
    )

    doctors = db.relationship( # 1:...many
        "Doctor",
        back_populates="specialty",
    )


class Doctor(db.Model):
    """
    البيانات المهنية الإضافية للدكتور.

    user_id هو نفسه ID حساب المستخدم من جدول users.
    """

    __tablename__ = "doctors"
    __table_args__ = (
        db.CheckConstraint(
            "consultation_minutes > 0", name="ck_doctor_consultation_minutes"
        ),
    )

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        primary_key=True, # رقم لدكتور ف ليوزر نفس رقم حسابه ف الجدول
    )

    specialty_id = db.Column(
        db.Integer,
        db.ForeignKey("specialties.id"),
        nullable=False,
    )

    bio = db.Column(db.Text, nullable=True)

    clinic_room = db.Column(db.String(20), nullable=True)

    consultation_minutes = db.Column(
        db.Integer,
        nullable=False,
        default=30, # قيمة افتراضية مدة الكشف يكون 30 دقيقة
    )

    user = db.relationship(
        "User",
        back_populates="doctor_profile",
    )

    specialty = db.relationship(
        "Specialty",
        back_populates="doctors",
    )


    def available_slots(self, day, *, now=None):
        from datetime import datetime, time, timedelta

        # Defensive validation is required here as well as in schedule():
        # a negative duration would otherwise move the cursor backwards forever.
        from src.models.entities.appointment import MAX_SLOT_MINUTES

        duration = self.consultation_minutes
        if duration is None:
            duration = 30
        if type(duration) is not int or not 1 <= duration <= MAX_SLOT_MINUTES:
            return []
        shifts = [
            shift for shift in self.working_hours
            if shift.weekday == day.weekday()
        ]
        if not shifts:
            return []

        blocking = [
            appt for appt in self.appointments
            if appt.blocks_slot() and appt.scheduled_at.date() == day
        ]
        slots = []
        for shift in shifts:
            cursor = datetime.combine(day, shift.start_time)
            shift_end = datetime.combine(day, shift.end_time)
            while cursor + timedelta(minutes=duration) <= shift_end:
                slot_end = cursor + timedelta(minutes=duration)
                in_future = now is None or cursor >= now
                if in_future and not any(
                    appt.overlaps_interval(cursor, slot_end)
                    for appt in blocking
                ):
                    slots.append(cursor)
                cursor += timedelta(minutes=duration)
        return slots


class AuditLog(db.Model):    # نفس فكرة الكاميرا حرفياا بيسجل كل حاجة مهمة بتحصل
    """
    سجل عمليات الأمان.

    لا نخزن كلمة المرور أو بيانات طبية داخل السجل.
    """

    __tablename__ = "audit_log"

    id = db.Column(db.Integer, primary_key=True)

    # ممكن تكون None عند فشل الدخول بإيميل غير موجود.
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=True,
    )

    action = db.Column(db.String(60), nullable=False)

    entity = db.Column(db.String(40), nullable=True)

    entity_id = db.Column(db.Integer, nullable=True)

    ip_address = db.Column(db.String(45), nullable=True)

    created_at = db.Column(
        db.DateTime,
        nullable=False,
        default=datetime.utcnow,
    )
