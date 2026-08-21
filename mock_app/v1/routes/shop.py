from __future__ import annotations

from decimal import Decimal

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from mock_app.v1.extensions import db
from mock_app.v1.forms import CheckoutForm
from mock_app.v1.models import (
    ORDER_STATUS_PAID,
    Cart,
    CartItem,
    Order,
    OrderItem,
    Product,
)

shop_bp = Blueprint("shop", __name__)


def _get_or_create_cart() -> Cart:
    cart = current_user.cart
    if cart is None:
        cart = Cart(user_id=current_user.id)
        db.session.add(cart)
        db.session.commit()
    return cart


@shop_bp.route("/catalog")
def catalog():
    products = (
        Product.query.filter_by(is_active=True).order_by(Product.name.asc()).all()
    )
    return render_template("shop/catalog.html", products=products)


@shop_bp.route("/product/<int:product_id>")
def product_detail(product_id: int):
    product = Product.query.get_or_404(product_id)
    if not product.is_active:
        abort(404)
    return render_template("shop/product.html", product=product)


@shop_bp.route("/cart")
@login_required
def cart():
    if current_user.is_admin:
        flash("Admins don't have shopping carts.", "warning")
        return redirect(url_for("admin.dashboard"))
    cart = _get_or_create_cart()
    return render_template("shop/cart.html", cart=cart)


@shop_bp.route("/cart/add/<int:product_id>", methods=["POST"])
@login_required
def cart_add(product_id: int):
    if current_user.is_admin:
        abort(403)
    product = Product.query.get_or_404(product_id)
    if not product.is_active:
        abort(404)
    try:
        quantity = max(1, int(request.form.get("quantity", "1")))
    except ValueError:
        quantity = 1

    cart = _get_or_create_cart()
    item = next((i for i in cart.items if i.product_id == product.id), None)
    if item is None:
        item = CartItem(cart_id=cart.id, product_id=product.id, quantity=quantity)
        db.session.add(item)
    else:
        item.quantity += quantity
    db.session.commit()
    flash(f"Added {product.name} to your cart.", "success")
    return redirect(request.form.get("next") or url_for("shop.product_detail", product_id=product.id))


@shop_bp.route("/cart/update/<int:item_id>", methods=["POST"])
@login_required
def cart_update(item_id: int):
    if current_user.is_admin:
        abort(403)
    item = CartItem.query.get_or_404(item_id)
    if item.cart.user_id != current_user.id:
        abort(403)
    try:
        quantity = int(request.form.get("quantity", "1"))
    except ValueError:
        quantity = 1
    if quantity <= 0:
        db.session.delete(item)
        flash("Item removed from cart.", "info")
    else:
        item.quantity = quantity
        flash("Cart updated.", "info")
    db.session.commit()
    return redirect(url_for("shop.cart"))


@shop_bp.route("/cart/remove/<int:item_id>", methods=["POST"])
@login_required
def cart_remove(item_id: int):
    if current_user.is_admin:
        abort(403)
    item = CartItem.query.get_or_404(item_id)
    if item.cart.user_id != current_user.id:
        abort(403)
    db.session.delete(item)
    db.session.commit()
    flash("Item removed from cart.", "info")
    return redirect(url_for("shop.cart"))


@shop_bp.route("/checkout", methods=["GET", "POST"])
@login_required
def checkout():
    if current_user.is_admin:
        abort(403)
    cart = _get_or_create_cart()
    if not cart.items:
        flash("Your cart is empty.", "warning")
        return redirect(url_for("shop.catalog"))

    form = CheckoutForm()
    if request.method == "GET":
        form.shipping_full_name.data = current_user.full_name

    if form.validate_on_submit():
        card_number = form.card_number.data.replace(" ", "")
        order = Order(
            user_id=current_user.id,
            status=ORDER_STATUS_PAID,
            shipping_full_name=form.shipping_full_name.data.strip(),
            shipping_address=form.shipping_address.data.strip(),
            shipping_city=form.shipping_city.data.strip(),
            shipping_zip=form.shipping_zip.data.strip(),
            shipping_country=form.shipping_country.data.strip(),
            payment_last4=card_number[-4:],
            total=Decimal("0.00"),
        )
        db.session.add(order)
        db.session.flush()
        total = Decimal("0.00")
        for item in cart.items:
            line_total = Decimal(item.product.price) * item.quantity
            total += line_total
            db.session.add(
                OrderItem(
                    order_id=order.id,
                    product_id=item.product_id,
                    product_name=item.product.name,
                    unit_price=item.product.price,
                    quantity=item.quantity,
                )
            )
        order.total = total
        for item in list(cart.items):
            db.session.delete(item)
        db.session.commit()
        return redirect(url_for("shop.order_confirmation", order_id=order.id))

    return render_template("shop/checkout.html", form=form, cart=cart)


@shop_bp.route("/order/<int:order_id>/confirmation")
@login_required
def order_confirmation(order_id: int):
    order = Order.query.get_or_404(order_id)
    if order.user_id != current_user.id:
        abort(403)
    return render_template("shop/order_confirmation.html", order=order)
