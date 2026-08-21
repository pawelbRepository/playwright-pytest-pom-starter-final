"""Seed deterministic data into the v2 SQLite DB."""
from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal

from mock_app.v2.extensions import db
from mock_app.v2.models import (
    ORDER_STATUS_PAID,
    ROLE_ADMIN,
    ROLE_CUSTOMER,
    Cart,
    Category,
    Coupon,
    Order,
    OrderItem,
    Product,
    Review,
    User,
)

USERS = [
    {
        "email": "admin@shopmock.io",
        "password": "Admin123!",
        "first_name": "Site",
        "last_name": "Admin",
        "role": ROLE_ADMIN,
    },
    {
        "email": "customer@shopmock.io",
        "password": "Pass123!",
        "first_name": "John",
        "last_name": "Doe",
        "role": ROLE_CUSTOMER,
    },
    {
        "email": "jane@shopmock.io",
        "password": "Pass123!",
        "first_name": "Jane",
        "last_name": "Smith",
        "role": ROLE_CUSTOMER,
    },
]

CATEGORIES = [
    ("electronics", "Electronics"),
    ("office", "Office"),
    ("travel", "Travel"),
    ("lifestyle", "Lifestyle"),
    ("stationery", "Stationery"),
]

# (sku, name, description, price, stock, category_slug)
PRODUCTS = [
    ("SKU-001", "Wireless Mouse", "Ergonomic 2.4GHz wireless mouse with USB receiver.", "24.99", 50, "electronics"),
    ("SKU-002", "Mechanical Keyboard", "RGB backlit mechanical keyboard, blue switches.", "89.00", 25, "electronics"),
    ("SKU-003", "27\" Monitor", "27-inch IPS monitor, 1440p, 75Hz refresh.", "279.50", 12, "electronics"),
    ("SKU-004", "USB-C Hub", "7-in-1 USB-C hub: HDMI, USB 3.0, SD card, PD charging.", "39.90", 80, "electronics"),
    ("SKU-005", "Noise-Cancelling Headphones", "Over-ear bluetooth headphones, 30h battery.", "149.99", 18, "electronics"),
    ("SKU-006", "Webcam 1080p", "Plug-and-play 1080p webcam with built-in mic.", "44.00", 35, "electronics"),
    ("SKU-007", "Desk Lamp", "LED desk lamp with adjustable arm and color temperature.", "32.50", 40, "office"),
    ("SKU-008", "Coffee Mug", "Ceramic 350ml mug, dishwasher-safe.", "9.99", 200, "office"),
    ("SKU-009", "Notebook A5", "Hardcover dotted A5 notebook, 192 pages.", "12.49", 150, "stationery"),
    ("SKU-010", "Mechanical Pencil", "0.5mm mechanical pencil with refillable lead.", "4.20", 300, "stationery"),
    ("SKU-011", "Backpack 25L", "Water-resistant laptop backpack, fits up to 15\" laptop.", "59.00", 22, "travel"),
    ("SKU-012", "Water Bottle 750ml", "Insulated stainless steel water bottle, keeps cold 24h.", "18.75", 90, "travel"),
    ("SKU-013", "Bluetooth Speaker", "Portable bluetooth speaker, IPX5 water-resistant.", "54.00", 30, "electronics"),
    ("SKU-014", "Phone Stand", "Aluminium adjustable phone & tablet stand.", "14.50", 120, "office"),
    ("SKU-015", "Cable Organizer", "Silicone cable organizer, 5-slot, self-adhesive.", "7.99", 250, "office"),
    ("SKU-016", "External SSD 500GB", "USB 3.2 portable SSD, up to 1000 MB/s.", "79.00", 16, "electronics"),
    ("SKU-017", "Smartwatch", "Fitness smartwatch with heart-rate and GPS.", "129.00", 14, "electronics"),
    ("SKU-018", "Yoga Mat", "Non-slip yoga mat, 6mm thick, includes carry strap.", "27.00", 45, "lifestyle"),
    ("SKU-019", "Travel Pillow", "Memory-foam neck pillow with washable cover.", "16.49", 70, "travel"),
    ("SKU-020", "Reusable Tote Bag", "Heavy-duty cotton tote bag, 40x35cm.", "6.50", 400, "lifestyle"),
]

# (sku, reviewer_email, rating, title, body)
REVIEWS = [
    ("SKU-001", "jane@shopmock.io", 5, "Smooth and accurate", "Tracks well on any surface, battery lasts months."),
    ("SKU-001", "customer@shopmock.io", 4, "Solid mouse for the price", "A bit lightweight but very comfortable."),
    ("SKU-005", "customer@shopmock.io", 5, "Game-changing commute", "ANC is excellent, sound is balanced, battery life as advertised."),
    ("SKU-008", "jane@shopmock.io", 3, "Decent mug", "Holds coffee. What more do you want?"),
    ("SKU-011", "customer@shopmock.io", 5, "Great travel backpack", "Lots of compartments, water-resistant zipper is a plus."),
]

COUPONS = [
    ("WELCOME10", 10, True),
    ("SAVE20", 20, True),
    ("EXPIRED", 50, False),
]


def seed() -> None:
    users_by_email: dict[str, User] = {}
    for data in USERS:
        u = User(
            email=data["email"],
            first_name=data["first_name"],
            last_name=data["last_name"],
            role=data["role"],
        )
        u.set_password(data["password"])
        db.session.add(u)
        users_by_email[data["email"]] = u

    categories_by_slug: dict[str, Category] = {}
    for slug, name in CATEGORIES:
        c = Category(slug=slug, name=name)
        db.session.add(c)
        categories_by_slug[slug] = c

    db.session.flush()

    products_by_sku: dict[str, Product] = {}
    for sku, name, desc, price, stock, cat_slug in PRODUCTS:
        cat = categories_by_slug[cat_slug]
        p = Product(
            sku=sku,
            name=name,
            description=desc,
            price=Decimal(price),
            stock=stock,
            image_filename="placeholder.svg",
            is_active=True,
            category_id=cat.id,
        )
        db.session.add(p)
        products_by_sku[sku] = p

    db.session.flush()

    for sku, email, rating, title, body in REVIEWS:
        db.session.add(
            Review(
                product_id=products_by_sku[sku].id,
                user_id=users_by_email[email].id,
                rating=rating,
                title=title,
                body=body,
            )
        )

    for code, percent, active in COUPONS:
        db.session.add(Coupon(code=code, percent_off=percent, is_active=active))

    for u in users_by_email.values():
        if u.role == ROLE_CUSTOMER:
            db.session.add(Cart(user_id=u.id))

    customer = users_by_email["customer@shopmock.io"]
    sample_items = [
        (products_by_sku["SKU-001"], 1),
        (products_by_sku["SKU-008"], 2),
    ]
    sample_subtotal = sum((p.price * q for p, q in sample_items), start=Decimal("0.00"))
    order = Order(
        user_id=customer.id,
        status=ORDER_STATUS_PAID,
        shipping_full_name="John Doe",
        shipping_address="221B Baker Street",
        shipping_city="London",
        shipping_zip="NW1 6XE",
        shipping_country="United Kingdom",
        shipping_method="standard",
        shipping_cost=Decimal("0.00"),
        coupon_code=None,
        discount=Decimal("0.00"),
        payment_last4="4242",
        subtotal=sample_subtotal,
        total=sample_subtotal,
        created_at=datetime.utcnow() - timedelta(days=3),
    )
    db.session.add(order)
    db.session.flush()
    for p, qty in sample_items:
        db.session.add(
            OrderItem(
                order_id=order.id,
                product_id=p.id,
                product_name=p.name,
                unit_price=p.price,
                quantity=qty,
            )
        )

    db.session.commit()
