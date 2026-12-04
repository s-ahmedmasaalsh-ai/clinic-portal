"""
AppointmentController (شخص 3): HTTP فقط — فورم، صلاحية، نداء خدمة واحد، اختيار العرض.

لا توجد هنا أي استعلامات SQL أو قواعد تداخل أو قرارات صلاحية على البيانات.
"""

from datetime import date, datetime, timedelta

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user, login_required

from src.exceptions import (
    AccessDenied,
    Conflict,
    DuplicateRequest,
    NotFound,
    SlotConflict,
    ValidationError,
)
from src.forms.appointment_forms import (
    AppointmentRequestForm,
    NotificationReadForm,
    ScheduleAppointmentForm,
)
from src.models.entities.user import ROLE_ADMIN, ROLE_DOCTOR, ROLE_PATIENT
from src.services.access_guard import require_role
from src.services.scheduling_service import SchedulingService


appointment_bp = Blueprint("appointment", __name__)


def _parse_int(raw):
    try:
        value = int(raw)
        return value if value > 0 else None
    except (TypeError, ValueError):
        return None


def _parse_day(raw, default=None):
    if not raw:
        return default or date.today()
    try:
        return date.fromisoformat(raw)
    except ValueError:
        abort(400)


def _default_schedule_day() -> date:
    tomorrow = date.today() + timedelta(days=1)
    return tomorrow


def _render_booking(form, *, specialty_id=None, error=None, status=200):
    service = SchedulingService()
    if specialty_id is None and form.doctor_id.data:
        doctor = service.appointments.get_active_doctor(form.doctor_id.data)
        specialty_id = doctor.specialty_id if doctor else None
    directory = service.get_directory(specialty_id)
    return (
        render_template(
            "patient/doctor_list.html",
            form=form,
            error_message=error,
            error_doctor_id=form.doctor_id.data if error else None,
            **directory,
        ),
        status,
    )


def _follow_up_rows(follow_ups):
    """يحوّل كيانات الشخص الرابع إلى بيانات عرض آمنة قبل وجود/اختلاف العلاقات."""
    rows = []
    for item in follow_ups:
        appt = getattr(item, "appointment", None)
        patient = getattr(appt, "patient", None)
        doctor = getattr(appt, "doctor", None)
        doctor_user = getattr(doctor, "user", None)
        rows.append({
            "id": getattr(item, "id", None),
            "appointment_id": item.appointment_id,
            "interval_days": getattr(item, "interval_days", None),
            "status": getattr(item, "status", ""),
            "patient_name": getattr(patient, "name", None),
            "doctor_name": getattr(doctor_user, "name", None),
        })
    return rows


def _render_admin_schedule(*, form=None, error=None, status=200, day=None):
    service = SchedulingService()
    pending = service.get_pending_requests()
    selected_id = form.request_id.data if form else _parse_int(
        request.args.get("request_id")
    )
    selected = next((a for a in pending if a.id == selected_id), None)
    doctor_id = (
        (selected.doctor_id if selected else None)
        or _parse_int(request.args.get("doctor_id"))
        or (pending[0].doctor_id if pending else None)
    )
    doctors = service.get_doctors()
    doctor_id = doctor_id or (doctors[0].user_id if doctors else None)
    selected_day = day or _parse_day(
        request.args.get("date"), default=_default_schedule_day()
    )
    day_view = (
        service.get_doctor_day_view(doctor_id, selected_day)
        if doctor_id is not None
        else None
    )
    if form is None:
        initial_dt = datetime.combine(selected_day, datetime.min.time()).replace(
            hour=9, minute=0
        )
        if day_view and day_view["available_slots"]:
            initial_dt = day_view["available_slots"][0]
        form = ScheduleAppointmentForm(
            data={
                "request_id": selected.id if selected else "",
                "scheduled_at": initial_dt,
            }
        )
    return (
        render_template(
            "admin/calendar.html",
            pending_requests=pending,
            selected_request=selected,
            follow_ups=_follow_up_rows(service.get_open_follow_ups()),
            doctors=doctors,
            selected_doctor_id=doctor_id,
            selected_day=selected_day,
            day_view=day_view,
            form=form,
            error_message=error,
        ),
        status,
    )


# ---------- FR4 & FR5: Patient directory and request ----------

@appointment_bp.route("/appointments/book", methods=["GET"])
@require_role(ROLE_PATIENT)
def book():
    specialty_id = _parse_int(request.args.get("specialty_id"))
    try:
        return _render_booking(
            AppointmentRequestForm(), specialty_id=specialty_id
        )
    except NotFound:
        abort(404)


@appointment_bp.route("/appointments/request", methods=["POST"])
@require_role(ROLE_PATIENT)
def request_appointment():
    form = AppointmentRequestForm()
    if not form.validate_on_submit():
        return _render_booking(form, error="Please correct the highlighted fields.", status=422)
    try:
        SchedulingService().create_request(
            patient_id=current_user.id,
            doctor_id=form.doctor_id.data,
            reason=form.reason.data,
        )
    except DuplicateRequest as exc:
        return _render_booking(form, error=str(exc), status=409)
    except ValidationError as exc:
        return _render_booking(form, error=str(exc), status=422)
    except NotFound:
        abort(404)
    flash("Appointment request sent. The admin will confirm your time.", "success")
    return redirect(url_for("appointment.patient_appointments"))


# ---------- FR6 & FR10: Admin queue and calendar ----------

@appointment_bp.route("/admin/schedule", methods=["GET"])
@require_role(ROLE_ADMIN)
def admin_schedule():
    try:
        return _render_admin_schedule()
    except NotFound:
        abort(404)


@appointment_bp.route("/appointments/schedule", methods=["POST"])
@require_role(ROLE_ADMIN)
def schedule():
    form = ScheduleAppointmentForm()
    if not form.validate_on_submit():
        return _render_admin_schedule(form=form, error="Please enter a valid date and time.", status=422)
    try:
        appt = SchedulingService().schedule(
            request_id=form.request_id.data,
            scheduled_at=form.scheduled_at.data,
            admin_id=current_user.id,
        )
    except SlotConflict as exc:
        return _render_admin_schedule(form=form, error=str(exc), status=409)
    except Conflict as exc:
        return _render_admin_schedule(form=form, error=str(exc), status=409)
    except ValidationError as exc:
        return _render_admin_schedule(form=form, error=str(exc), status=422)
    except AccessDenied:
        abort(403)
    except NotFound:
        abort(404)
    flash(f"Appointment #{appt.id} confirmed and both parties notified.", "success")
    return redirect(url_for(
        "appointment.admin_schedule",
        doctor_id=appt.doctor_id,
        date=appt.scheduled_at.date().isoformat(),
    ))


@appointment_bp.route("/appointments/api/slots", methods=["GET"])
@require_role(ROLE_ADMIN, ROLE_DOCTOR)
def available_slots_api():
    doctor_id = _parse_int(request.args.get("doctor_id"))
    if doctor_id is None:
        abort(400)
    if current_user.role == ROLE_DOCTOR and doctor_id != current_user.id:
        abort(403)
    day = _parse_day(request.args.get("date"))
    try:
        slots = SchedulingService().available_slots(doctor_id, day)
    except NotFound:
        abort(404)
    return jsonify({
        "doctor_id": doctor_id,
        "date": day.isoformat(),
        "slots": [slot.isoformat(timespec="minutes") for slot in slots],
    })


# ---------- FR7: Patient and doctor schedules ----------

@appointment_bp.route("/patient/appointments", methods=["GET"])
@require_role(ROLE_PATIENT)
def patient_appointments():
    schedule = SchedulingService().get_patient_appointments(current_user.id)
    return render_template("patient/appointments.html", schedule=schedule)


@appointment_bp.route("/doctor/appointments", methods=["GET"])
@require_role(ROLE_DOCTOR)
def doctor_appointments():
    service = SchedulingService()
    selected_day = _parse_day(request.args.get("date"))
    schedule = service.get_doctor_appointments(current_user.id)
    day_view = service.get_doctor_day_view(current_user.id, selected_day)
    return render_template(
        "doctor/appointments.html",
        schedule=schedule,
        day_view=day_view,
        selected_day=selected_day,
        clinical_enabled="clinical.consultation" in current_app.view_functions,
    )


# ---------- In-app notifications (FR5 / FR6 delivery target) ----------

@appointment_bp.route("/notifications", methods=["GET"])
@login_required
def notifications():
    unread_only = request.args.get("filter") == "unread"
    items = SchedulingService().list_notifications(
        current_user.id, unread_only=unread_only
    )
    return render_template(
        "notifications/list.html",
        notifications=items,
        unread_only=unread_only,
        read_form=NotificationReadForm(),
    )


@appointment_bp.route("/notifications/<int:notification_id>/read", methods=["POST"])
@login_required
def mark_notification_read(notification_id):
    if not NotificationReadForm().validate_on_submit():
        abort(400)
    try:
        SchedulingService().mark_notification_read(
            user_id=current_user.id, notification_id=notification_id
        )
    except NotFound:
        abort(404)
    return redirect(url_for("appointment.notifications"))


@appointment_bp.route("/notifications/read-all", methods=["POST"])
@login_required
def mark_all_notifications_read():
    if not NotificationReadForm().validate_on_submit():
        abort(400)
    SchedulingService().mark_all_notifications_read(user_id=current_user.id)
    return redirect(url_for("appointment.notifications"))
