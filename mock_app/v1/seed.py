"""Seed deterministic data into the v1 SQLite DB.

Called automatically the first time `create_app()` runs against a missing DB.
Delete `v1.db` and restart to re-seed.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal

from mock_app.v1.extensions import db
from mock_app.v1.models import (
    ORDER_STATUS_PAID,
    ROLE_ADMIN,
    ROLE_CUSTOMER,
    Cart,
    Order,
    OrderItem,
    Product,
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

PRODUCTS = [
    ("SKU-001", "Wireless Mouse", "Ergonomic 2.4GHz wireless mouse with USB receiver.", "24.99", 50),
    ("SKU-002", "Mechanical Keyboard", "RGB backlit mechanical keyboard, blue switches.", "89.00", 25),
    ("SKU-003", "27\" Monitor", "27-inch IPS monitor, 1440p, 75Hz refresh.", "279.50", 12),
    ("SKU-004", "USB-C Hub", "7-in-1 USB-C hub: HDMI, USB 3.0, SD card, PD charging.", "39.90", 80),
    ("SKU-005", "Noise-Cancelling Headphones", "Over-ear bluetooth headphones, 30h battery.", "149.99", 18),
    ("SKU-006", "Webcam 1080p", "Plug-and-play 1080p webcam with built-in mic.", "44.00", 35),
    ("SKU-007", "Desk Lamp", "LED desk lamp with adjustable arm and color temperature.", "32.50", 40),
    ("SKU-008", "Coffee Mug", "Ceramic 350ml mug, dishwasher-safe.", "9.99", 200),
    ("SKU-009", "Notebook A5", "Hardcover dotted A5 notebook, 192 pages.", "12.49", 150),
    ("SKU-010", "Mechanical Pencil", "0.5mm mechanical pencil with refillable lead.", "4.20", 300),
    ("SKU-011", "Backpack 25L", "Water-resistant laptop backpack, fits up to 15\" laptop.", "59.00", 22),
    ("SKU-012", "Water Bottle 750ml", "Insulated stainless steel water bottle, keeps cold 24h.", "18.75", 90),
    ("SKU-013", "Bluetooth Speaker", "Portable bluetooth speaker, IPX5 water-resistant.", "54.00", 30),
    ("SKU-014", "Phone Stand", "Aluminium adjustable phone & tablet stand.", "14.50", 120),
    ("SKU-015", "Cable Organizer", "Silicone cable organizer, 5-slot, self-adhesive.", "7.99", 250),
    ("SKU-016", "External SSD 500GB", "USB 3.2 portable SSD, up to 1000 MB/s.", "79.00", 16),
    ("SKU-017", "Smartwatch", "Fitness smartwatch with heart-rate and GPS.", "129.00", 14),
    ("SKU-018", "Yoga Mat", "Non-slip yoga mat, 6mm thick, includes carry strap.", "27.00", 45),
    ("SKU-019", "Travel Pillow", "Memory-foam neck pillow with washable cover.", "16.49", 70),
    ("SKU-020", "Reusable Tote Bag", "Heavy-duty cotton tote bag, 40x35cm.", "6.50", 400),
]


def seed() -> None:
    """Populate the DB with users, products, and one sample paid order."""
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

    products_by_sku: dict[str, Product] = {}
    for sku, name, desc, price, stock in PRODUCTS:
        p = Product(
            sku=sku,
            name=name,
            description=desc,
            price=Decimal(price),
            stock=stock,
            image_filename="placeholder.svg",
            is_active=True,
        )
        db.session.add(p)
        products_by_sku[sku] = p

    db.session.flush()  # need IDs for FKs

    for u in users_by_email.values():
        if u.role == ROLE_CUSTOMER:
            db.session.add(Cart(user_id=u.id))

    customer = users_by_email["customer@shopmock.io"]
    sample_items = [
        (products_by_sku["SKU-001"], 1),
        (products_by_sku["SKU-008"], 2),
    ]
    sample_total = sum((p.price * q for p, q in sample_items), start=Decimal("0.00"))
    order = Order(
        user_id=customer.id,
        status=ORDER_STATUS_PAID,
        shipping_full_name="John Doe",
        shipping_address="221B Baker Street",
        shipping_city="London",
        shipping_zip="NW1 6XE",
        shipping_country="United Kingdom",
        payment_last4="4242",
        total=sample_total,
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
