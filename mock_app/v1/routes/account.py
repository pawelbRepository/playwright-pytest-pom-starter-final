from __future__ import annotations

from flask import Blueprint, abort, flash, redirect, render_template, url_for
from flask_login import current_user, login_required

from mock_app.v1.extensions import db
from mock_app.v1.forms import ProfileForm
from mock_app.v1.models import Order

account_bp = Blueprint("account", __name__)


def _require_customer():
    if current_user.is_admin:
        abort(403)


@account_bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    _require_customer()
    form = ProfileForm(obj=current_user)
    if form.validate_on_submit():
        current_user.first_name = form.first_name.data.strip()
        current_user.last_name = form.last_name.data.strip()
        db.session.commit()
        flash("Profile updated.", "success")
        return redirect(url_for("account.profile"))
    return render_template("account/profile.html", form=form)


@account_bp.route("/orders")
@login_required
def orders():
    _require_customer()
    user_orders = (
        Order.query.filter_by(user_id=current_user.id)
        .order_by(Order.created_at.desc())
        .all()
    )
    return render_template("account/orders.html", orders=user_orders)


@account_bp.route("/orders/<int:order_id>")
@login_required
def order_detail(order_id: int):
    _require_customer()
    order = Order.query.get_or_404(order_id)
    if order.user_id != current_user.id:
        abort(403)
    return render_template("account/order_detail.html", order=order)
