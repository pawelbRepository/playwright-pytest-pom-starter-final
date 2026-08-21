from __future__ import annotations

from functools import wraps

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from mock_app.v2.extensions import db
from mock_app.v2.forms import CategoryForm, OrderStatusForm, ProductForm
from mock_app.v2.models import (
    ORDER_STATUS_FLOW,
    Category,
    Order,
    Product,
    User,
)

admin_bp = Blueprint("admin", __name__)


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapper(*args, **kwargs):
        if not current_user.is_admin:
            abort(403)
        return view(*args, **kwargs)

    return wrapper


def _populate_category_choices(form: ProductForm) -> None:
    cats = Category.query.order_by(Category.name.asc()).all()
    form.category_id.choices = [(0, "— Uncategorised —")] + [(c.id, c.name) for c in cats]


@admin_bp.route("/")
@admin_required
def dashboard():
    stats = {
        "products": Product.query.count(),
        "active_products": Product.query.filter_by(is_active=True).count(),
        "orders": Order.query.count(),
        "customers": User.query.filter_by(role="CUSTOMER").count(),
        "categories": Category.query.count(),
    }
    recent_orders = Order.query.order_by(Order.created_at.desc()).limit(5).all()
    return render_template("admin/dashboard.html", stats=stats, recent_orders=recent_orders)


# ---------------------------------------------------------------- products

@admin_bp.route("/products")
@admin_required
def products():
    items = Product.query.order_by(Product.created_at.desc()).all()
    return render_template("admin/products.html", products=items)


@admin_bp.route("/products/new", methods=["GET", "POST"])
@admin_required
def product_new():
    form = ProductForm()
    _populate_category_choices(form)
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
                category_id=form.category_id.data or None,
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
    _populate_category_choices(form)
    if request.method == "GET":
        form.category_id.data = product.category_id or 0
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
            product.category_id = form.category_id.data or None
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


# ---------------------------------------------------------------- categories

@admin_bp.route("/categories")
@admin_required
def categories():
    items = Category.query.order_by(Category.name.asc()).all()
    return render_template("admin/categories.html", categories=items)


@admin_bp.route("/categories/new", methods=["GET", "POST"])
@admin_required
def category_new():
    form = CategoryForm()
    if form.validate_on_submit():
        slug = form.slug.data.strip().lower()
        if Category.query.filter_by(slug=slug).first() is not None:
            flash("A category with this slug already exists.", "danger")
        else:
            db.session.add(Category(slug=slug, name=form.name.data.strip()))
            db.session.commit()
            flash("Category created.", "success")
            return redirect(url_for("admin.categories"))
    return render_template("admin/category_form.html", form=form, category=None, mode="new")


@admin_bp.route("/categories/<int:category_id>/edit", methods=["GET", "POST"])
@admin_required
def category_edit(category_id: int):
    category = Category.query.get_or_404(category_id)
    form = CategoryForm(obj=category)
    if form.validate_on_submit():
        slug = form.slug.data.strip().lower()
        existing = Category.query.filter_by(slug=slug).first()
        if existing is not None and existing.id != category.id:
            flash("Another category already uses this slug.", "danger")
        else:
            category.slug = slug
            category.name = form.name.data.strip()
            db.session.commit()
            flash("Category updated.", "success")
            return redirect(url_for("admin.categories"))
    return render_template("admin/category_form.html", form=form, category=category, mode="edit")


@admin_bp.route("/categories/<int:category_id>/delete", methods=["POST"])
@admin_required
def category_delete(category_id: int):
    category = Category.query.get_or_404(category_id)
    db.session.delete(category)
    db.session.commit()
    flash(f"Category '{category.name}' deleted.", "info")
    return redirect(url_for("admin.categories"))


# ---------------------------------------------------------------- orders

@admin_bp.route("/orders")
@admin_required
def orders():
    status_filter = request.args.get("status", "")
    query = Order.query
    if status_filter:
        query = query.filter(Order.status == status_filter)
    items = query.order_by(Order.created_at.desc()).all()
    statuses = sorted(ORDER_STATUS_FLOW.keys())
    return render_template(
        "admin/orders.html",
        orders=items,
        statuses=statuses,
        status_filter=status_filter,
    )


@admin_bp.route("/orders/<int:order_id>", methods=["GET", "POST"])
@admin_required
def order_detail(order_id: int):
    order = Order.query.get_or_404(order_id)
    form = OrderStatusForm()
    if form.validate_on_submit():
        target = form.target.data
        if target in order.allowed_next_statuses:
            order.status = target
            db.session.commit()
            flash(f"Order status updated to {target}.", "success")
            return redirect(url_for("admin.order_detail", order_id=order.id))
        else:
            flash(f"Transition to {target} is not allowed from {order.status}.", "danger")
    return render_template("admin/order_detail.html", order=order, form=form)


# ---------------------------------------------------------------- users

@admin_bp.route("/users")
@admin_required
def users():
    items = User.query.order_by(User.created_at.desc()).all()
    return render_template("admin/users.html", users=items)


@admin_bp.route("/users/<int:user_id>/toggle-block", methods=["POST"])
@admin_required
def user_toggle_block(user_id: int):
    user = User.query.get_or_404(user_id)
    if user.id == current_user.id:
        flash("You cannot block yourself.", "warning")
    elif user.is_admin:
        flash("Admin accounts cannot be blocked from this page.", "warning")
    else:
        user.is_blocked = not user.is_blocked
        db.session.commit()
        state = "blocked" if user.is_blocked else "unblocked"
        flash(f"User {user.email} {state}.", "info")
    return redirect(url_for("admin.users"))
