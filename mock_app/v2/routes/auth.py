from __future__ import annotations

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from mock_app.v2.extensions import db
from mock_app.v2.forms import LoginForm, RegisterForm
from mock_app.v2.models import ROLE_ADMIN, ROLE_CUSTOMER, Cart, User

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("shop.catalog"))
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data.lower().strip()).first()
        if user is None or not user.check_password(form.password.data):
            flash("Invalid email or password.", "danger")
        elif user.is_blocked:
            flash("This account has been blocked. Contact support.", "danger")
        elif user.role != ROLE_CUSTOMER:
            flash("This sign-in is for customers only. Admins use /admin/login.", "warning")
        else:
            login_user(user, remember=form.remember.data)
            next_url = request.args.get("next") or url_for("shop.catalog")
            return redirect(next_url)
    return render_template("auth/login.html", form=form)


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("shop.catalog"))
    form = RegisterForm()
    if form.validate_on_submit():
        email = form.email.data.lower().strip()
        if User.query.filter_by(email=email).first() is not None:
            flash("An account with this email already exists.", "danger")
        else:
            user = User(
                email=email,
                first_name=form.first_name.data.strip(),
                last_name=form.last_name.data.strip(),
                role=ROLE_CUSTOMER,
            )
            user.set_password(form.password.data)
            db.session.add(user)
            db.session.flush()
            db.session.add(Cart(user_id=user.id))
            db.session.commit()
            login_user(user)
            flash("Welcome to ShopMock! Your account has been created.", "success")
            return redirect(url_for("shop.catalog"))
    return render_template("auth/register.html", form=form)


@auth_bp.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if current_user.is_authenticated and current_user.is_admin:
        return redirect(url_for("admin.dashboard"))
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data.lower().strip()).first()
        if user is None or not user.check_password(form.password.data):
            flash("Invalid email or password.", "danger")
        elif user.role != ROLE_ADMIN:
            flash("This account does not have admin privileges.", "danger")
        else:
            login_user(user, remember=form.remember.data)
            return redirect(url_for("admin.dashboard"))
    return render_template("auth/admin_login.html", form=form)


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    was_admin = current_user.is_admin
    logout_user()
    flash("You have been signed out.", "info")
    return redirect(url_for("auth.admin_login" if was_admin else "auth.login"))
