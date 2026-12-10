"""AppApi: the single JS <-> Python bridge object for the whole app.

A pywebview window takes exactly one `js_api` object, so the five subsystems
share one bridge. This facade holds one controller per subsystem and exposes
each under its own namespace. The frontend calls, for example,
`pywebview.api.auth.set_username(...)` or `pywebview.api.catalog.search(...)`.

DESIGN DECISION (team, proposed in this PR): methods are *nested*, not flat.
pywebview 6.2.x walks the js_api object and builds dotted names from non-callable
attributes (see webview/util.py `get_functions`), so `self.auth = AuthController()`
becomes `pywebview.api.auth.*` in JS. This keeps subsystem method names short and
avoids cross-subsystem prefix collisions (two subsystems can both have `reset()`).

Each subsystem keeps its controller inside its own folder (AGENTS.md Section 2).
To wire a subsystem in, its owner adds a controller and registers one line here.
The result dict convention is shared: every method returns `{"ok": bool, ...}`,
with `error` on failure and any extra data on success.
"""

from smart_bookstore.auth.controller import AuthController
from smart_bookstore.badges.controller import BadgeController
from smart_bookstore.catalog.controller import CatalogController
from smart_bookstore.moderation.controller import ModerationController
from smart_bookstore.rag_inventory.controller import RagController
from smart_bookstore.transactions.controller import TransactionController


class AppApi:
    def __init__(self) -> None:
        # S1, Rasul. Gets only S3's deposit call, for suspended accounts (UC-08).
        self.auth = AuthController(deposit=TransactionController().deposit)
        self.catalog = CatalogController(
            current_user_id=lambda: self.auth.whoami().get("user_id"),
        )
        # Each owner wires their subsystem here, e.g.:
        self.txn = TransactionController()  # S3, Dair
        self.moderation = ModerationController(  # S4, Bryant
            current_user_id=lambda: self.auth.whoami().get("user_id"),
        )
        self.badges = BadgeController(
            current_user_id=lambda: self.auth.whoami().get("user_id"),
        )
        self.rag = RagController(  # S5, Rosina
            current_user_id=lambda: self.auth.whoami().get("user_id"),
        )
