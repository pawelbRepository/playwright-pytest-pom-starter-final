from __future__ import annotations

from functools import wraps

from flask import Blueprint, abort, flash, redirect, render_template, url_for
from flask_login import current_user, login_required

from mock_app.v1.extensions import db
from mock_app.v1.forms import ProductForm
from mock_app.v1.models import Order, Product, User

admin_bp = Blueprint("admin", __name__)


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapper(*args, **kwargs):
        if not current_user.is_admin:
            abort(403)
        return view(*args, **kwargs)

    return wrapper


@admin_bp.route("/")
@admin_required
def dashboard():
    stats = {
        "products": Product.query.count(),
        "active_products": Product.query.filter_by(is_active=True).count(),
        "orders": Order.query.count(),
        "customers": User.query.filter_by(role="CUSTOMER").count(),
    }
    recent_orders = Order.query.order_by(Order.created_at.desc()).limit(5).all()
    return render_template("admin/dashboard.html", stats=stats, recent_orders=recent_orders)


@admin_bp.route("/products")
@admin_required
def products():
    items = Product.query.order_by(Product.created_at.desc()).all()
    return render_template("admin/products.html", products=items)


@admin_bp.route("/products/new", methods=["GET", "POST"])
@admin_required
def product_new():
    form = ProductForm()
    if form.validate_on_submit():
        if Product.query.filter_by(sku=form.sku.data.strip()).first() is not None:
            flash("A product with this SKU already exists.", "danger")
        else:
            product = Product(
                sku=form.sku.data.strip(),
                name=form.name.data.strip(),
                description=(form.description.data or "").strip(),
                price=form.price.data,
                stock=form.stock.data,
                is_active=form.is_active.data,
                image_filename="placeholder.svg",
            )
            db.session.add(product)
            db.session.commit()
            flash(f"Product '{product.name}' created.", "success")
            return redirect(url_for("admin.products"))
    return render_template("admin/product_form.html", form=form, product=None, mode="new")


@admin_bp.route("/products/<int:product_id>/edit", methods=["GET", "POST"])
@admin_required
def product_edit(product_id: int):
    product = Product.query.get_or_404(product_id)
    form = ProductForm(obj=product)
    if form.validate_on_submit():
        existing = Product.query.filter_by(sku=form.sku.data.strip()).first()
        if existing is not None and existing.id != product.id:
            flash("Another product already uses this SKU.", "danger")
        else:
            product.sku = form.sku.data.strip()
            product.name = form.name.data.strip()
            product.description = (form.description.data or "").strip()
            product.price = form.price.data
            product.stock = form.stock.data
            product.is_active = form.is_active.data
            db.session.commit()
            flash(f"Product '{product.name}' updated.", "success")
            return redirect(url_for("admin.products"))
    return render_template("admin/product_form.html", form=form, product=product, mode="edit")


@admin_bp.route("/products/<int:product_id>/delete", methods=["POST"])
@admin_required
def product_delete(product_id: int):
    product = Product.query.get_or_404(product_id)
    name = product.name
    db.session.delete(product)
    db.session.commit()
    flash(f"Product '{name}' deleted.", "info")
    return redirect(url_for("admin.products"))


@admin_bp.route("/orders")
@admin_required
def orders():
    items = Order.query.order_by(Order.created_at.desc()).all()
    return render_template("admin/orders.html", orders=items)


@admin_bp.route("/orders/<int:order_id>")
@admin_required
def order_detail(order_id: int):
    order = Order.query.get_or_404(order_id)
    return render_template("admin/order_detail.html", order=order)


@admin_bp.route("/users")
@admin_required
def users():
    items = User.query.order_by(User.created_at.desc()).all()
    return render_template("admin/users.html", users=items)
