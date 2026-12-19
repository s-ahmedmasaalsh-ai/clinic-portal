from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from src.exceptions import Conflict, InvalidCredentials, ValidationError
from src.controllers.forms.auth_forms import LoginForm, LogoutForm, RegisterForm
from src.models.services.auth_service import AuthService


auth_bp = Blueprint(
    "auth",
    __name__,
    url_prefix="/auth",
)


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    """
    تسجيل حساب مريض فقط.

    لا نستقبل role من المستخدم؛ الخدمة تحدده patient.
    """
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    form = RegisterForm() #creet model reg

    if form.validate_on_submit():
        try:
            AuthService().register_patient(
                name=form.name.data,
                email=form.email.data,
                password=form.password.data,
                phone=form.phone.data,
                date_of_birth=form.date_of_birth.data,
            )
        except (Conflict, ValidationError) as error:
            flash(str(error), "error")
            return render_template(
                "auth/register.html",
                form=form,
            ), 422

        flash("Account created. Please log in.", "success")
        return redirect(url_for("auth.login"))

    return render_template("auth/register.html", form=form)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated and request.method == "GET":
        return redirect(url_for("dashboard"))

    form = LoginForm()

    if form.validate_on_submit():
        try:
            user = AuthService().authenticate(
                email=form.email.data,
                password=form.password.data,
                ip_address=request.remote_addr,
            )
        except InvalidCredentials:
            flash("Invalid credentials or account unavailable.", "error")
            return render_template(
                "auth/login.html",
                form=form,
            ), 401

        login_user(user)

        # Dashboard مؤقت. بعد دمج موديولات التيم،
        # وجّهوا كل دور للـ endpoint الفعلي الخاص به.
        return redirect(url_for("dashboard"))

    return render_template("auth/login.html", form=form)


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    form = LogoutForm()

    if not form.validate_on_submit():
        return "Invalid request", 400

    logout_user()
    flash("You have logged out.", "success")
    return redirect(url_for("auth.login"))
