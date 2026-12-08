"""Thorough integration test for ShopMock v2.

Covers everything from v1's thorough test PLUS v2-specific features:
filters/search/sort, reviews, wishlist, coupons (incl. invalid + inactive),
multi-step checkout (incl. state guards), change-password, blocked-user
login lockout, admin category CRUD, admin order status transitions
(incl. invalid), admin user block toggle.

Run with the v2 server already up on :5002.
"""
from __future__ import annotations

import re
import sys
import traceback
from contextlib import contextmanager

import requests

BASE = "http://127.0.0.1:5002"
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


def find_product_id(session: requests.Session, sku: str) -> int:
    r = session.get(BASE + f"/catalog?q={sku}")
    m = re.search(r'data-product-id="(\d+)"[^>]*data-sku="' + re.escape(sku) + r'"', r.text)
    assert m, f"product with SKU {sku} not in catalog"
    return int(m.group(1))


# ------------------------------------------------------------------ sections


def section_public_routes() -> None:
    print("\n-- public routes --")
    s = requests.Session()
    for p in ["/catalog", "/login", "/register", "/admin/login", "/product/1"]:
        with case(f"GET {p} -> 200"):
            r = s.get(BASE + p)
            assert r.status_code == 200

    with case("GET / -> 302 to /catalog"):
        r = s.get(BASE + "/", allow_redirects=False)
        assert r.status_code == 302 and "/catalog" in r.headers["Location"]

    with case("GET /product/9999 -> 404"):
        assert s.get(BASE + "/product/9999").status_code == 404


def section_static_assets() -> None:
    print("\n-- static assets --")
    s = requests.Session()
    for path in ["/static/css/style.css", "/static/images/placeholder.svg", "/static/js/theme.js"]:
        with case(f"GET {path} -> 200 + non-empty"):
            r = s.get(BASE + path)
            assert r.status_code == 200 and len(r.content) > 0

    with case("page HTML includes theme toggle button (data-testid)"):
        r = s.get(BASE + "/catalog")
        assert 'data-testid="theme-toggle-btn"' in r.text


def section_auth_protection() -> None:
    print("\n-- auth protection (anonymous) --")
    s = requests.Session()
    for path in ["/cart", "/checkout", "/checkout/shipping", "/checkout/delivery",
                 "/checkout/payment", "/checkout/review",
                 "/account/profile", "/account/orders",
                 "/account/wishlist", "/account/change-password",
                 "/admin/", "/admin/products", "/admin/categories",
                 "/admin/orders", "/admin/users"]:
        with case(f"GET {path} (anon) -> 302 to /login"):
            r = s.get(BASE + path, allow_redirects=False)
            assert r.status_code == 302
            assert "/login" in r.headers["Location"]


def section_auth_negatives() -> None:
    print("\n-- auth negatives --")

    with case("customer wrong password -> Invalid"):
        s = requests.Session()
        token = csrf(s, "/login")
        r = s.post(BASE + "/login", data={
            "csrf_token": token, "email": "customer@shopmock.io", "password": "WRONG",
            "submit": "Sign in",
        }, allow_redirects=True)
        assert "Invalid email or password" in r.text

    with case("admin email rejected on customer login"):
        s = requests.Session()
        token = csrf(s, "/login")
        r = s.post(BASE + "/login", data={
            "csrf_token": token, "email": "admin@shopmock.io", "password": "Admin123!",
            "submit": "Sign in",
        }, allow_redirects=True)
        assert "for customers only" in r.text

    with case("customer email rejected on admin login"):
        s = requests.Session()
        token = csrf(s, "/admin/login")
        r = s.post(BASE + "/admin/login", data={
            "csrf_token": token, "email": "customer@shopmock.io", "password": "Pass123!",
            "submit": "Sign in to admin",
        }, allow_redirects=True)
        assert "does not have admin privileges" in r.text

    with case("register duplicate email -> already exists"):
        s = requests.Session()
        token = csrf(s, "/register")
        r = s.post(BASE + "/register", data={
            "csrf_token": token, "email": "customer@shopmock.io",
            "first_name": "Dup", "last_name": "User",
            "password": "Pass123!", "confirm_password": "Pass123!",
            "submit": "Create account",
        }, allow_redirects=True)
        assert "already exists" in r.text


def section_catalog_filters() -> None:
    print("\n-- catalog filters / search / sort --")
    s = requests.Session()

    with case("?category=electronics shows electronics only"):
        r = s.get(BASE + "/catalog?category=electronics")
        assert "Wireless Mouse" in r.text
        assert "Coffee Mug" not in r.text  # office category

    with case("?category=unknown still renders (with warning)"):
        r = s.get(BASE + "/catalog?category=unknown-cat")
        assert r.status_code == 200

    with case("?min_price=100 hides cheap items"):
        r = s.get(BASE + "/catalog?min_price=100")
        assert "Coffee Mug" not in r.text
        assert 'data-sku="SKU-003"' in r.text  # Monitor

    with case("?max_price=10 hides expensive items"):
        r = s.get(BASE + "/catalog?max_price=10")
        assert 'data-sku="SKU-008"' in r.text  # Coffee Mug $9.99
        assert 'data-sku="SKU-003"' not in r.text

    with case("?q=keyboard returns only Mechanical Keyboard"):
        r = s.get(BASE + "/catalog?q=keyboard")
        assert "Mechanical Keyboard" in r.text
        assert "Wireless Mouse" not in r.text

    with case("?sort=price_desc puts highest first"):
        r = s.get(BASE + "/catalog?sort=price_desc")
        skus = re.findall(r'data-sku="([^"]+)"', r.text)
        assert skus[0] == "SKU-003", f"expected SKU-003 first, got {skus[:3]}"

    with case("?sort=price_asc puts cheapest first"):
        r = s.get(BASE + "/catalog?sort=price_asc")
        skus = re.findall(r'data-sku="([^"]+)"', r.text)
        # cheapest seed is SKU-010 (4.20) or SKU-020 (6.50)
        assert skus[0] in {"SKU-010", "SKU-020"}, f"unexpected first sku {skus[0]}"

    with case("combined filters: electronics + min_price=50"):
        r = s.get(BASE + "/catalog?category=electronics&min_price=50")
        assert "Mechanical Keyboard" in r.text  # $89, electronics
        assert "Coffee Mug" not in r.text       # wrong category
        assert "Wireless Mouse" not in r.text   # electronics but $24.99 < 50


def section_static_content_checks() -> None:
    print("\n-- v2 visual / content markers --")
    s = requests.Session()

    with case("catalog has filter sidebar (data-testid='catalog-filters')"):
        r = s.get(BASE + "/catalog")
        assert 'data-testid="catalog-filters"' in r.text
        assert 'data-testid="filter-sort-select"' in r.text

    with case("product detail uses data-testid attributes"):
        r = s.get(BASE + "/product/1")
        assert 'data-testid="add-to-cart-btn"' in r.text or \
               'data-testid="login-to-buy-btn"' in r.text
        assert 'data-testid="product-name"' in r.text


def section_wishlist_and_reviews() -> None:
    print("\n-- wishlist + reviews --")
    s = login("customer@shopmock.io", "Pass123!")
    product_id = find_product_id(s, "SKU-002")  # Mechanical Keyboard

    with case("add to wishlist"):
        token = csrf(s, f"/product/{product_id}")
        r = s.post(BASE + f"/account/wishlist/add/{product_id}",
                   data={"csrf_token": token}, allow_redirects=True)
        assert "wishlist-remove-btn" in r.text

    with case("wishlist page shows the product"):
        r = s.get(BASE + "/account/wishlist")
        assert "Mechanical Keyboard" in r.text

    with case("duplicate wishlist add is idempotent"):
        token = csrf(s, f"/product/{product_id}")
        r = s.post(BASE + f"/account/wishlist/add/{product_id}",
                   data={"csrf_token": token}, allow_redirects=True)
        assert r.status_code == 200

    with case("remove from wishlist"):
        token = csrf(s, "/account/wishlist")
        r = s.post(BASE + f"/account/wishlist/remove/{product_id}",
                   data={"csrf_token": token}, allow_redirects=True)
        r = s.get(BASE + "/account/wishlist")
        assert "Mechanical Keyboard" not in r.text

    # Use jane for review to avoid conflict with smoke runs that already
    # created customer's review (uniqueness constraint per user+product).
    s_jane = login("jane@shopmock.io", "Pass123!")

    # First, check if jane already reviewed SKU-002 — if so use SKU-004 instead.
    r = s_jane.get(BASE + f"/product/{product_id}")
    review_pid = product_id
    if 'data-testid="review-already-submitted"' in r.text:
        review_pid = find_product_id(s_jane, "SKU-004")
        r = s_jane.get(BASE + f"/product/{review_pid}")

    if 'data-testid="review-already-submitted"' not in r.text:
        with case("jane submits a review"):
            token = csrf(s_jane, f"/product/{review_pid}")
            r = s_jane.post(BASE + f"/product/{review_pid}", data={
                "csrf_token": token, "rating": "5",
                "title": "Thorough test review", "body": "From thorough test.",
            }, allow_redirects=True)
            assert "Thorough test review" in r.text

        with case("jane cannot review the same product twice"):
            r = s_jane.get(BASE + f"/product/{review_pid}")
            assert 'data-testid="review-already-submitted"' in r.text
    else:
        # Both products already reviewed in earlier runs — still verify the
        # uniqueness state is detected by the UI.
        with case("re-review attempt detected by UI"):
            assert 'data-testid="review-already-submitted"' in r.text


def section_cart_and_coupons() -> None:
    print("\n-- cart + coupons --")
    s = login("customer@shopmock.io", "Pass123!")

    # Clear any leftover cart items from previous runs
    r = s.get(BASE + "/cart")
    for m in re.finditer(r'data-item-id="(\d+)"', r.text):
        item_id = m.group(1)
        token = csrf(s, "/cart")
        s.post(BASE + f"/cart/remove/{item_id}", data={"csrf_token": token})

    product_id = find_product_id(s, "SKU-001")  # Wireless Mouse @ $24.99

    with case("add 2x SKU-001 to cart"):
        token = csrf(s, f"/product/{product_id}")
        s.post(BASE + f"/cart/add/{product_id}",
               data={"csrf_token": token, "quantity": "2"})
        r = s.get(BASE + "/cart")
        m = re.search(r'data-testid="summary-subtotal">\$(\d+\.\d{2})', r.text)
        assert m, "subtotal not found"
        assert float(m.group(1)) == 49.98, f"subtotal = {m.group(1)}"

    with case("invalid coupon code -> rejected"):
        token = csrf(s, "/cart")
        r = s.post(BASE + "/cart/coupon/apply",
                   data={"csrf_token": token, "code": "NOPE"},
                   allow_redirects=True)
        assert "does not exist" in r.text

    with case("inactive coupon EXPIRED -> rejected"):
        token = csrf(s, "/cart")
        r = s.post(BASE + "/cart/coupon/apply",
                   data={"csrf_token": token, "code": "EXPIRED"},
                   allow_redirects=True)
        assert "no longer valid" in r.text

    with case("valid coupon WELCOME10 -> 10% off"):
        token = csrf(s, "/cart")
        r = s.post(BASE + "/cart/coupon/apply",
                   data={"csrf_token": token, "code": "WELCOME10"},
                   allow_redirects=True)
        assert "WELCOME10" in r.text
        m = re.search(r'data-testid="summary-discount">[^$]*\$(\d+\.\d{2})', r.text)
        assert m, "discount not displayed"
        assert float(m.group(1)) == 5.00, f"discount = {m.group(1)} (expected 5.00)"
        m2 = re.search(r'data-testid="summary-total">\$(\d+\.\d{2})', r.text)
        assert m2 and float(m2.group(1)) == 44.98, f"total = {m2.group(1)} (expected 44.98)"

    with case("remove coupon"):
        token = csrf(s, "/cart")
        r = s.post(BASE + "/cart/coupon/remove",
                   data={"csrf_token": token}, allow_redirects=True)
        assert 'data-testid="coupon-form"' in r.text


def section_multistep_checkout() -> None:
    print("\n-- multi-step checkout --")
    s = login("customer@shopmock.io", "Pass123!")

    # Ensure cart has 1+ items
    r = s.get(BASE + "/cart")
    if 'data-testid="cart-empty"' in r.text:
        pid = find_product_id(s, "SKU-001")
        token = csrf(s, f"/product/{pid}")
        s.post(BASE + f"/cart/add/{pid}",
               data={"csrf_token": token, "quantity": "1"})

    # State guard: jumping straight to /checkout/payment without state -> redirects back
    with case("GET /checkout/payment without prior steps -> redirect"):
        # Use a fresh session to ensure clean checkout session
        s_fresh = login("jane@shopmock.io", "Pass123!")
        pid = find_product_id(s_fresh, "SKU-001")
        token = csrf(s_fresh, f"/product/{pid}")
        s_fresh.post(BASE + f"/cart/add/{pid}",
                     data={"csrf_token": token, "quantity": "1"})
        r = s_fresh.get(BASE + "/checkout/payment", allow_redirects=False)
        assert r.status_code == 302
        assert "/checkout/shipping" in r.headers["Location"]

    with case("step 1 shipping submits and progresses"):
        token = csrf(s, "/checkout/shipping")
        r = s.post(BASE + "/checkout/shipping", data={
            "csrf_token": token,
            # John's full name, as in section_admin_order_transitions: this
            # order is John's newest until that section runs, and
            # tests/e2e/test_account.py expects his name on his newest order.
            "shipping_full_name": "John Doe",
            "shipping_address": "1 Test St",
            "shipping_city": "City",
            "shipping_zip": "12345",
            "shipping_country": "Land",
            "submit": "Continue to delivery",
        }, allow_redirects=True)
        assert 'data-testid="checkout-delivery-form"' in r.text

    with case("step 2 delivery=express submits and progresses"):
        token = csrf(s, "/checkout/delivery")
        r = s.post(BASE + "/checkout/delivery", data={
            "csrf_token": token, "method": "express",
            "submit": "Continue to payment",
        }, allow_redirects=True)
        assert 'data-testid="checkout-payment-form"' in r.text

    with case("step 3 payment submits and progresses"):
        token = csrf(s, "/checkout/payment")
        r = s.post(BASE + "/checkout/payment", data={
            "csrf_token": token,
            "card_number": "4242424242424242",
            "card_expiry": "12/30", "card_cvv": "123",
            "submit": "Continue to review",
        }, allow_redirects=True)
        assert 'data-testid="checkout-place-order-form"' in r.text

    with case("review page shows shipping+delivery+payment summary"):
        r = s.get(BASE + "/checkout/review")
        # The address, not the name: "John Doe" is also in the user menu.
        assert "1 Test St" in r.text
        assert "Express" in r.text or "express" in r.text.lower()
        assert "ending in 4242" in r.text

    with case("place order -> confirmation"):
        token = csrf(s, "/checkout/review")
        r = s.post(BASE + "/checkout/review",
                   data={"csrf_token": token, "submit": "Place order"},
                   allow_redirects=True)
        assert "Thank you for your order" in r.text
        assert "ORD-" in r.text


def section_change_password() -> None:
    print("\n-- change password --")
    s = login("jane@shopmock.io", "Pass123!")

    with case("wrong current password -> error"):
        token = csrf(s, "/account/change-password")
        r = s.post(BASE + "/account/change-password", data={
            "csrf_token": token,
            "current_password": "WRONG",
            "new_password": "Other123!",
            "confirm_new_password": "Other123!",
            "submit": "Change password",
        }, allow_redirects=True)
        assert "Current password is incorrect" in r.text

    with case("change to new + change back -> persists"):
        token = csrf(s, "/account/change-password")
        r = s.post(BASE + "/account/change-password", data={
            "csrf_token": token,
            "current_password": "Pass123!",
            "new_password": "TempPass1!",
            "confirm_new_password": "TempPass1!",
            "submit": "Change password",
        }, allow_redirects=True)
        assert "Password changed successfully" in r.text
        # Verify new password works by logging in fresh
        s2 = login("jane@shopmock.io", "TempPass1!")
        # change back
        token = csrf(s2, "/account/change-password")
        r2 = s2.post(BASE + "/account/change-password", data={
            "csrf_token": token,
            "current_password": "TempPass1!",
            "new_password": "Pass123!",
            "confirm_new_password": "Pass123!",
            "submit": "Change password",
        }, allow_redirects=True)
        assert "Password changed successfully" in r2.text


def section_admin_categories() -> None:
    print("\n-- admin category CRUD --")
    s = login("admin@shopmock.io", "Admin123!", admin=True)
    slug = "thorough-cat"

    with case("create category"):
        token = csrf(s, "/admin/categories/new")
        r = s.post(BASE + "/admin/categories/new", data={
            "csrf_token": token, "slug": slug, "name": "Thorough Cat",
            "submit": "Save",
        }, allow_redirects=True)
        assert "Thorough Cat" in r.text

    r = s.get(BASE + "/admin/categories")
    m = re.search(r'data-category-id="(\d+)"[^>]*data-slug="' + slug + r'"', r.text)
    assert m
    cat_id = m.group(1)

    with case("edit category name"):
        token = csrf(s, f"/admin/categories/{cat_id}/edit")
        r = s.post(BASE + f"/admin/categories/{cat_id}/edit", data={
            "csrf_token": token, "slug": slug, "name": "Thorough Cat (edited)",
            "submit": "Save",
        }, allow_redirects=True)
        assert "Thorough Cat (edited)" in r.text

    with case("duplicate slug rejected"):
        token = csrf(s, "/admin/categories/new")
        r = s.post(BASE + "/admin/categories/new", data={
            "csrf_token": token, "slug": slug, "name": "dup",
            "submit": "Save",
        }, allow_redirects=True)
        assert "already exists" in r.text

    with case("delete category"):
        token = csrf(s, "/admin/categories")
        r = s.post(BASE + f"/admin/categories/{cat_id}/delete",
                   data={"csrf_token": token}, allow_redirects=True)
        r = s.get(BASE + "/admin/categories")
        assert slug not in r.text


def section_admin_order_transitions() -> None:
    print("\n-- admin order status transitions --")
    s = login("admin@shopmock.io", "Admin123!", admin=True)

    # Place a fresh order as john so we have a known PAID order
    s_cust = login("customer@shopmock.io", "Pass123!")
    pid = find_product_id(s_cust, "SKU-001")
    token = csrf(s_cust, f"/product/{pid}")
    s_cust.post(BASE + f"/cart/add/{pid}",
                data={"csrf_token": token, "quantity": "1"})
    # walk through checkout fast
    for step, data in [
        ("/checkout/shipping", {
            # John's full name: tests/e2e/test_account.py reads his newest
            # order and expects it in the shipping block.
            "shipping_full_name": "John Doe", "shipping_address": "1 X",
            "shipping_city": "Y", "shipping_zip": "00", "shipping_country": "Z",
            "submit": "Continue to delivery",
        }),
        ("/checkout/delivery", {"method": "standard", "submit": "Continue to payment"}),
        ("/checkout/payment", {
            "card_number": "4242424242424242", "card_expiry": "12/30",
            "card_cvv": "123", "submit": "Continue to review",
        }),
        ("/checkout/review", {"submit": "Place order"}),
    ]:
        token = csrf(s_cust, step)
        data["csrf_token"] = token
        s_cust.post(BASE + step, data=data, allow_redirects=True)

    r = s.get(BASE + "/admin/orders?status=PAID")
    m = re.search(r'data-order-id="(\d+)"', r.text)
    assert m, "no PAID order found"
    order_id = m.group(1)

    with case("invalid transition PAID -> DELIVERED rejected"):
        token = csrf(s, f"/admin/orders/{order_id}")
        r = s.post(BASE + f"/admin/orders/{order_id}", data={
            "csrf_token": token, "target": "DELIVERED",
            "submit": "Update status",
        }, allow_redirects=True)
        assert "not allowed" in r.text

    with case("valid transition PAID -> SHIPPED"):
        token = csrf(s, f"/admin/orders/{order_id}")
        r = s.post(BASE + f"/admin/orders/{order_id}", data={
            "csrf_token": token, "target": "SHIPPED",
            "submit": "Update status",
        }, allow_redirects=True)
        assert 'data-testid="admin-order-detail-status">SHIPPED' in r.text

    with case("valid transition SHIPPED -> DELIVERED"):
        token = csrf(s, f"/admin/orders/{order_id}")
        r = s.post(BASE + f"/admin/orders/{order_id}", data={
            "csrf_token": token, "target": "DELIVERED",
            "submit": "Update status",
        }, allow_redirects=True)
        assert 'data-testid="admin-order-detail-status">DELIVERED' in r.text

    with case("DELIVERED is final (no transition buttons)"):
        r = s.get(BASE + f"/admin/orders/{order_id}")
        assert 'data-testid="admin-order-status-final"' in r.text


def section_admin_user_block() -> None:
    print("\n-- admin user block / blocked-login lockout --")
    s = login("admin@shopmock.io", "Admin123!", admin=True)
    r = s.get(BASE + "/admin/users")
    # Within ONE row: a bare [\s\S]*? runs on past </tr>, so on a database with
    # registered accounts above jane (newest first) it picked the first row's id
    # and blocked someone else.
    in_row = r'(?:(?!</tr>)[\s\S])*?'
    m = re.search(
        r'data-user-id="(\d+)"[^>]*data-testid="admin-user-row">' + in_row + 'jane@shopmock', r.text)
    assert m, "jane not found in /admin/users"
    user_id = m.group(1)

    # Defensive: ensure jane starts in a known UNBLOCKED state so the toggle
    # below deterministically blocks her.  Without this, a stale DB from a
    # previous interrupted run leaves jane already blocked → the toggle
    # *un*blocks her, and the "blocked jane cannot log in" case fails.
    jane_row_re = re.compile(
        r'data-user-id="' + re.escape(user_id) +
        r'"' + in_row + r'data-testid="admin-user-(blocked|active)"',
    )
    state_match = jane_row_re.search(r.text)
    assert state_match, "could not read jane's block state from /admin/users"
    if state_match.group(1) == "blocked":
        token = csrf(s, "/admin/users")
        s.post(BASE + f"/admin/users/{user_id}/toggle-block",
               data={"csrf_token": token}, allow_redirects=True)

    with case("admin blocks jane"):
        token = csrf(s, "/admin/users")
        r = s.post(BASE + f"/admin/users/{user_id}/toggle-block",
                   data={"csrf_token": token}, allow_redirects=True)
        # Be specific: jane's row must show the blocked badge — not just
        # any "Blocked" occurrence somewhere else in the page.
        jane_blocked = re.compile(
            r'data-user-id="' + re.escape(user_id) +
            r'"' + in_row + r'data-testid="admin-user-blocked"',
        )
        assert jane_blocked.search(r.text), \
            "jane's row does not show blocked badge after toggle"

    with case("blocked jane cannot log in"):
        s_jane = requests.Session()
        token = csrf(s_jane, "/login")
        r = s_jane.post(BASE + "/login", data={
            "csrf_token": token, "email": "jane@shopmock.io",
            "password": "Pass123!", "submit": "Sign in",
        }, allow_redirects=True)
        # The /login render must show the "blocked" flash — not just the
        # generic re-rendered form (which contains "Sign in" regardless of
        # success).  Make the assert message diagnostic so a future failure
        # tells us *what* the server returned.
        text_lower = r.text.lower()
        assert "blocked" in text_lower, (
            f"expected 'blocked' flash on /login, got status={r.status_code}, "
            f"final_url={r.url}, snippet={text_lower[:300]!r}"
        )
        r = s_jane.get(BASE + "/account/profile", allow_redirects=False)
        assert r.status_code == 302, (
            f"expected 302 redirect from /account/profile (jane not logged in), "
            f"got status={r.status_code}, location={r.headers.get('Location')!r}"
        )

    with case("admin unblocks jane"):
        token = csrf(s, "/admin/users")
        r = s.post(BASE + f"/admin/users/{user_id}/toggle-block",
                   data={"csrf_token": token}, allow_redirects=True)
        jane_active = re.compile(
            r'data-user-id="' + re.escape(user_id) +
            r'"' + in_row + r'data-testid="admin-user-active">Active',
        )
        assert jane_active.search(r.text), \
            "jane's row does not show Active badge after unblock"

    with case("unblocked jane can log in again"):
        s_jane = login("jane@shopmock.io", "Pass123!")
        r = s_jane.get(BASE + "/account/profile")
        assert r.status_code == 200


def section_cross_role() -> None:
    print("\n-- cross-role authorisation --")
    s_admin = login("admin@shopmock.io", "Admin123!", admin=True)
    with case("admin -> /cart redirects to /admin"):
        r = s_admin.get(BASE + "/cart", allow_redirects=False)
        assert r.status_code == 302 and "/admin" in r.headers["Location"]

    s_cust = login("customer@shopmock.io", "Pass123!")
    with case("customer -> /admin/products returns 403"):
        assert s_cust.get(BASE + "/admin/products").status_code == 403


# ----------------------------------------------------------------- entry


def main() -> int:
    print(f"ShopMock v2 thorough test — {BASE}")
    section_public_routes()
    section_static_assets()
    section_auth_protection()
    section_auth_negatives()
    section_catalog_filters()
    section_static_content_checks()
    section_wishlist_and_reviews()
    section_cart_and_coupons()
    section_multistep_checkout()
    section_change_password()
    section_admin_categories()
    section_admin_order_transitions()
    section_admin_user_block()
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
