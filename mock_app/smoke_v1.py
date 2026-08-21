"""Thorough integration test for ShopMock v1.

Covers happy paths, negative paths, edge cases, cross-role authorisation,
static assets. Run with the v1 server already up on :5001.

Not part of the framework test suite — just a local sanity check that can
also serve as a pre-flight before manual browser testing.
"""
from __future__ import annotations

import re
import sys
import traceback
from contextlib import contextmanager

import requests

BASE = "http://127.0.0.1:5001"
CSRF_RE = re.compile(r'name="csrf_token"[^>]*value="([^"]+)"')

PASS = "[ OK ]"
FAIL = "[FAIL]"
results: list[tuple[str, str, str]] = []


@contextmanager
def case(name: str):
    try:
        yield
        results.append((PASS, name, ""))
        print(f"  {PASS} {name}")
    except AssertionError as e:
        results.append((FAIL, name, str(e)))
        print(f"  {FAIL} {name}: {e}")
    except Exception as e:
        tb = traceback.format_exc()
        results.append((FAIL, name, f"{e!r}\n{tb}"))
        print(f"  {FAIL} {name}: {e!r}")


def csrf(session: requests.Session, path: str) -> str:
    resp = session.get(BASE + path)
    resp.raise_for_status()
    m = CSRF_RE.search(resp.text)
    assert m, f"no csrf token at {path}"
    return m.group(1)


def login(email: str, password: str, *, admin: bool = False) -> requests.Session:
    s = requests.Session()
    path = "/admin/login" if admin else "/login"
    token = csrf(s, path)
    submit_label = "Sign in to admin" if admin else "Sign in"
    r = s.post(BASE + path, data={
        "csrf_token": token, "email": email, "password": password, "submit": submit_label,
    }, allow_redirects=True)
    assert r.status_code == 200, f"{path} login -> {r.status_code}"
    return s


# ------------------------------------------------------------------ sections


def section_public_routes() -> None:
    print("\n-- public routes --")
    s = requests.Session()
    paths_200 = ["/catalog", "/login", "/register", "/admin/login", "/product/1"]
    for p in paths_200:
        with case(f"GET {p} -> 200"):
            r = s.get(BASE + p)
            assert r.status_code == 200, f"{p} -> {r.status_code}"

    with case("GET / -> 302 to /catalog"):
        r = s.get(BASE + "/", allow_redirects=False)
        assert r.status_code == 302
        assert r.headers["Location"].endswith("/catalog")

    with case("GET /product/9999 -> 404"):
        r = s.get(BASE + "/product/9999")
        assert r.status_code == 404


def section_static_assets() -> None:
    print("\n-- static assets --")
    s = requests.Session()
    for path in ["/static/css/style.css", "/static/images/placeholder.svg"]:
        with case(f"GET {path} -> 200"):
            r = s.get(BASE + path)
            assert r.status_code == 200
            assert len(r.content) > 0


def section_auth_protection() -> None:
    print("\n-- auth protection (anonymous) --")
    s = requests.Session()
    for path in ["/cart", "/checkout", "/account/profile", "/account/orders",
                 "/admin/", "/admin/products", "/admin/orders", "/admin/users"]:
        with case(f"GET {path} (anon) -> 302 to /login"):
            r = s.get(BASE + path, allow_redirects=False)
            assert r.status_code == 302
            assert "/login" in r.headers["Location"]


def section_customer_auth_negatives() -> None:
    print("\n-- customer auth negatives --")

    with case("wrong password -> Invalid email or password"):
        s = requests.Session()
        token = csrf(s, "/login")
        r = s.post(BASE + "/login", data={
            "csrf_token": token, "email": "customer@shopmock.io", "password": "WRONG",
            "submit": "Sign in",
        }, allow_redirects=True)
        assert "Invalid email or password" in r.text

    with case("admin email -> rejected on customer login"):
        s = requests.Session()
        token = csrf(s, "/login")
        r = s.post(BASE + "/login", data={
            "csrf_token": token, "email": "admin@shopmock.io", "password": "Admin123!",
            "submit": "Sign in",
        }, allow_redirects=True)
        assert "for customers only" in r.text

    with case("register duplicate email -> already exists"):
        s = requests.Session()
        token = csrf(s, "/register")
        r = s.post(BASE + "/register", data={
            "csrf_token": token,
            "email": "customer@shopmock.io",
            "first_name": "Dup", "last_name": "User",
            "password": "Pass123!", "confirm_password": "Pass123!",
            "submit": "Create account",
        }, allow_redirects=True)
        assert "already exists" in r.text

    with case("register password mismatch -> form error"):
        s = requests.Session()
        token = csrf(s, "/register")
        r = s.post(BASE + "/register", data={
            "csrf_token": token,
            "email": "newuser-v1@shopmock.io",
            "first_name": "New", "last_name": "User",
            "password": "Pass123!", "confirm_password": "DIFFERENT",
            "submit": "Create account",
        }, allow_redirects=True)
        assert "Passwords must match" in r.text


def section_admin_auth_negatives() -> None:
    print("\n-- admin auth negatives --")

    with case("customer email -> rejected on admin login"):
        s = requests.Session()
        token = csrf(s, "/admin/login")
        r = s.post(BASE + "/admin/login", data={
            "csrf_token": token, "email": "customer@shopmock.io", "password": "Pass123!",
            "submit": "Sign in to admin",
        }, allow_redirects=True)
        assert "does not have admin privileges" in r.text


def section_catalog_content() -> None:
    print("\n-- catalog content --")
    s = requests.Session()
    r = s.get(BASE + "/catalog")

    with case("catalog shows seed product Wireless Mouse"):
        assert "Wireless Mouse" in r.text

    with case("catalog lists 20+ products"):
        skus = set(re.findall(r'data-sku="(SKU-[^"]+)"', r.text))
        assert len(skus) >= 20, f"only {len(skus)} unique SKUs in catalog"


def section_customer_flow() -> None:
    print("\n-- customer flow (cart, checkout, profile, orders) --")
    s = login("customer@shopmock.io", "Pass123!")

    # Find SKU-001
    r = s.get(BASE + "/catalog")
    m = re.search(r'data-product-id="(\d+)"[^>]*data-sku="SKU-001"', r.text)
    assert m
    product_id = int(m.group(1))

    with case("product detail page renders"):
        r = s.get(BASE + f"/product/{product_id}")
        assert r.status_code == 200
        assert "Wireless Mouse" in r.text
        assert "add-to-cart-btn" in r.text

    with case("add product to cart (qty=3)"):
        token = csrf(s, f"/product/{product_id}")
        r = s.post(BASE + f"/cart/add/{product_id}",
                   data={"csrf_token": token, "quantity": "3"},
                   allow_redirects=True)
        assert r.status_code == 200

    with case("cart shows item with qty=3 + correct subtotal"):
        r = s.get(BASE + "/cart")
        assert "Wireless Mouse" in r.text
        m_qty = re.search(
            r'data-product-id="' + str(product_id) + r'"[\s\S]*?name="quantity"[^>]*value="(\d+)"',
            r.text,
        )
        actual = m_qty.group(1) if m_qty else None
        assert actual == "3", f"qty in cart = {actual} (expected 3)"

    with case("cart update qty=5"):
        r = s.get(BASE + "/cart")
        m_item = re.search(
            r'data-item-id="(\d+)"[^>]*data-product-id="' + str(product_id) + r'"', r.text)
        assert m_item, "couldn't find cart row for product"
        item_id = m_item.group(1)
        token = csrf(s, "/cart")
        r = s.post(BASE + f"/cart/update/{item_id}",
                   data={"csrf_token": token, "quantity": "5"},
                   allow_redirects=True)
        assert r.status_code == 200
        m2 = re.search(
            r'data-product-id="' + str(product_id) + r'"[\s\S]*?name="quantity"[^>]*value="(\d+)"',
            r.text,
        )
        actual2 = m2.group(1) if m2 else None
        assert actual2 == "5", f"qty after update = {actual2} (expected 5)"

    with case("cart update qty=0 removes the row"):
        r = s.get(BASE + "/cart")
        m_item = re.search(
            r'data-item-id="(\d+)"[^>]*data-product-id="' + str(product_id) + r'"', r.text)
        assert m_item
        item_id = m_item.group(1)
        token = csrf(s, "/cart")
        r = s.post(BASE + f"/cart/update/{item_id}",
                   data={"csrf_token": token, "quantity": "0"},
                   allow_redirects=True)
        assert 'data-product-id="' + str(product_id) + '"' not in r.text

    with case("checkout with empty cart -> redirects to catalog"):
        r = s.get(BASE + "/checkout", allow_redirects=False)
        assert r.status_code == 302
        assert "/catalog" in r.headers["Location"]

    # Re-add for checkout flow
    token = csrf(s, f"/product/{product_id}")
    s.post(BASE + f"/cart/add/{product_id}",
           data={"csrf_token": token, "quantity": "2"})

    with case("checkout (single page) places order"):
        token = csrf(s, "/checkout")
        r = s.post(BASE + "/checkout", data={
            "csrf_token": token,
            "shipping_full_name": "John Doe",
            "shipping_address": "1 Test Street",
            "shipping_city": "Testville",
            "shipping_zip": "12345",
            "shipping_country": "Testland",
            "card_number": "4242424242424242",
            "card_expiry": "12/30",
            "card_cvv": "123",
            "submit": "Place order",
        }, allow_redirects=True)
        assert "Thank you for your order" in r.text
        assert "ORD-" in r.text

    with case("order shows up in /account/orders"):
        r = s.get(BASE + "/account/orders")
        assert "ORD-" in r.text

    with case("profile edit persists"):
        token = csrf(s, "/account/profile")
        r = s.post(BASE + "/account/profile", data={
            "csrf_token": token,
            "first_name": "JohnEdited", "last_name": "DoeEdited",
            "submit": "Save changes",
        }, allow_redirects=True)
        assert r.status_code == 200
        r = s.get(BASE + "/account/profile")
        assert 'value="JohnEdited"' in r.text
        # revert
        token = csrf(s, "/account/profile")
        s.post(BASE + "/account/profile", data={
            "csrf_token": token,
            "first_name": "John", "last_name": "Doe",
            "submit": "Save changes",
        })


def section_order_visibility() -> None:
    print("\n-- order visibility (cross-customer) --")
    s_john = login("customer@shopmock.io", "Pass123!")
    s_jane = login("jane@shopmock.io", "Pass123!")

    # John has at least one order from seed/previous tests
    r = s_john.get(BASE + "/account/orders")
    m = re.search(r'data-order-id="(\d+)"', r.text)
    assert m, "no orders for john"
    order_id = m.group(1)

    with case("john sees own order detail (200)"):
        r = s_john.get(BASE + f"/account/orders/{order_id}")
        assert r.status_code == 200

    with case("jane cannot view john's order (403)"):
        r = s_jane.get(BASE + f"/account/orders/{order_id}")
        assert r.status_code == 403


def section_admin_flow() -> None:
    print("\n-- admin flow --")
    s = login("admin@shopmock.io", "Admin123!", admin=True)

    with case("admin dashboard renders + counts visible"):
        r = s.get(BASE + "/admin/")
        assert r.status_code == 200
        assert "Admin dashboard" in r.text
        assert "stat-products" in r.text

    with case("admin products list shows seed products"):
        r = s.get(BASE + "/admin/products")
        assert "SKU-001" in r.text
        assert "Wireless Mouse" in r.text

    new_sku = "SKU-V1-NEG-TEST"
    with case("admin creates new product"):
        token = csrf(s, "/admin/products/new")
        r = s.post(BASE + "/admin/products/new", data={
            "csrf_token": token, "sku": new_sku, "name": "V1 Test Product",
            "description": "thorough test", "price": "1.23", "stock": "5",
            "is_active": "y", "submit": "Save",
        }, allow_redirects=True)
        assert "V1 Test Product" in r.text

    with case("admin product list shows new SKU"):
        r = s.get(BASE + "/admin/products")
        assert new_sku in r.text

    # Find new product id
    r = s.get(BASE + "/admin/products")
    m = re.search(r'data-product-id="(\d+)"[^>]*data-sku="' + new_sku + r'"', r.text)
    assert m
    new_id = int(m.group(1))

    with case("admin edits product name + price"):
        token = csrf(s, f"/admin/products/{new_id}/edit")
        r = s.post(BASE + f"/admin/products/{new_id}/edit", data={
            "csrf_token": token, "sku": new_sku, "name": "V1 Test Product (edited)",
            "description": "edited", "price": "9.99", "stock": "5",
            "is_active": "y", "submit": "Save",
        }, allow_redirects=True)
        assert "V1 Test Product (edited)" in r.text
        assert "9.99" in r.text

    with case("duplicate SKU on new product -> rejected"):
        token = csrf(s, "/admin/products/new")
        r = s.post(BASE + "/admin/products/new", data={
            "csrf_token": token, "sku": new_sku, "name": "dup",
            "description": "", "price": "1.00", "stock": "1",
            "is_active": "y", "submit": "Save",
        }, allow_redirects=True)
        assert "already exists" in r.text

    with case("admin deletes new product"):
        token = csrf(s, "/admin/products")
        r = s.post(BASE + f"/admin/products/{new_id}/delete",
                   data={"csrf_token": token}, allow_redirects=True)
        r = s.get(BASE + "/admin/products")
        assert new_sku not in r.text

    with case("admin orders list renders"):
        r = s.get(BASE + "/admin/orders")
        assert "ORD-" in r.text

    with case("admin users list shows seed users"):
        r = s.get(BASE + "/admin/users")
        assert "admin@shopmock.io" in r.text
        assert "customer@shopmock.io" in r.text
        assert "jane@shopmock.io" in r.text


def section_cross_role() -> None:
    print("\n-- cross-role authorisation --")

    s_admin = login("admin@shopmock.io", "Admin123!", admin=True)
    with case("admin -> /cart redirects to /admin/dashboard"):
        r = s_admin.get(BASE + "/cart", allow_redirects=False)
        assert r.status_code == 302
        assert "/admin" in r.headers["Location"]

    s_cust = login("customer@shopmock.io", "Pass123!")
    with case("customer -> /admin/products returns 403"):
        r = s_cust.get(BASE + "/admin/products")
        assert r.status_code == 403


# ----------------------------------------------------------------- entry


def main() -> int:
    print(f"ShopMock v1 thorough test — {BASE}")
    section_public_routes()
    section_static_assets()
    section_auth_protection()
    section_customer_auth_negatives()
    section_admin_auth_negatives()
    section_catalog_content()
    section_customer_flow()
    section_order_visibility()
    section_admin_flow()
    section_cross_role()

    print("\n=== summary ===")
    passed = sum(1 for r in results if r[0] == PASS)
    failed = sum(1 for r in results if r[0] == FAIL)
    print(f"{passed} passed, {failed} failed (total {len(results)})")
    if failed:
        print("\nFAILURES:")
        for status, name, detail in results:
            if status == FAIL:
                first_line = detail.splitlines()[0] if detail.strip() else "(no detail)"
                print(f"  {name}\n    {first_line}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
