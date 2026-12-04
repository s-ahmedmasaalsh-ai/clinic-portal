class ApplicationError(Exception):
    """الاستثناء الأساسي للأخطاء المتوقعة في المشروع."""


class AccessDenied(ApplicationError):
    """المستخدم غير مصرح له بتنفيذ العملية."""


class NotFound(ApplicationError):
    """العنصر المطلوب غير موجود."""


class Conflict(ApplicationError):
    """تعارض في البيانات، مثل email مكرر أو موعد متعارض."""


class SlotConflict(Conflict):
    """الفترة المطلوبة تتعارض مع موعد آخر على جدول الدكتور (FR6 / NFR4)."""


class DuplicateRequest(Conflict):
    """يوجد طلب حجز مفتوح بالفعل لنفس المريض مع نفس الدكتور (UC5-E1)."""

    def __init__(
        self,
        message: str = "An open request with this doctor already exists.",
        *,
        existing_id: int | None = None,
    ):
        super().__init__(message)
        self.existing_id = existing_id


class IllegalTransition(Conflict):
    """انتقال غير مسموح به في دورة حياة الموعد (SRS 3.5)."""


class ValidationError(ApplicationError):
    """البيانات المدخلة غير صالحة."""


class InvalidCredentials(ApplicationError):
    """بيانات الدخول غير صحيحة أو الحساب غير متاح."""
