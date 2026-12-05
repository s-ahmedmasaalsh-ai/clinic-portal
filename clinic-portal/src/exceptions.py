class ApplicationError(Exception):
    """الاستثناء الأساسي للأخطاء المتوقعة في المشروع."""


class AccessDenied(ApplicationError):
    """المستخدم غير مصرح له بتنفيذ العملية."""


class NotFound(ApplicationError):
    """العنصر المطلوب غير موجود."""


class Conflict(ApplicationError):
    """تعارض في البيانات، مثل email مكرر أو موعد متعارض."""


class SlotConflict(Conflict):
    pass


class DuplicateRequest(Conflict):
    def __init__(
        self,
        message="An open request with this doctor already exists.",
        existing_id=None,
    ):
        super().__init__(message)
        self.existing_id = existing_id


class IllegalTransition(Conflict):
    pass


class ValidationError(ApplicationError):
    """البيانات المدخلة غير صالحة."""


class InvalidCredentials(ApplicationError):
    """بيانات الدخول غير صحيحة أو الحساب غير متاح."""
  
