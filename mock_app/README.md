# ShopMock — mock e-commerce app

A self-hosted Flask app used as the System Under Test for the parent
Playwright UI framework. Two versions live side-by-side (`v1`, `v2`)
so the framework's version-resolution machinery
(`PageFactory.create()` + `pages/versions/`) has something realistic
to exercise.

| Version | Port | URL                     | Notes                                                                          |
|---------|------|-------------------------|--------------------------------------------------------------------------------|
| v1      | 5001 | http://localhost:5001   | Baseline: classic semantic selectors, single-page checkout, flat catalog       |
| v2      | 5002 | http://localhost:5002   | `data-testid` everywhere + categories, filters/search/sort, multi-step checkout, coupons, reviews, wishlist, dark mode, change-password, admin order transitions, user block |

## Install

Mock-app deps are separate from the framework deps so each can be
installed in isolation:

```bash
pip install -r mock_app/requirements.txt
```

Run from the repo root (every `run_*.py` adds the parent to `sys.path`,
so `from mock_app.v1 import …` resolves correctly).

## Run

```bash
# v1 only — http://localhost:5001
python mock_app/run_v1.py

# v2 only — http://localhost:5002
python mock_app/run_v2.py

# both in parallel (one process per version)
python mock_app/run_all.py
```

Stop with `Ctrl+C`. On first run each app creates its own SQLite DB
(`mock_app/v1/v1.db`, `mock_app/v2/v2.db`) and seeds it with sample
data.

## Verify (smoke / integration tests)

With the relevant server running, exercise the full customer + admin
flow from a Python session (login, cart, checkout, admin CRUD, …):

```bash
python mock_app/smoke_v1.py   # against http://localhost:5001
python mock_app/smoke_v2.py   # against http://localhost:5002 — covers v2 features too
```

Both scripts print one line per check and exit non-zero on the first
failure. They do not need pytest — just `requests`.

## Default credentials (same for v1 and v2)

| Role     | Email                  | Password   |
|----------|------------------------|------------|
| Customer | `customer@shopmock.io` | `Pass123!` |
| Customer | `jane@shopmock.io`     | `Pass123!` |
| Admin    | `admin@shopmock.io`    | `Admin123!`|

Admin signs in via `/admin/login` (separate page). Customers use
`/login`. Passwords are seeded in `mock_app/v{1,2}/seed.py` — change
the seed file if you need different credentials for local play.

## Sample v2 coupon codes

| Code        | Discount | State    |
|-------------|----------|----------|
| `WELCOME10` | 10% off  | active   |
| `SAVE20`    | 20% off  | active   |
| `EXPIRED`   | 50% off  | inactive |

## Key routes

Both versions share the customer-facing URL shape. v2 adds the routes
in **bold**.

| Path | Who | Purpose |
|---|---|---|
| `/login`, `/register`, `/logout` | public / customer | Customer auth |
| `/admin/login` | admin | Admin sign-in |
| `/catalog` | public | Product list (v2 supports `?q=`, `?category=`, `?min_price=`, `?max_price=`, `?sort=`) |
| `/product/<id>` | public | Product detail (v2: + reviews, **POST adds a review**) |
| `/cart`, `/cart/add/<pid>`, `/cart/update/<iid>`, `/cart/remove/<iid>` | customer | Cart ops |
| **`/cart/coupon/apply`**, **`/cart/coupon/remove`** | customer (v2) | Coupon ops |
| `/checkout` | customer | v1: single page · v2: redirects to first wizard step |
| **`/checkout/shipping` → `/delivery` → `/payment` → `/review`** | customer (v2) | Multi-step wizard |
| `/account/profile`, `/account/orders`, `/account/orders/<id>` | customer | Account |
| **`/account/change-password`**, **`/account/wishlist`**, **`/account/wishlist/add\|remove/<pid>`** | customer (v2) | Account extras |
| `/admin/`, `/admin/products`, `/admin/products/new\|<id>/edit\|<id>/delete` | admin | Product CRUD |
| **`/admin/categories`**, **`/admin/categories/new\|<id>/edit\|<id>/delete`** | admin (v2) | Category CRUD |
| `/admin/orders`, `/admin/orders/<id>` | admin | Orders (v2: status transitions via POST) |
| `/admin/users`, **`/admin/users/<id>/toggle-block`** | admin | Users (v2: block toggle) |

## Reset DB

Delete `mock_app/v1/v1.db` / `mock_app/v2/v2.db` and restart — the
seed runs again automatically.  Useful between regression runs when a
destructive test left an entity in a state the next run won't tolerate
(typically: a deleted seed product, a blocked Jane).
