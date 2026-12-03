class ApplicationError(Exception):
    """الاستثناء الأساسي للأخطاء المتوقعة في المشروع."""


class AccessDenied(ApplicationError):
    """المستخدم غير مصرح له بتنفيذ العملية."""


class NotFound(ApplicationError):
    """العنصر المطلوب غير موجود."""


class Conflict(ApplicationError):
    """تعارض في البيانات، مثل email مكرر أو موعد متعارض."""


class ValidationError(ApplicationError):
    """البيانات المدخلة غير صالحة."""


class InvalidCredentials(ApplicationError):
    """بيانات الدخول غير صحيحة أو الحساب غير متاح."""
  
