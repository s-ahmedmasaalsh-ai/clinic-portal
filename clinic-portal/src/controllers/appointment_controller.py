from datetime import date, datetime, time, timedelta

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

from src.exceptions import Conflict, NotFound, ValidationError
from src.controllers.forms.appointment_forms import(
    AppointmentRequestForm,
    CancelAppointmentForm,
    NotificationReadForm,
    RescheduleAppointmentForm,
    ScheduleAppointmentForm,
)
from src.models.entities.user import ROLE_ADMIN, ROLE_DOCTOR, ROLE_PATIENT
from src.models.services.access_guard import require_role
from src.models.services.scheduling_service import SchedulingService
appointment_bp = Blueprint("appointment", __name__)


@appointment_bp.after_request
def no_store(response):
    response.headers["Cache-Control"] = "no-store"
    return response


def _int_arg(value):
    try:
        number = int(value)
        return number if number > 0 else None
    except (TypeError, ValueError):
        return None


def _date_arg(value, default=None):
    if not value:
        return default or date.today()
    try:
        return date.fromisoformat(value)
    except ValueError:
        abort(400)


def _render_booking(form, specialty_id=None, error=None, status=200):
    directory = SchedulingService().get_directory(specialty_id)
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


def _follow_up_rows(items):
    rows = []
    for item in items:
        appt = getattr(item, "appointment", None)
        patient = getattr(appt, "patient", None)
        doctor_user = getattr(getattr(appt, "doctor", None), "user", None)
        rows.append(
            {
                "appointment_id": item.appointment_id,
                "interval_days": getattr(item, "interval_days", None),
                "status": item.status,
                "patient_name": getattr(patient, "name", None),
                "doctor_name": getattr(doctor_user, "name", None),
            }
        )
    return rows


def _admin_schedule_url(appt):
    params = {"doctor_id": appt.doctor_id}
    if appt.scheduled_at is not None:
        params["date"] = appt.scheduled_at.date().isoformat()
    return url_for("appointment.admin_schedule", **params)


def _render_admin_schedule(form=None, error=None, status=200, fr8_error=None):
    service = SchedulingService()
    pending = service.get_pending_requests()
    scheduled = service.get_scheduled_appointments()
    doctors = service.get_doctors()

    request_id = (
        form.request_id.data if form else _int_arg(request.args.get("request_id"))
    )
    selected = next((a for a in pending if a.id == request_id), None)

    doctor_id = (
        selected.doctor_id if selected else _int_arg(request.args.get("doctor_id"))
    )
    if doctor_id is None:
        doctor_id = (
            pending[0].doctor_id
            if pending
            else (doctors[0].user_id if doctors else None)
        )

    day = _date_arg(request.args.get("date"), default=date.today() + timedelta(days=1))
    day_view = service.get_doctor_day_view(doctor_id, day) if doctor_id else None

    if form is None:
        first_slot = (
            day_view["available_slots"][0]
            if day_view and day_view["available_slots"]
            else datetime.combine(day, time(9))
        )
        form = ScheduleAppointmentForm(
            data={
                "request_id": selected.id if selected else "",
                "scheduled_at": first_slot,
            }
        )

    return (
        render_template(
            "admin/calendar.html",
            pending_requests=pending,
            scheduled_appointments=scheduled,
            selected_request=selected,
            follow_ups=_follow_up_rows(service.get_open_follow_ups()),
            doctors=doctors,
            selected_doctor_id=doctor_id,
            selected_day=day,
            day_view=day_view,
            form=form,
            error_message=error,
            fr8_error=fr8_error,
            cancel_form=CancelAppointmentForm(),
            reschedule_form=RescheduleAppointmentForm(),
        ),
        status,
    )


@appointment_bp.get("/appointments/book")
@require_role(ROLE_PATIENT)
def book():
    try:
        return _render_booking(
            AppointmentRequestForm(), _int_arg(request.args.get("specialty_id"))
        )
    except NotFound:
        abort(404)


@appointment_bp.post("/appointments/request")
@require_role(ROLE_PATIENT)
def request_appointment():
    form = AppointmentRequestForm()
    if not form.validate_on_submit():
        return _render_booking(
            form, error="Please correct the form errors.", status=422
        )
    try:
        SchedulingService().create_request(
            patient_id=current_user.id,
            doctor_id=form.doctor_id.data,
            reason=form.reason.data,
        )
    except Conflict as exc:
        return _render_booking(form, error=str(exc), status=409)
    except ValidationError as exc:
        return _render_booking(form, error=str(exc), status=422)
    except NotFound:
        abort(404)
    flash("Appointment request sent. The admin will confirm your time.", "success")
    return redirect(url_for("appointment.patient_appointments"))


@appointment_bp.get("/admin/schedule")
@require_role(ROLE_ADMIN)
def admin_schedule():
    return _render_admin_schedule()


@appointment_bp.post("/appointments/schedule")
@require_role(ROLE_ADMIN)
def schedule():
    form = ScheduleAppointmentForm()
    if not form.validate_on_submit():
        return _render_admin_schedule(form, "Please enter a valid date and time.", 422)
    try:
        appt = SchedulingService().schedule(
            request_id=form.request_id.data,
            scheduled_at=form.scheduled_at.data,
            admin_id=current_user.id,
        )
    except Conflict as exc:
        return _render_admin_schedule(form, str(exc), 409)
    except ValidationError as exc:
        return _render_admin_schedule(form, str(exc), 422)
    except NotFound:
        abort(404)
    flash(f"Appointment #{appt.id} confirmed and both parties notified.", "success")
    return redirect(
        url_for(
            "appointment.admin_schedule",
            doctor_id=appt.doctor_id,
            date=appt.scheduled_at.date().isoformat(),
        )
    )


@appointment_bp.post("/appointments/<int:appointment_id>/cancel")
@require_role(ROLE_ADMIN)
def cancel_appointment(appointment_id):
    if not CancelAppointmentForm().validate_on_submit():
        abort(400)
    try:
        appt = SchedulingService().cancel_appointment(
            appointment_id=appointment_id, admin_id=current_user.id
        )
    except Conflict as exc:
        return _render_admin_schedule(fr8_error=str(exc), status=409)
    except ValidationError as exc:
        return _render_admin_schedule(fr8_error=str(exc), status=422)
    except NotFound:
        abort(404)
    flash(f"Appointment #{appt.id} cancelled and both parties notified.", "success")
    return redirect(_admin_schedule_url(appt))


@appointment_bp.post("/appointments/<int:appointment_id>/reschedule")
@require_role(ROLE_ADMIN)
def reschedule_appointment(appointment_id):
    form = RescheduleAppointmentForm()
    if not form.validate_on_submit():
        return _render_admin_schedule(
            fr8_error="Please enter a valid new date and time.", status=422
        )
    try:
        appt = SchedulingService().reschedule_appointment(
            appointment_id=appointment_id,
            scheduled_at=form.scheduled_at.data,
            admin_id=current_user.id,
        )
    except Conflict as exc:
        return _render_admin_schedule(fr8_error=str(exc), status=409)
    except ValidationError as exc:
        return _render_admin_schedule(fr8_error=str(exc), status=422)
    except NotFound:
        abort(404)
    flash(f"Appointment #{appt.id} moved and both parties notified.", "success")
    return redirect(_admin_schedule_url(appt))


@appointment_bp.get("/appointments/api/slots")
@require_role(ROLE_ADMIN, ROLE_DOCTOR)
def available_slots_api():
    doctor_id = _int_arg(request.args.get("doctor_id"))
    if doctor_id is None:
        abort(400)
    if current_user.role == ROLE_DOCTOR and doctor_id != current_user.id:
        abort(403)
    day = _date_arg(request.args.get("date"))
    try:
        slots = SchedulingService().available_slots(doctor_id, day)
    except NotFound:
        abort(404)
    return jsonify(
        {
            "doctor_id": doctor_id,
            "date": day.isoformat(),
            "slots": [s.strftime("%Y-%m-%dT%H:%M") for s in slots],
        }
    )


@appointment_bp.get("/patient/appointments")
@require_role(ROLE_PATIENT)
def patient_appointments():
    schedule = SchedulingService().get_patient_appointments(current_user.id)
    return render_template("patient/appointments.html", schedule=schedule)


@appointment_bp.get("/doctor/appointments")
@require_role(ROLE_DOCTOR)
def doctor_appointments():
    service = SchedulingService()
    day = _date_arg(request.args.get("date"))
    return render_template(
        "doctor/appointments.html",
        schedule=service.get_doctor_appointments(current_user.id),
        day_view=service.get_doctor_day_view(current_user.id, day),
        selected_day=day,
        clinical_enabled="clinical.consultation" in current_app.view_functions,
    )


@appointment_bp.get("/notifications")
@login_required
def notifications():
    unread_only = request.args.get("filter") == "unread"
    return render_template(
        "notifications/list.html",
        notifications=SchedulingService().list_notifications(
            current_user.id, unread_only=unread_only
        ),
        unread_only=unread_only,
        read_form=NotificationReadForm(),
    )


@appointment_bp.post("/notifications/<int:notification_id>/read")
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


@appointment_bp.post("/notifications/read-all")
@login_required
def mark_all_notifications_read():
    if not NotificationReadForm().validate_on_submit():
        abort(400)
    SchedulingService().mark_all_notifications_read(user_id=current_user.id)
    return redirect(url_for("appointment.notifications"))
