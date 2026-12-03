from functools import wraps

from flask import abort, request
from flask_login import current_user, login_required

from src.extensions import db
from src.models.entities.user import ROLE_DOCTOR
from src.models.repositories.user_repository import UserRepository


def _record_access( # تسجيل اي محاولة وصول سواء ناجحة او فاشلة مع ال ip الخاص باليوزر
    *,
    user_id,
    action,
    entity=None,
    entity_id=None,
):
    """
    حفظ حدث أمني.

    هذه الدالة تعمل commit لسجل الأمان، لذلك استخدموها
    قبل البدء في تعديل بيانات العمل داخل نفس الـ session.

    عند تطوير التطبيق بالكامل يمكن فصل جلسة الـ audit أو
    تحديد transaction boundary بشكل أوضح.
    """
    repository = UserRepository()

    repository.add_audit(
        user_id=user_id,
        action=action,
        entity=entity,
        entity_id=entity_id,
        ip_address=request.remote_addr if request else None,
    )

    db.session.commit()


def require_role(*allowed_roles):# كانه حارس امن علي البيدج
    """
    Decorator لحماية أي Flask route حسب الدور.

    مثال:

        @blueprint.route("/admin")
        @require_role("admin")
        def admin_page():
            ...
    """

    def decorator(view_function):
        @wraps(view_function)
        @login_required
        def wrapped(*args, **kwargs):
            if current_user.role not in allowed_roles:
                _record_access(
                    user_id=current_user.id,
                    action="role_access_denied",
                )
                abort(403)

            return view_function(*args, **kwargs)

        return wrapped

    return decorator


class AccessGuard:
    """
    التحقق من صلاحية فتح التاريخ المرضي.

    الشخص الثالث لازم يثبت عقد Appointment:
    - Appointment.doctor_id
    - Appointment.patient_id

    طبقاً لـ NFR1، وجود موعد بين الدكتور والمريض هو شرط الوصول.
    لو التيم قرر اشتراط حالات معينة، لازم يوثق القرار أولاً.
    """

    @staticmethod
    def doctor_can_access_patient(doctor, patient_id: int) -> bool:
        if doctor.role != ROLE_DOCTOR:
            return False

        # الاستيراد هنا مؤجل عشان الشخص الثالث هو اللي هيكتب الملف.
        # بعد تسليمه لازم يكون الاسم والمسار مطابقين للاتفاق.
        from src.models.entities.appointment import Appointment

        statement = db.select(Appointment.id).where(
            Appointment.doctor_id == doctor.id,
            Appointment.patient_id == patient_id,
        ).limit(1)

        return db.session.execute(statement).scalar_one_or_none() is not None

    @staticmethod
    def require_doctor_patient_access(doctor, patient_id: int) -> None:
        """
        يناديها ClinicalService قبل قراءة البيانات الطبية.

        تسجل نجاح أو رفض فتح التاريخ المرضي، وترجع 403 عند الرفض.
        لازم النداء يتم قبل أي تعديلات معلقة في الـ session
        لأن تسجيل الـ audit هنا يعمل commit.
        """
        allowed = AccessGuard.doctor_can_access_patient(
            doctor,
            patient_id,
        )

        _record_access(
            user_id=doctor.id,
            action="patient_history_opened" if allowed else "patient_history_denied",
            entity="patient",
            entity_id=patient_id,
        )

        if not allowed:
            abort(403)
