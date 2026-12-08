from __future__ import annotations

import csv
import io

from flask import Blueprint, Response, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from mock_app.v2.extensions import db
from mock_app.v2.forms import ChangePasswordForm, ProfileForm
from mock_app.v2.models import Order, Product, WishlistItem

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


@account_bp.route("/change-password", methods=["GET", "POST"])
@login_required
def change_password():
    _require_customer()
    form = ChangePasswordForm()
    if form.validate_on_submit():
        if not current_user.check_password(form.current_password.data):
            flash("Current password is incorrect.", "danger")
        else:
            current_user.set_password(form.new_password.data)
            db.session.commit()
            flash("Password changed successfully.", "success")
            return redirect(url_for("account.profile"))
    return render_template("account/change_password.html", form=form)


def _customer_orders() -> list[Order]:
    """The signed-in customer's orders, newest first — ONE query for the
    history table and its CSV export, so the two cannot drift apart.  ``id``
    breaks a tie between orders placed in the same instant."""
    return (
        Order.query.filter_by(user_id=current_user.id)
        .order_by(Order.created_at.desc(), Order.id.desc())
        .all()
    )


@account_bp.route("/orders")
@login_required
def orders():
    _require_customer()
    user_orders = _customer_orders()
    return render_template("account/orders.html", orders=user_orders)


@account_bp.route("/orders/export.csv")
@login_required
def orders_export():
    """The signed-in customer's order history as a CSV attachment — the same
    rows, columns and order (newest first) the orders table renders, with
    Total as a plain number (``12.50``, where the table shows ``$12.50``)."""
    _require_customer()
    user_orders = _customer_orders()
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["Order #", "Date", "Items", "Total", "Status"])
    for order in user_orders:
        writer.writerow([
            order.order_number,
            order.created_at.strftime("%Y-%m-%d"),
            order.item_count,
            f"{order.total:.2f}",
            order.status,
        ])
    return Response(
        buffer.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=orders.csv"},
    )


@account_bp.route("/orders/<int:order_id>")
@login_required
def order_detail(order_id: int):
    _require_customer()
    order = Order.query.get_or_404(order_id)
    if order.user_id != current_user.id:
        abort(403)
    return render_template("account/order_detail.html", order=order)


@account_bp.route("/wishlist")
@login_required
def wishlist():
    _require_customer()
    items = (
        WishlistItem.query.filter_by(user_id=current_user.id)
        .order_by(WishlistItem.created_at.desc())
        .all()
    )
    return render_template("account/wishlist.html", items=items)


@account_bp.route("/wishlist/add/<int:product_id>", methods=["POST"])
@login_required
def wishlist_add(product_id: int):
    _require_customer()
    product = Product.query.get_or_404(product_id)
    existing = WishlistItem.query.filter_by(
        user_id=current_user.id, product_id=product.id
    ).first()
    if existing is None:
        db.session.add(WishlistItem(user_id=current_user.id, product_id=product.id))
        db.session.commit()
        flash(f"Added {product.name} to your wishlist.", "success")
    return redirect(request.referrer or url_for("shop.product_detail", product_id=product.id))


@account_bp.route("/wishlist/remove/<int:product_id>", methods=["POST"])
@login_required
def wishlist_remove(product_id: int):
    _require_customer()
    item = WishlistItem.query.filter_by(
        user_id=current_user.id, product_id=product_id
    ).first()
    if item is not None:
        db.session.delete(item)
        db.session.commit()
        flash("Removed from wishlist.", "info")
    return redirect(request.referrer or url_for("account.wishlist"))
