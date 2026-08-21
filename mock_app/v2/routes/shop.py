from __future__ import annotations

from decimal import Decimal

from flask import (
    Blueprint,
    abort,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_login import current_user, login_required
from sqlalchemy import or_

from mock_app.v2.extensions import db
from mock_app.v2.forms import (
    CheckoutConfirmForm,
    CheckoutDeliveryForm,
    CheckoutPaymentForm,
    CheckoutShippingForm,
    CouponForm,
    ReviewForm,
)
from mock_app.v2.models import (
    ORDER_STATUS_PAID,
    SHIPPING_METHODS,
    Cart,
    CartItem,
    Category,
    Coupon,
    Order,
    OrderItem,
    Product,
    Review,
)

shop_bp = Blueprint("shop", __name__)

CHECKOUT_SESSION_KEY = "checkout_state"

SORT_OPTIONS = [
    ("name_asc", "Name (A-Z)"),
    ("name_desc", "Name (Z-A)"),
    ("price_asc", "Price (low to high)"),
    ("price_desc", "Price (high to low)"),
    ("newest", "Newest first"),
]


def _get_or_create_cart() -> Cart:
    cart = current_user.cart
    if cart is None:
        cart = Cart(user_id=current_user.id)
        db.session.add(cart)
        db.session.commit()
    return cart


def _shipping_cost(method: str) -> Decimal:
    for key, _label, cost, _eta in SHIPPING_METHODS:
        if key == method:
            return cost
    return Decimal("0.00")


@shop_bp.route("/catalog")
def catalog():
    q = (request.args.get("q") or "").strip()
    category_slug = (request.args.get("category") or "").strip()
    min_price = request.args.get("min_price", type=float)
    max_price = request.args.get("max_price", type=float)
    sort = request.args.get("sort") or "name_asc"

    query = Product.query.filter_by(is_active=True)

    if q:
        like = f"%{q}%"
        query = query.filter(or_(Product.name.ilike(like), Product.sku.ilike(like)))

    selected_category = None
    if category_slug:
        selected_category = Category.query.filter_by(slug=category_slug).first()
        if selected_category is None:
            flash(f"Category '{category_slug}' not found.", "warning")
        else:
            query = query.filter(Product.category_id == selected_category.id)

    if min_price is not None:
        query = query.filter(Product.price >= Decimal(str(min_price)))
    if max_price is not None:
        query = query.filter(Product.price <= Decimal(str(max_price)))

    if sort == "name_desc":
        query = query.order_by(Product.name.desc())
    elif sort == "price_asc":
        query = query.order_by(Product.price.asc())
    elif sort == "price_desc":
        query = query.order_by(Product.price.desc())
    elif sort == "newest":
        query = query.order_by(Product.created_at.desc())
    else:
        sort = "name_asc"
        query = query.order_by(Product.name.asc())

    products = query.all()
    categories = Category.query.order_by(Category.name.asc()).all()

    return render_template(
        "shop/catalog.html",
        products=products,
        categories=categories,
        selected_category=selected_category,
        q=q,
        min_price=min_price,
        max_price=max_price,
        sort=sort,
        sort_options=SORT_OPTIONS,
    )


@shop_bp.route("/product/<int:product_id>", methods=["GET", "POST"])
def product_detail(product_id: int):
    product = Product.query.get_or_404(product_id)
    if not product.is_active:
        abort(404)

    review_form = ReviewForm()
    has_reviewed = False
    if current_user.is_authenticated and not current_user.is_admin:
        has_reviewed = (
            Review.query.filter_by(product_id=product.id, user_id=current_user.id).first()
            is not None
        )
    in_wishlist = False
    if current_user.is_authenticated and not current_user.is_admin:
        from mock_app.v2.models import WishlistItem

        in_wishlist = (
            WishlistItem.query.filter_by(user_id=current_user.id, product_id=product.id).first()
            is not None
        )

    if request.method == "POST":
        if not current_user.is_authenticated or current_user.is_admin:
            abort(403)
        if has_reviewed:
            flash("You have already reviewed this product.", "warning")
        elif review_form.validate_on_submit():
            db.session.add(
                Review(
                    product_id=product.id,
                    user_id=current_user.id,
                    rating=int(review_form.rating.data),
                    title=review_form.title.data.strip(),
                    body=review_form.body.data.strip(),
                )
            )
            db.session.commit()
            flash("Thank you for your review!", "success")
            return redirect(url_for("shop.product_detail", product_id=product.id))

    reviews = sorted(product.reviews, key=lambda r: r.created_at, reverse=True)
    return render_template(
        "shop/product.html",
        product=product,
        reviews=reviews,
        review_form=review_form,
        has_reviewed=has_reviewed,
        in_wishlist=in_wishlist,
    )


@shop_bp.route("/cart", methods=["GET"])
@login_required
def cart():
    if current_user.is_admin:
        flash("Admins don't have shopping carts.", "warning")
        return redirect(url_for("admin.dashboard"))
    cart = _get_or_create_cart()
    coupon_form = CouponForm()
    return render_template("shop/cart.html", cart=cart, coupon_form=coupon_form)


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


@shop_bp.route("/cart/coupon/apply", methods=["POST"])
@login_required
def cart_coupon_apply():
    if current_user.is_admin:
        abort(403)
    form = CouponForm()
    cart = _get_or_create_cart()
    if form.validate_on_submit():
        code = form.code.data.strip().upper()
        coupon = Coupon.query.filter_by(code=code).first()
        if coupon is None:
            flash(f"Coupon '{code}' does not exist.", "danger")
        elif not coupon.is_active:
            flash(f"Coupon '{code}' is no longer valid.", "danger")
        else:
            cart.coupon_code = coupon.code
            db.session.commit()
            flash(f"Coupon '{code}' applied — {coupon.percent_off}% off.", "success")
    return redirect(url_for("shop.cart"))


@shop_bp.route("/cart/coupon/remove", methods=["POST"])
@login_required
def cart_coupon_remove():
    if current_user.is_admin:
        abort(403)
    cart = _get_or_create_cart()
    cart.coupon_code = None
    db.session.commit()
    flash("Coupon removed.", "info")
    return redirect(url_for("shop.cart"))


# ---------------------------------------------------------------- checkout

def _step_active(step: str) -> dict[str, str]:
    """Build per-step classes for the wizard indicator."""
    order = ["shipping", "delivery", "payment", "review"]
    idx = order.index(step)
    classes: dict[str, str] = {}
    for i, name in enumerate(order):
        if i < idx:
            classes[name] = "done"
        elif i == idx:
            classes[name] = "active"
        else:
            classes[name] = ""
    return classes


@shop_bp.route("/checkout")
@login_required
def checkout():
    if current_user.is_admin:
        abort(403)
    cart = _get_or_create_cart()
    if not cart.items:
        flash("Your cart is empty.", "warning")
        return redirect(url_for("shop.catalog"))
    return redirect(url_for("shop.checkout_shipping"))


@shop_bp.route("/checkout/shipping", methods=["GET", "POST"])
@login_required
def checkout_shipping():
    if current_user.is_admin:
        abort(403)
    cart = _get_or_create_cart()
    if not cart.items:
        return redirect(url_for("shop.catalog"))

    state = session.get(CHECKOUT_SESSION_KEY, {})
    form = CheckoutShippingForm(data=state.get("shipping"))
    if request.method == "GET" and not state.get("shipping"):
        form.shipping_full_name.data = current_user.full_name

    if form.validate_on_submit():
        state["shipping"] = {
            "shipping_full_name": form.shipping_full_name.data.strip(),
            "shipping_address": form.shipping_address.data.strip(),
            "shipping_city": form.shipping_city.data.strip(),
            "shipping_zip": form.shipping_zip.data.strip(),
            "shipping_country": form.shipping_country.data.strip(),
        }
        session[CHECKOUT_SESSION_KEY] = state
        return redirect(url_for("shop.checkout_delivery"))

    return render_template(
        "shop/checkout_shipping.html",
        form=form,
        cart=cart,
        step_classes=_step_active("shipping"),
    )


@shop_bp.route("/checkout/delivery", methods=["GET", "POST"])
@login_required
def checkout_delivery():
    if current_user.is_admin:
        abort(403)
    cart = _get_or_create_cart()
    if not cart.items:
        return redirect(url_for("shop.catalog"))
    state = session.get(CHECKOUT_SESSION_KEY, {})
    if "shipping" not in state:
        return redirect(url_for("shop.checkout_shipping"))

    form = CheckoutDeliveryForm(data=state.get("delivery") or {"method": "standard"})
    if form.validate_on_submit():
        state["delivery"] = {"method": form.method.data}
        session[CHECKOUT_SESSION_KEY] = state
        return redirect(url_for("shop.checkout_payment"))

    return render_template(
        "shop/checkout_delivery.html",
        form=form,
        cart=cart,
        shipping_methods=SHIPPING_METHODS,
        step_classes=_step_active("delivery"),
    )


@shop_bp.route("/checkout/payment", methods=["GET", "POST"])
@login_required
def checkout_payment():
    if current_user.is_admin:
        abort(403)
    cart = _get_or_create_cart()
    if not cart.items:
        return redirect(url_for("shop.catalog"))
    state = session.get(CHECKOUT_SESSION_KEY, {})
    if "shipping" not in state or "delivery" not in state:
        return redirect(url_for("shop.checkout_shipping"))

    form = CheckoutPaymentForm(data=state.get("payment"))
    if form.validate_on_submit():
        # Store only last4 — never persist full PAN
        card_number = form.card_number.data.replace(" ", "")
        state["payment"] = {
            "card_last4": card_number[-4:],
            "card_expiry": form.card_expiry.data,
        }
        session[CHECKOUT_SESSION_KEY] = state
        return redirect(url_for("shop.checkout_review"))

    return render_template(
        "shop/checkout_payment.html",
        form=form,
        cart=cart,
        step_classes=_step_active("payment"),
    )


@shop_bp.route("/checkout/review", methods=["GET", "POST"])
@login_required
def checkout_review():
    if current_user.is_admin:
        abort(403)
    cart = _get_or_create_cart()
    if not cart.items:
        return redirect(url_for("shop.catalog"))
    state = session.get(CHECKOUT_SESSION_KEY, {})
    if not all(k in state for k in ("shipping", "delivery", "payment")):
        return redirect(url_for("shop.checkout_shipping"))

    form = CheckoutConfirmForm()
    ship_cost = _shipping_cost(state["delivery"]["method"])
    coupon = cart.active_coupon
    discount = cart.discount_for(coupon)
    subtotal = cart.subtotal
    total = (subtotal - discount + ship_cost).quantize(Decimal("0.01"))

    if form.validate_on_submit():
        order = Order(
            user_id=current_user.id,
            status=ORDER_STATUS_PAID,
            shipping_full_name=state["shipping"]["shipping_full_name"],
            shipping_address=state["shipping"]["shipping_address"],
            shipping_city=state["shipping"]["shipping_city"],
            shipping_zip=state["shipping"]["shipping_zip"],
            shipping_country=state["shipping"]["shipping_country"],
            shipping_method=state["delivery"]["method"],
            shipping_cost=ship_cost,
            coupon_code=coupon.code if coupon else None,
            discount=discount,
            payment_last4=state["payment"]["card_last4"],
            subtotal=subtotal,
            total=total,
        )
        db.session.add(order)
        db.session.flush()
        for item in cart.items:
            db.session.add(
                OrderItem(
                    order_id=order.id,
                    product_id=item.product_id,
                    product_name=item.product.name,
                    unit_price=item.product.price,
                    quantity=item.quantity,
                )
            )
        # clear cart + coupon + session
        for item in list(cart.items):
            db.session.delete(item)
        cart.coupon_code = None
        db.session.commit()
        session.pop(CHECKOUT_SESSION_KEY, None)
        return redirect(url_for("shop.order_confirmation", order_id=order.id))

    return render_template(
        "shop/checkout_review.html",
        form=form,
        cart=cart,
        state=state,
        ship_cost=ship_cost,
        discount=discount,
        coupon=coupon,
        subtotal=subtotal,
        total=total,
        step_classes=_step_active("review"),
    )


@shop_bp.route("/order/<int:order_id>/confirmation")
@login_required
def order_confirmation(order_id: int):
    order = Order.query.get_or_404(order_id)
    if order.user_id != current_user.id:
        abort(403)
    return render_template("shop/order_confirmation.html", order=order)
