"""v2 page overrides.

The mock app's v2 templates MOVED page content from ``id`` attributes to
``data-testid`` markers: most of the ``id``s v1 renders do not survive into
v2.  The split is not random — CONTENT pages dropped theirs almost entirely
(``shop/cart`` 0/9, ``shop/order_confirmation`` 0/10, ``account/order_detail``
0/8, ``admin/dashboard`` 0/7), while FORM fields kept theirs because
``<label for=…>`` needs them.  The two navbars diverged, though: the CUSTOMER
navbar kept all 13 of its ``id``s, so its v2 override redefines nothing that
moved — it exists to ADD the v2-only wishlist and change-password entries (3
getters).  The ADMIN navbar kept only 3 of its 10, which is what 7 of the 8 getters
in ``V2AdminNavbar`` are for; the eighth (``_categories_link``), together
with ``open_categories``, is a v2-only ADDITION like the customer navbar's.

That is why a v1 page object works unchanged against v2 only where the
markup did not move.  Twelve of the 25 page objects need no override, but
mostly for reasons OTHER than surviving ``id``s: several pages exist only in
v2 (checkout steps, wishlist, change-password, admin categories) and so have
no v1 class to override, and the auth pages work because their form fields
kept their ``id``s.

Each override is a ``@version_page(V1Page, AppVersion.V2)`` subclass
that redefines only the ``@property`` ``Locator`` getters whose markup
changed; everything else is inherited from the v1 page class.
The pkgutil walker in this package's parent ``__init__.py`` triggers
module imports at conftest load time, which runs the decorators.
"""
